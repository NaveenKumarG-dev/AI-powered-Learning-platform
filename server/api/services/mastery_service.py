"""Deterministic, explainable, concurrency-safe learner mastery engine (Phase B: PQA-16).

NOTE: Rules are transparent heuristic estimates (exponential recency decay + difficulty weighting
+ source-quality weighting + confidence gating). They are NOT psychometrically or IRT-calibrated
against empirical learner populations, and LLMs can NEVER directly award mastery.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone

from api.models import (
    Concept,
    Enrollment,
    LearnerConceptMastery,
    Lesson,
    MasteryEvidence,
    Question,
    QuizAttempt,
)

DIFFICULTY_WEIGHTS: dict[str, float] = {
    'beginner': 1.0,
    'easy': 1.0,
    'intermediate': 1.35,
    'medium': 1.35,
    'advanced': 1.7,
    'difficult': 1.7,
    'hard': 1.7,
}

SOURCE_QUALITY_WEIGHTS: dict[str, float] = {
    MasteryEvidence.SourceType.DIAGNOSTIC: 0.70,
    MasteryEvidence.SourceType.FOLLOW_UP_PRACTICE: 0.85,
    MasteryEvidence.SourceType.REMEDIATION_CHECK: 0.90,
    MasteryEvidence.SourceType.TOPIC_QUIZ: 1.00,
}

HALF_LIFE_DAYS = 45.0
MIN_DECAY = 0.35
REVIEW_LADDER_DAYS = [1, 3, 7, 14, 30]


def _recency_decay(age_days: float) -> float:
    return max(MIN_DECAY, 0.5 ** (max(0.0, age_days) / HALF_LIFE_DAYS))


def recompute_mastery_from_evidence(user, concept: Concept, *, now=None) -> LearnerConceptMastery:
    """Deterministically recompute LearnerConceptMastery from immutable MasteryEvidence rows."""
    now = now or timezone.now()
    # Pre-create the row outside the FOR UPDATE transaction to avoid InnoDB gap-lock deadlocks
    # when multiple concurrent requests record first-ever evidence for the same (user, concept).
    LearnerConceptMastery.objects.bulk_create(
        [LearnerConceptMastery(user=user, concept=concept)],
        ignore_conflicts=True,
    )
    for attempt in range(3):
        try:
            with transaction.atomic():
                mastery = LearnerConceptMastery.objects.select_for_update().get(
                    user=user, concept=concept,
                )
                return _recompute_locked_mastery(mastery, user, concept, now=now)
        except OperationalError as exc:
            # Retry transient MySQL InnoDB deadlock (1213) with bounded attempts.
            is_deadlock = getattr(exc, 'args', None) and exc.args[0] == 1213
            if is_deadlock and attempt < 2:
                continue
            raise


def _recompute_locked_mastery(mastery: LearnerConceptMastery, user, concept: Concept, *, now) -> LearnerConceptMastery:
    """Compute and save mastery fields while caller holds a row-level lock."""
    prev_state = mastery.state
    if True:
        items = list(
            MasteryEvidence.objects.filter(user=user, concept=concept).order_by('recorded_at', 'id')
        )
        if not items:
            mastery.state = LearnerConceptMastery.State.NOT_ASSESSED
            mastery.mastery_score = Decimal('0.00')
            mastery.confidence = Decimal('0.00')
            mastery.evidence_count = 0
            mastery.correct_count = 0
            mastery.incorrect_count = 0
            mastery.uncertain_count = 0
            mastery.contradiction_flag = False
            mastery.explanation_summary = 'Not assessed yet — complete a diagnostic or quiz.'
            mastery.save()
            return mastery

        weighted_num = 0.0
        weighted_den = 0.0
        correct = incorrect = uncertain = 0
        beg_total = beg_correct = adv_total = adv_correct = 0
        misconceptions: dict[str, int] = {}
        distinct_sources: set[str] = set()
        non_diag_count = 0

        for ev in items:
            age_days = (now - ev.recorded_at).total_seconds() / 86400.0
            d_weight = DIFFICULTY_WEIGHTS.get((ev.difficulty or 'beginner').lower(), 1.0)
            q_weight = float(ev.quality_weight or SOURCE_QUALITY_WEIGHTS.get(ev.source_type, 1.0))
            eff_weight = _recency_decay(age_days) * d_weight * q_weight
            weighted_den += eff_weight
            distinct_sources.add(ev.source_type)
            if ev.source_type != MasteryEvidence.SourceType.DIAGNOSTIC:
                non_diag_count += 1

            is_beg = (ev.difficulty or '').lower() in ('beginner', 'easy')
            is_adv = (ev.difficulty or '').lower() in ('advanced', 'difficult', 'hard')
            if is_beg:
                beg_total += 1
            elif is_adv:
                adv_total += 1

            if ev.outcome == MasteryEvidence.Outcome.CORRECT:
                weighted_num += eff_weight
                correct += 1
                if is_beg:
                    beg_correct += 1
                elif is_adv:
                    adv_correct += 1
            elif ev.outcome == MasteryEvidence.Outcome.INCORRECT:
                incorrect += 1
                tag = str((ev.metadata or {}).get('misconception_tag') or '').strip()[:120]
                if tag:
                    misconceptions[tag] = misconceptions.get(tag, 0) + 1
            else:
                # Uncertain and unanswered contribute FULL weight to denominator (zero inflation!)
                uncertain += 1

        total = len(items)
        raw_score = (weighted_num / weighted_den) * 100.0 if weighted_den > 0 else 0.0

        # Evidence-quantity cap: a single lucky correct item cannot hit 100% mastery
        if total == 1 and raw_score > 75.0:
            effective_score = 75.0
        else:
            effective_score = raw_score

        contradiction = (
            beg_total >= 1
            and adv_total >= 1
            and (beg_correct / beg_total) < 0.5
            and (adv_correct / adv_total) >= 0.5
        )

        # Confidence combines evidence volume, source diversity, uncertainty penalty, and agreement
        volume_factor = min(1.0, total / 4.0)
        diversity_bonus = 0.15 if len(distinct_sources) >= 2 else 0.0
        uncertainty_penalty = 0.35 * (uncertain / total)
        contra_penalty = 0.25 if contradiction else 0.0
        confidence = max(0.05, min(1.0, (0.20 + 0.65 * volume_factor + diversity_bonus) - uncertainty_penalty - contra_penalty))

        # Check recent regression (last 2 evidence items)
        recent_two = items[-2:]
        recent_incorrect = sum(1 for e in recent_two if e.outcome == MasteryEvidence.Outcome.INCORRECT)
        last_item = items[-1]

        has_spike_miss = (
            last_item.outcome == MasteryEvidence.Outcome.INCORRECT
            and (
                prev_state in (LearnerConceptMastery.State.MASTERED, LearnerConceptMastery.State.PROFICIENT)
                or recent_incorrect >= 2
            )
        )

        if has_spike_miss and (effective_score < 85.0 or recent_incorrect >= 2):
            state = LearnerConceptMastery.State.NEEDS_REINFORCEMENT
        elif (
            effective_score >= 80.0
            and confidence >= 0.55
            and total >= 2
            and (non_diag_count >= 1 or total >= 3)
            and not contradiction
        ):
            state = LearnerConceptMastery.State.MASTERED
        elif effective_score >= 70.0 and confidence >= 0.45 and not contradiction:
            state = LearnerConceptMastery.State.PROFICIENT
        elif effective_score >= 45.0 or (correct >= 1 and total == 1):
            state = LearnerConceptMastery.State.DEVELOPING
        else:
            state = LearnerConceptMastery.State.ATTEMPTED

        # Lightweight spaced-repetition review ladder (SM-2-inspired, heuristic)
        prev_interval = mastery.interval_days or 1
        if state == LearnerConceptMastery.State.MASTERED:
            idx = min(len(REVIEW_LADDER_DAYS) - 1, next((i for i, d in enumerate(REVIEW_LADDER_DAYS) if d > prev_interval), len(REVIEW_LADDER_DAYS) - 1))
            interval = REVIEW_LADDER_DAYS[idx]
        elif state == LearnerConceptMastery.State.PROFICIENT:
            interval = 3
        else:
            interval = 1

        mastery.state = state
        mastery.mastery_score = Decimal(f'{round(effective_score, 2):.2f}')
        mastery.confidence = Decimal(f'{round(confidence, 2):.2f}')
        mastery.evidence_count = total
        mastery.correct_count = correct
        mastery.incorrect_count = incorrect
        mastery.uncertain_count = uncertain
        mastery.contradiction_flag = contradiction
        mastery.misconception_counts = misconceptions
        mastery.interval_days = interval
        mastery.last_assessed_at = last_item.recorded_at
        mastery.next_review_at = now + timedelta(days=interval)
        mastery.explanation_summary = build_mastery_explanation(mastery, raw_score=raw_score)
        mastery.save()
        return mastery


def build_mastery_explanation(mastery: LearnerConceptMastery, *, raw_score: float | None = None) -> str:
    """Produce concise, transparent explanation of why the learner holds this mastery state."""
    score = float(mastery.mastery_score)
    conf = float(mastery.confidence)
    parts = [
        f'{mastery.correct_count} correct, {mastery.incorrect_count} incorrect, '
        f'{mastery.uncertain_count} uncertain across {mastery.evidence_count} evidence item(s) '
        f'(weighted score {score:.1f}%, confidence {conf:.2f}).'
    ]
    if mastery.evidence_count == 1 and raw_score and raw_score > 75.0:
        parts.append('Capped at 75% (developing/proficient) until confirmed by additional evidence.')
    if mastery.contradiction_flag:
        parts.append('Contradictory pattern detected (missed easier items while answering harder ones).')
    if mastery.state == LearnerConceptMastery.State.NEEDS_REINFORCEMENT:
        parts.append('Recent misses triggered reinforcement; complete targeted review and practice.')
    elif mastery.state == LearnerConceptMastery.State.MASTERED:
        parts.append(f'Mastered — next scheduled review in {mastery.interval_days} day(s).')
    return ' '.join(parts)


def record_mastery_evidence(
    *,
    user,
    concept: Concept,
    source_type: str,
    outcome: str,
    difficulty: str = 'beginner',
    enrollment: Enrollment | None = None,
    lesson: Lesson | None = None,
    quiz_attempt: QuizAttempt | None = None,
    question: Question | None = None,
    idempotency_key: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> tuple[MasteryEvidence, LearnerConceptMastery, bool]:
    """Append immutable MasteryEvidence (idempotent) and recompute LearnerConceptMastery atomically."""
    q_weight = Decimal(f'{SOURCE_QUALITY_WEIGHTS.get(source_type, 1.0):.2f}')
    diff_norm = (difficulty or 'beginner').lower()
    if diff_norm in ('easy',):
        diff_norm = 'beginner'
    elif diff_norm in ('difficult', 'hard'):
        diff_norm = 'advanced'
    elif diff_norm not in ('beginner', 'intermediate', 'advanced'):
        diff_norm = 'intermediate'

    created = True
    try:
        with transaction.atomic():
            ev = MasteryEvidence.objects.create(
                user=user,
                concept=concept,
                enrollment=enrollment,
                lesson=lesson,
                quiz_attempt=quiz_attempt,
                question=question,
                source_type=source_type,
                difficulty=diff_norm,
                outcome=outcome,
                quality_weight=q_weight,
                idempotency_key=idempotency_key,
                metadata=metadata or {},
            )
    except IntegrityError:
        if not idempotency_key:
            raise
        ev = MasteryEvidence.objects.get(idempotency_key=idempotency_key)
        created = False

    mastery = recompute_mastery_from_evidence(user, concept)
    return ev, mastery, created


def build_learner_mastery_brief(user, course) -> dict[str, Any]:
    """Structured read-only learner mastery snapshot injected into AI tutor, syllabus & lesson prompts."""
    from api.models import CourseConcept

    cids = list(CourseConcept.objects.filter(course=course).values_list('concept_id', flat=True))
    rows = list(
        LearnerConceptMastery.objects.filter(user=user, concept_id__in=cids).select_related('concept')
    )
    now = timezone.now()
    mastered = [r.concept.title for r in rows if r.state == LearnerConceptMastery.State.MASTERED]
    proficient = [r.concept.title for r in rows if r.state == LearnerConceptMastery.State.PROFICIENT]
    gaps = [
        r.concept.title
        for r in rows
        if r.state in (LearnerConceptMastery.State.NEEDS_REINFORCEMENT, LearnerConceptMastery.State.ATTEMPTED, LearnerConceptMastery.State.DEVELOPING)
    ]
    due_reviews = [
        r.concept.title for r in rows if r.next_review_at and r.next_review_at <= now
    ]
    misconceptions: list[str] = []
    for r in rows:
        for tag, cnt in (r.misconception_counts or {}).items():
            if cnt >= 2:
                misconceptions.append(f'{r.concept.title}: {tag} (x{cnt})')

    summary_lines = []
    if mastered:
        summary_lines.append(f"Mastered (keep concise): {', '.join(mastered[:8])}.")
    if proficient:
        summary_lines.append(f"Proficient: {', '.join(proficient[:8])}.")
    if gaps:
        summary_lines.append(f"Needs scaffolding / practice: {', '.join(gaps[:8])}.")
    if misconceptions:
        summary_lines.append(f"Repeated misconceptions: {'; '.join(misconceptions[:5])}.")
    if due_reviews:
        summary_lines.append(f"Due for spaced review: {', '.join(due_reviews[:5])}.")

    return {
        'mastered': mastered,
        'proficient': proficient,
        'gaps': gaps,
        'due_reviews': due_reviews,
        'misconceptions': misconceptions,
        'prompt_summary': ' '.join(summary_lines) or 'No prior concept-level mastery recorded yet.',
    }
