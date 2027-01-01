"""Shared view helpers for enrollment-scoped module/lesson resolution, access control, and validation."""

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.response import Response

from api.models import Enrollment, Lesson, Module, PersonalizedSyllabus, Resource
from api.services.ai import (
    AIConfigurationError,
    AIQuotaExceededError,
    AIRateLimitError,
    AIServiceError,
)


def parse_positive_int(raw_value, field_name: str = 'id') -> tuple[int | None, Response | None]:
    """Safely parse a positive integer query/body parameter, returning HTTP 400 on invalid input."""
    if raw_value is None or str(raw_value).strip() == '':
        return None, Response({'error': f'{field_name} is required.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        parsed = int(str(raw_value).strip())
    except (TypeError, ValueError):
        return None, Response({'error': f'{field_name} must be a positive integer.'}, status=status.HTTP_400_BAD_REQUEST)
    if parsed < 1:
        return None, Response({'error': f'{field_name} must be a positive integer.'}, status=status.HTTP_400_BAD_REQUEST)
    return parsed, None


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
    """Resolve or create an ENROLLMENT-SCOPED module (never shared across learners — IND-01)."""
    module = Module.objects.filter(enrollment=enrollment, order=module_order).first()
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

    try:
        with transaction.atomic():
            module, _ = Module.objects.get_or_create(
                enrollment=enrollment,
                order=module_order,
                defaults={
                    'course': enrollment.course,
                    'title': str(matched.get('module_name') or f'Module {module_order}')[:255],
                    'description': str(matched.get('module_description') or matched.get('description') or ''),
                    'difficulty_level': diff,
                    'estimated_duration_minutes': int(matched.get('estimated_duration_minutes') or 60),
                    'is_generated': True,
                    'is_quarantined': False,
                },
            )
            return module
    except IntegrityError:
        return Module.objects.filter(enrollment=enrollment, order=module_order).first()


def get_or_create_lesson_for_enrollment(
    enrollment: Enrollment,
    module: Module,
    topic_name: str,
    *,
    content: str = '',
) -> tuple[Lesson, bool]:
    """Resolve or create a private Lesson strictly inside this enrollment's module."""
    existing = Lesson.objects.filter(module=module, title=topic_name).first()
    if existing:
        if existing.enrollment_id is None and module.enrollment_id == enrollment.id:
            existing.enrollment = enrollment
            existing.save(update_fields=['enrollment'])
        return existing, False
    try:
        with transaction.atomic():
            next_order = (module.lessons.order_by('-order').values_list('order', flat=True).first() or 0) + 1
            lesson = Lesson.objects.create(
                module=module,
                enrollment=enrollment,
                title=topic_name,
                order=next_order,
                content=content,
                is_quarantined=False,
            )
            return lesson, True
    except IntegrityError:
        existing = Lesson.objects.filter(module=module, title=topic_name).first()
        if existing:
            return existing, False
        raise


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
    """Strictly authorize lesson reads/actions (zero cross-learner or quarantined access)."""
    if not user or not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    if lesson.is_quarantined or lesson.module.is_quarantined:
        return False
    enr_id = lesson.enrollment_id or lesson.module.enrollment_id
    if enr_id is not None:
        return Enrollment.objects.filter(pk=enr_id, user=user).exists()
    # Non-enrollment catalog template lesson
    course = lesson.module.course
    if course.created_by_id == user.id:
        return True
    if lesson.module.is_generated:
        return False
    return Enrollment.objects.filter(user=user, course_id=course.id).exists()


def user_has_resource_access(user, resource: Resource) -> bool:
    """Strictly authorize private/catalog resources and media files."""
    if not user or not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    if resource.is_quarantined:
        return False
    if resource.owner_id is not None:
        return resource.owner_id == user.id
    if resource.enrollment_id is not None:
        return Enrollment.objects.filter(pk=resource.enrollment_id, user=user).exists()
    if resource.is_generated:
        return False
    return user_has_lesson_access(user, resource.lesson)


def recalculate_enrollment_progress(enrollment: Enrollment) -> float:
    from api.services.progression_service import recalculate_enrollment_progress as _recalc

    return _recalc(enrollment)
