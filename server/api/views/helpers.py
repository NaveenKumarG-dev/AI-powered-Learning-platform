"""Shared view helpers for enrollment/module/lesson resolution and AI error mapping."""

from rest_framework import status
from rest_framework.response import Response

from api.models import Enrollment, Lesson, Module, PersonalizedSyllabus
from api.services.ai import (
    AIConfigurationError,
    AIQuotaExceededError,
    AIRateLimitError,
    AIServiceError,
)


def ai_error_response(exc: Exception) -> Response:
    if isinstance(exc, AIConfigurationError):
        return Response(
            {'error': 'AI provider is not configured on the server.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if isinstance(exc, AIQuotaExceededError):
        return Response({'error': str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
    if isinstance(exc, AIRateLimitError):
        return Response({'error': str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
    if isinstance(exc, AIServiceError):
        return Response(
            {'error': 'AI generation service temporarily failed. Please try again.'},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    raise exc


def get_or_create_module_from_syllabus(enrollment: Enrollment, module_order: int) -> Module | None:
    module = Module.objects.filter(course=enrollment.course, order=module_order).first()
    if module:
        return module

    syllabus_obj = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
    if not syllabus_obj:
        return None

    modules_list = syllabus_obj.syllabus_data.get('modules', [])
    matched = None
    for idx, mod in enumerate(modules_list, start=1):
        mod_order = mod.get('order', idx)
        if mod_order == module_order:
            matched = mod
            break
    if not matched and 1 <= module_order <= len(modules_list):
        matched = modules_list[module_order - 1]
    if not matched:
        return None

    diff = str(matched.get('difficulty_level') or 'beginner').lower()
    if diff not in ('beginner', 'intermediate', 'advanced'):
        diff = 'beginner'

    return Module.objects.create(
        course=enrollment.course,
        order=module_order,
        title=str(matched.get('module_name') or f'Module {module_order}')[:255],
        description=str(matched.get('module_description') or matched.get('description') or ''),
        difficulty_level=diff,
        estimated_duration_minutes=int(matched.get('estimated_duration_minutes') or 60),
        is_generated=True,
    )


def get_topic_description_from_syllabus(enrollment: Enrollment, module_order: int, topic_name: str) -> str:
    syllabus_obj = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
    if not syllabus_obj:
        return ''
    for idx, mod in enumerate(syllabus_obj.syllabus_data.get('modules', []), start=1):
        if mod.get('order', idx) != module_order:
            continue
        for topic in mod.get('topics', []):
            if topic.get('topic_name') == topic_name:
                return str(
                    topic.get('detailed_description')
                    or topic.get('short_description')
                    or topic.get('description')
                    or ''
                )
    return ''


def user_has_lesson_access(user, lesson: Lesson) -> bool:
    if user.is_staff or user.is_superuser:
        return True
    course = lesson.module.course
    if course.created_by_id == user.id:
        return True
    return Enrollment.objects.filter(user=user, course_id=course.id).exists()


def recalculate_enrollment_progress(enrollment: Enrollment) -> None:
    syllabus = PersonalizedSyllabus.objects.filter(enrollment=enrollment).first()
    total_topics = syllabus.total_topics if syllabus else 0
    if total_topics <= 0:
        total_topics = Lesson.objects.filter(module__course=enrollment.course).count()
    completed = enrollment.lesson_progresses.filter(is_completed=True).count()
    pct = min(100.0, round((completed / total_topics) * 100.0, 2)) if total_topics > 0 else 0.0
    enrollment.overall_progress = pct
    enrollment.save(update_fields=['overall_progress'])
