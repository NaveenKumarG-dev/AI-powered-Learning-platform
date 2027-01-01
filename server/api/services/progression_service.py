"""Authoritative progression, mastery gating, streak, study-time, and achievement service.

Addresses Phase A findings:
- PQA-01: Distinguishes viewed/studied, attempted, familiar, mastered, skipped, and completed.
  Failed assessments NEVER mark lessons/modules mastered or silently unlock gated modules.
- PQA-10: Computes real streaks from ActivityLog, bounds study-session heartbeats, and awards
  genuine educational achievements idempotently.

Interface is intentionally structured so Phase B can attach per-concept mastery records
without rewriting progression gating or enrollment recalculation.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from api.models import (
    Achievement,
    ActivityLog,
    Enrollment,
    Lesson,
    LessonProgress,
    Module,
    ModuleProgress,
    PersonalizedSyllabus,
    QuizAttempt,
    StudySession,
    UserAchievement,
)

MAX_HEARTBEAT_SECONDS = 300  # 5-minute cap per heartbeat prevents forged spikes

MEANINGFUL_ACTIVITY_TYPES = (
    ActivityLog.ActivityType.LESSON_VIEWED,
    ActivityLog.ActivityType.STUDY_SESSION,
    ActivityLog.ActivityType.QUIZ_COMPLETED,
    ActivityLog.ActivityType.QUIZ_FAILED,
    ActivityLog.ActivityType.ASSESSMENT_PASSED,
    ActivityLog.ActivityType.MODULE_COMPLETED,
    ActivityLog.ActivityType.COURSE_COMPLETED,
    ActivityLog.ActivityType.CODING_SUBMITTED,
)

ACHIEVEMENT_DEFS = [
    {
        'name': 'First Lesson Studied',
        'description': 'Opened and studied your first personalized lesson.',
        'icon': '📘',
        'category': 'progress',
        'criteria': {'type': 'lesson_viewed', 'count': 1},
    },
    {
        'name': 'First Mastery Pass',
        'description': 'Passed your first topic quiz at or above the mastery threshold.',
        'icon': '✅',
        'category': 'assessment',
        'criteria': {'type': 'quiz_passed', 'count': 1},
    },
    {
        'name': 'Module Mastered',
        'description': 'Mastered every topic in a learning module.',
        'icon': '🎓',
        'category': 'mastery',
        'criteria': {'type': 'module_completed', 'count': 1},
    },
    {
        'name': '3-Day Learning Streak',
        'description': 'Completed meaningful learning activity on 3 consecutive days.',
        'icon': '🔥',
        'category': 'consistency',
        'criteria': {'type': 'streak_days', 'count': 3},
    },
]


def get_mastery_pass_threshold() -> int:
    return max(1, min(100, int(getattr(settings, 'MASTERY_PASS_THRESHOLD', 80))))


def get_module_syllabus_topic_count(enrollment: Enrollment, module: Module) -> int:
    syllabus = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
    if syllabus:
        modules_list = syllabus.syllabus_data.get('modules', [])
        for idx, mod in enumerate(modules_list, start=1):
            if mod.get('order', idx) == module.order:
                count = len(mod.get('topics', []))
                if count > 0:
                    return count
    lesson_count = module.lessons.count()
    return max(1, lesson_count)


def recalculate_enrollment_progress(enrollment: Enrollment) -> float:
    """Compute mastery-aware enrollment progress from authoritative LessonProgress rows.

    Only genuinely MASTERED (``is_completed=True``) lessons count toward mastery progress;
    viewed, failed, and skipped-ahead lessons NEVER inflate mastery progress.
    """
    syllabus = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
    total_topics = syllabus.total_topics if syllabus else 0
    if total_topics <= 0:
        total_topics = Lesson.objects.filter(module__enrollment=enrollment).count()
    if total_topics <= 0:
        total_topics = Lesson.objects.filter(
            module__course=enrollment.course, module__enrollment__isnull=True, is_quarantined=False,
        ).count()

    mastered = enrollment.lesson_progresses.filter(
        is_completed=True,
        mastery_state=LessonProgress.MasteryState.MASTERED,
    ).count()
    pct = min(100.0, round((mastered / total_topics) * 100.0, 2)) if total_topics > 0 else 0.0
    enrollment.overall_progress = Decimal(f'{pct:.2f}')
    update_fields = ['overall_progress']
    if total_topics > 0 and mastered >= total_topics and enrollment.status != Enrollment.Status.COMPLETED:
        enrollment.status = Enrollment.Status.COMPLETED
        enrollment.completed_at = timezone.now()
        update_fields.extend(['status', 'completed_at'])
    elif mastered < total_topics and enrollment.status == Enrollment.Status.COMPLETED:
        enrollment.status = Enrollment.Status.ACTIVE
        enrollment.completed_at = None
        update_fields.extend(['status', 'completed_at'])
    enrollment.save(update_fields=update_fields)
    return pct


def recalculate_module_progress(enrollment: Enrollment, module: Module, *, latest_score: float | None = None) -> ModuleProgress:
    """Update ModuleProgress strictly from mastered lessons within the module."""
    total_in_mod = get_module_syllabus_topic_count(enrollment, module)
    mod_lps = LessonProgress.objects.filter(enrollment=enrollment, lesson__module=module)
    mastered_count = mod_lps.filter(
        is_completed=True,
        mastery_state=LessonProgress.MasteryState.MASTERED,
    ).count()
    has_needs_review = mod_lps.filter(status=LessonProgress.Status.NEEDS_REVIEW).exists()
    has_any_activity = mod_lps.exclude(status=LessonProgress.Status.NOT_STARTED).exists()

    pct = min(100.0, round((mastered_count / total_in_mod) * 100.0, 2)) if total_in_mod > 0 else 0.0
    now = timezone.now()

    mp, _ = ModuleProgress.objects.get_or_create(
        enrollment=enrollment,
        module=module,
        defaults={'status': ModuleProgress.Status.IN_PROGRESS, 'started_at': now},
    )
    prev_status = mp.status
    mp.mastered_topics_count = mastered_count
    mp.progress_percent = Decimal(f'{pct:.2f}')
    if latest_score is not None:
        score_dec = Decimal(f'{float(latest_score):.2f}')
        if mp.best_score_percent is None or score_dec > mp.best_score_percent:
            mp.best_score_percent = score_dec

    if mastered_count >= total_in_mod and total_in_mod > 0:
        mp.status = ModuleProgress.Status.COMPLETED
        mp.completed_at = mp.completed_at or now
    elif has_needs_review:
        mp.status = ModuleProgress.Status.NEEDS_REVIEW
        mp.completed_at = None
    elif has_any_activity:
        mp.status = ModuleProgress.Status.IN_PROGRESS
        mp.started_at = mp.started_at or now
        mp.completed_at = None
    else:
        mp.status = ModuleProgress.Status.LOCKED if module.order > 1 else ModuleProgress.Status.IN_PROGRESS
        mp.completed_at = None

    mp.save()

    if mp.status == ModuleProgress.Status.COMPLETED and prev_status != ModuleProgress.Status.COMPLETED:
        ActivityLog.objects.create(
            user=enrollment.user,
            activity_type=ActivityLog.ActivityType.MODULE_COMPLETED,
            title=f'Mastered {module.title}',
            description=f'Mastered all {total_in_mod} topics in {module.title}.',
            metadata={'course_id': enrollment.course_id, 'module_id': module.id},
        )
        # Unlock next sequential module strictly within THIS learner's enrollment (IND-01 + IND-03).
        next_mod_qs = (
            Module.objects.filter(enrollment=enrollment, order__gt=module.order)
            if module.enrollment_id == enrollment.id
            else Module.objects.filter(course=enrollment.course, enrollment__isnull=True, is_quarantined=False, order__gt=module.order)
        )
        next_mod = next_mod_qs.order_by('order').first()
        if next_mod is not None:
            next_mp, created = ModuleProgress.objects.get_or_create(
                enrollment=enrollment,
                module=next_mod,
                defaults={'status': ModuleProgress.Status.IN_PROGRESS, 'started_at': now},
            )
            if not created and next_mp.status == ModuleProgress.Status.LOCKED:
                next_mp.status = ModuleProgress.Status.IN_PROGRESS
                next_mp.started_at = next_mp.started_at or now
                next_mp.save(update_fields=['status', 'started_at', 'updated_at'])
    return mp


def record_lesson_viewed(enrollment: Enrollment, lesson: Lesson) -> LessonProgress:
    """Mark lesson as viewed/studied WITHOUT marking it completed or mastered."""
    now = timezone.now()
    lp, _ = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
    changed = False
    if lp.viewed_at is None:
        lp.viewed_at = now
        changed = True
    if lp.status == LessonProgress.Status.NOT_STARTED:
        lp.status = LessonProgress.Status.VIEWED
        changed = True
    if changed:
        lp.save(update_fields=['viewed_at', 'status', 'updated_at'])
        ActivityLog.objects.get_or_create(
            user=enrollment.user,
            activity_type=ActivityLog.ActivityType.LESSON_VIEWED,
            title=f'Studied {lesson.title}',
            defaults={
                'description': f'Viewed lesson notes for {lesson.title}.',
                'metadata': {'course_id': enrollment.course_id, 'lesson_id': lesson.id},
            },
        )
        recalculate_module_progress(enrollment, lesson.module)
        evaluate_and_award_achievements(enrollment.user)
    return lp


def record_topic_quiz_result(
    *,
    enrollment: Enrollment,
    module: Module,
    lesson: Lesson | None,
    score_percent: float,
    total_questions: int,
    correct_count: int,
    weak_areas: list[str],
    threshold: int | None = None,
) -> dict[str, Any]:
    """Apply authoritative mastery gating based on pass_threshold (default 80%)."""
    pass_threshold = get_mastery_pass_threshold() if threshold is None else int(threshold)
    passed = float(score_percent) >= float(pass_threshold)
    now = timezone.now()

    lp = None
    if lesson is not None:
        lp, _ = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
        lp.attempts_count += 1
        lp.viewed_at = lp.viewed_at or now
        score_dec = Decimal(f'{float(score_percent):.2f}')
        if lp.best_quiz_score is None or score_dec > lp.best_quiz_score:
            lp.best_quiz_score = score_dec

        if passed:
            lp.status = LessonProgress.Status.COMPLETED
            lp.mastery_state = LessonProgress.MasteryState.MASTERED
            lp.is_completed = True
            lp.completed_at = lp.completed_at or now
            lp.skip_acknowledged = False
        elif lp.mastery_state != LessonProgress.MasteryState.MASTERED:
            # Never silently downgrade an already-mastered lesson, and NEVER promote a failed one.
            lp.mastery_state = (
                LessonProgress.MasteryState.FAMILIAR
                if float(score_percent) >= 50.0
                else LessonProgress.MasteryState.ATTEMPTED
            )
            lp.status = LessonProgress.Status.NEEDS_REVIEW
            lp.is_completed = False
            lp.completed_at = None
        lp.save()

    mp = recalculate_module_progress(enrollment, module, latest_score=score_percent)
    overall = recalculate_enrollment_progress(enrollment)

    ActivityLog.objects.create(
        user=enrollment.user,
        activity_type=(
            ActivityLog.ActivityType.QUIZ_COMPLETED if passed else ActivityLog.ActivityType.QUIZ_FAILED
        ),
        title=(
            f'Passed quiz for {lesson.title if lesson else module.title}'
            if passed
            else f'Quiz needs review for {lesson.title if lesson else module.title}'
        ),
        description=f'Scored {correct_count}/{total_questions} ({score_percent}%, pass threshold {pass_threshold}%).',
        metadata={
            'course_id': enrollment.course_id,
            'module_id': module.id,
            'lesson_id': lesson.id if lesson else None,
            'score_percent': score_percent,
            'passed': passed,
            'pass_threshold': pass_threshold,
            'weak_areas_count': len(weak_areas),
        },
    )

    awarded = evaluate_and_award_achievements(enrollment.user)
    return {
        'passed': passed,
        'pass_threshold': pass_threshold,
        'mastery_state': lp.mastery_state if lp else ('mastered' if passed else 'attempted'),
        'lesson_status': lp.status if lp else ('completed' if passed else 'needs_review'),
        'module_status': mp.status,
        'module_completed': mp.status == ModuleProgress.Status.COMPLETED,
        'next_module_unlocked': mp.status == ModuleProgress.Status.COMPLETED,
        'overall_progress': overall,
        'attempts_count': lp.attempts_count if lp else 1,
        'best_quiz_score': float(lp.best_quiz_score) if (lp and lp.best_quiz_score is not None) else float(score_percent),
        'achievements_awarded': awarded,
    }


def record_skip_ahead(enrollment: Enrollment, lesson: Lesson) -> LessonProgress:
    """Explicit skip-ahead clearly separated from mastery (is_completed remains False)."""
    lp, _ = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
    if lp.mastery_state != LessonProgress.MasteryState.MASTERED:
        lp.status = LessonProgress.Status.SKIPPED
        lp.skip_acknowledged = True
        lp.is_completed = False
        lp.save(update_fields=['status', 'skip_acknowledged', 'is_completed', 'updated_at'])
        ActivityLog.objects.create(
            user=enrollment.user,
            activity_type=ActivityLog.ActivityType.TOPIC_SKIPPED,
            title=f'Skipped ahead past {lesson.title}',
            description='Marked as skipped (not mastered) by learner.',
            metadata={'course_id': enrollment.course_id, 'lesson_id': lesson.id},
        )
    return lp


def record_study_heartbeat(
    *,
    enrollment: Enrollment,
    lesson: Lesson | None,
    seconds_delta: int,
) -> dict[str, Any]:
    """Accumulate bounded active study duration enforcing wall-clock elapsed time (IND-07)."""
    bounded = max(0, min(MAX_HEARTBEAT_SECONDS, int(seconds_delta)))
    now = timezone.now()
    with transaction.atomic():
        session = (
            StudySession.objects.select_for_update()
            .filter(
                user=enrollment.user,
                enrollment=enrollment,
                lesson=lesson,
                last_heartbeat_at__gte=now - timedelta(minutes=30),
            )
            .order_by('-last_heartbeat_at')
            .first()
        )
        if session is None:
            # First ping of a fresh session records at most 60s (prevents create-spam inflation).
            accepted_delta = min(bounded, 60)
            session = StudySession.objects.create(
                user=enrollment.user,
                enrollment=enrollment,
                lesson=lesson,
                duration_seconds=accepted_delta,
                last_heartbeat_at=now,
            )
            added_minutes = accepted_delta // 60
        else:
            # Never credit more study time than actual wall-clock seconds elapsed since last heartbeat
            # (with a tiny 2s grace window for network jitter on normal 30s pings).
            elapsed_seconds = max(0, int((now - session.last_heartbeat_at).total_seconds()))
            accepted_delta = min(bounded, elapsed_seconds + (2 if elapsed_seconds >= 15 else 0))
            prev_minutes = session.duration_seconds // 60
            session.duration_seconds += accepted_delta
            if accepted_delta > 0:
                session.last_heartbeat_at = now
                session.save(update_fields=['duration_seconds', 'last_heartbeat_at'])
            new_minutes = session.duration_seconds // 60
            added_minutes = new_minutes - prev_minutes

        if added_minutes > 0:
            Enrollment.objects.filter(pk=enrollment.pk).update(
                total_study_time_minutes=F('total_study_time_minutes') + added_minutes
            )
            if lesson is not None:
                lp, _ = LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
                LessonProgress.objects.filter(pk=lp.pk).update(
                    time_spent_minutes=F('time_spent_minutes') + added_minutes
                )

        # Record at most one STUDY_SESSION activity log per user per UTC day for accurate streaks
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if accepted_delta > 0 and not ActivityLog.objects.filter(
            user=enrollment.user,
            activity_type=ActivityLog.ActivityType.STUDY_SESSION,
            created_at__gte=today_start,
        ).exists():
            ActivityLog.objects.create(
                user=enrollment.user,
                activity_type=ActivityLog.ActivityType.STUDY_SESSION,
                title=f'Studied {enrollment.course.title}',
                description='Active study session recorded.',
                metadata={'enrollment_id': enrollment.id},
            )

    enrollment.refresh_from_db(fields=['total_study_time_minutes'])
    streak = compute_user_streak_days(enrollment.user)
    evaluate_and_award_achievements(enrollment.user)
    return {
        'session_id': session.id,
        'accepted_seconds': accepted_delta,
        'duration_seconds': session.duration_seconds,
        'total_study_time_minutes': enrollment.total_study_time_minutes,
        'streak_days': streak,
    }


def compute_user_streak_days(user) -> int:
    """Compute consecutive active UTC days ending today (or yesterday) from ActivityLog."""
    today = timezone.now().date()
    dates = set(
        ActivityLog.objects.filter(
            user=user,
            activity_type__in=MEANINGFUL_ACTIVITY_TYPES,
            created_at__gte=timezone.now() - timedelta(days=365),
        ).values_list('created_at__date', flat=True)
    )
    if not dates:
        return 0
    cursor = today if today in dates else (today - timedelta(days=1))
    if cursor not in dates:
        return 0
    streak = 0
    while cursor in dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def evaluate_and_award_achievements(user) -> list[str]:
    """Idempotently ensure core achievements exist and award earned ones."""
    awarded: list[str] = []
    lesson_views = ActivityLog.objects.filter(
        user=user, activity_type=ActivityLog.ActivityType.LESSON_VIEWED,
    ).count()
    passed_quizzes = QuizAttempt.objects.filter(
        enrollment__user=user,
        attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
        passed=True,
    ).count()
    completed_modules = ModuleProgress.objects.filter(
        enrollment__user=user, status=ModuleProgress.Status.COMPLETED,
    ).count()
    streak = compute_user_streak_days(user)

    checks = {
        'lesson_viewed': lesson_views,
        'quiz_passed': passed_quizzes,
        'module_completed': completed_modules,
        'streak_days': streak,
    }

    for adef in ACHIEVEMENT_DEFS:
        crit_type = adef['criteria']['type']
        crit_count = adef['criteria']['count']
        if checks.get(crit_type, 0) < crit_count:
            continue
        ach, _ = Achievement.objects.get_or_create(
            name=adef['name'],
            defaults={
                'description': adef['description'],
                'icon': adef['icon'],
                'category': adef['category'],
                'criteria': adef['criteria'],
            },
        )
        _, created = UserAchievement.objects.get_or_create(user=user, achievement=ach)
        if created:
            awarded.append(ach.name)
            ActivityLog.objects.create(
                user=user,
                activity_type=ActivityLog.ActivityType.ACHIEVEMENT_EARNED,
                title=f'Earned: {ach.name}',
                description=ach.description,
                metadata={'achievement_id': ach.id},
            )
    return awarded


def reconcile_legacy_completion_report(enrollment: Enrollment | None = None) -> list[dict[str, Any]]:
    """Non-destructive diagnostic: finds LessonProgress rows marked completed with quiz < threshold."""
    threshold = get_mastery_pass_threshold()
    qs = LessonProgress.objects.filter(is_completed=True).select_related('enrollment__user', 'lesson__module')
    if enrollment is not None:
        qs = qs.filter(enrollment=enrollment)
    flagged: list[dict[str, Any]] = []
    for lp in qs:
        best_attempt = (
            QuizAttempt.objects.filter(
                enrollment=lp.enrollment,
                lesson=lp.lesson,
                attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
            )
            .order_by('-score_percent')
            .first()
        )
        if best_attempt and float(best_attempt.score_percent) < threshold:
            flagged.append({
                'enrollment_id': lp.enrollment_id,
                'lesson_id': lp.lesson_id,
                'lesson_title': lp.lesson.title,
                'best_score_percent': float(best_attempt.score_percent),
                'pass_threshold': threshold,
            })
    return flagged
