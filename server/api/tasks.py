"""Durable Celery background tasks with timeouts, bounded retries, and cleanup."""

import logging
import os

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    max_retries=1,
    soft_time_limit=300,
    time_limit=360,
    acks_late=True,
)
def generate_video_task(self, task_id: str):
    """Run the 3-stage video pipeline in a background worker (no duplicate file copy)."""
    from api.models import ActivityLog, Resource, VideoTask
    from api.services.video_generator import VideoGeneratorService

    try:
        video_task = VideoTask.objects.select_related('owner', 'lesson').get(pk=task_id)
    except VideoTask.DoesNotExist:
        logger.error('VideoTask %s not found', task_id)
        return

    if video_task.status == VideoTask.Status.COMPLETED:
        return  # idempotent

    try:
        lesson_content = video_task.lesson.content if video_task.lesson and video_task.lesson.content else None
        service = VideoGeneratorService(task_id, user=video_task.owner)
        final_path, blueprint, duration = service.run(video_task.topic, content=lesson_content)

        rel_name = f'videos/{os.path.basename(final_path)}'
        video_task.video_file.name = rel_name
        video_task.script_data = blueprint
        video_task.duration_seconds = duration
        video_task.status = VideoTask.Status.COMPLETED
        video_task.progress_message = 'Video generation complete.'
        video_task.completed_at = timezone.now()
        video_task.save()

        if video_task.lesson:
            existing_count = Resource.objects.filter(lesson=video_task.lesson, resource_type='video').count()
            file_size = os.path.getsize(final_path) if os.path.exists(final_path) else 0
            Resource.objects.create(
                lesson=video_task.lesson,
                resource_type=Resource.ResourceType.VIDEO,
                title=f'{video_task.topic} - Video #{existing_count + 1}',
                content_json=blueprint,
                file=rel_name,
                file_size_bytes=file_size,
                duration_seconds=duration,
                is_generated=True,
                generation_provider='google_gemini',
                generation_model='gemini+playwright+edge-tts+ffmpeg',
            )

        if video_task.owner:
            ActivityLog.objects.create(
                user=video_task.owner,
                activity_type=ActivityLog.ActivityType.VIDEO_GENERATED,
                title=f'Generated video for {video_task.topic}',
                description=f'Video task {task_id} completed.',
                metadata={'video_task_id': str(task_id)},
            )
    except Exception as exc:
        logger.exception('VideoTask %s failed', task_id)
        VideoTask.objects.filter(pk=task_id).update(
            status=VideoTask.Status.FAILED,
            error_message='Video generation failed. Check server logs for details.',
            progress_message='Generation failed.',
            completed_at=timezone.now(),
        )


@shared_task(
    bind=True,
    max_retries=1,
    soft_time_limit=120,
    time_limit=150,
    acks_late=True,
)
def plan_course_task(self, task_id: str):
    """Run Gemini structured course planning and persist resulting courses."""
    from django.db import transaction

    from api.models import Course, CoursePlanningTask
    from api.services.course_planning_service import CoursePlanningService

    try:
        cpt = CoursePlanningTask.objects.select_related('owner').get(pk=task_id)
    except CoursePlanningTask.DoesNotExist:
        logger.error('CoursePlanningTask %s not found', task_id)
        return

    if cpt.status == CoursePlanningTask.Status.COMPLETED:
        return  # idempotent

    difficulty_map = {
        'Beginner': 'beginner',
        'Intermediate': 'intermediate',
        'Advanced': 'advanced',
    }

    try:
        cpt.status = CoursePlanningTask.Status.PROCESSING
        cpt.progress_message = 'Analyzing topic and generating course plan...'
        cpt.save(update_fields=['status', 'progress_message'])

        service = CoursePlanningService()
        plan = service.create_course_plan(
            course_title=cpt.course_title,
            course_description=cpt.course_description,
            user=cpt.owner,
        )
        plan_dict = service.plan_to_dict(plan)

        created_course_ids: list[int] = []
        with transaction.atomic():
            if plan.is_broad:
                parent = Course.objects.create(
                    title=cpt.course_title,
                    name=cpt.course_title,
                    description=cpt.course_description,
                    category=cpt.category,
                    difficulty_level=cpt.difficulty_level,
                    estimated_duration=cpt.estimated_duration,
                    thumbnail=cpt.thumbnail,
                    is_sub_topic=False,
                    parent_topic_name='',
                    is_popular=False,
                    created_by=cpt.owner,
                )
                created_course_ids.append(parent.id)
                for item in plan.courses:
                    child = Course.objects.create(
                        title=item.course_name,
                        name=item.course_name,
                        description=item.description,
                        category=cpt.category,
                        difficulty_level=difficulty_map.get(item.difficulty, 'beginner'),
                        estimated_duration=cpt.estimated_duration,
                        thumbnail=cpt.thumbnail,
                        is_sub_topic=True,
                        parent_topic_name=cpt.course_title,
                        is_popular=False,
                        created_by=cpt.owner,
                        prerequisites=item.prerequisites,
                    )
                    created_course_ids.append(child.id)
            else:
                item = plan.courses[0]
                single = Course.objects.create(
                    title=item.course_name,
                    name=item.course_name,
                    description=item.description,
                    category=cpt.category,
                    difficulty_level=difficulty_map.get(item.difficulty, cpt.difficulty_level),
                    estimated_duration=cpt.estimated_duration,
                    thumbnail=cpt.thumbnail,
                    is_sub_topic=True,
                    parent_topic_name='',
                    is_popular=False,
                    created_by=cpt.owner,
                )
                created_course_ids.append(single.id)

            cpt.result_data = plan_dict
            cpt.created_courses = created_course_ids
            cpt.status = CoursePlanningTask.Status.COMPLETED
            cpt.progress_message = f'Successfully created {len(created_course_ids)} course(s).'
            cpt.completed_at = timezone.now()
            cpt.save()
    except Exception:
        logger.exception('CoursePlanningTask %s failed', task_id)
        CoursePlanningTask.objects.filter(pk=task_id).update(
            status=CoursePlanningTask.Status.FAILED,
            error_message='Course planning failed. Please try again later.',
            progress_message='Course planning failed.',
            completed_at=timezone.now(),
        )


@shared_task(max_retries=2, soft_time_limit=120, time_limit=150)
def index_lesson_rag_task(lesson_id: int, user_id: int | None = None):
    """Incrementally index authoritative lesson content into MySQL DocumentChunk."""
    from api.models import Lesson, User
    from api.services.ai.rag import index_lesson_content

    lesson = Lesson.objects.select_related('module__course').filter(pk=lesson_id).first()
    if not lesson:
        return 0
    user = User.objects.filter(pk=user_id).first() if user_id else None
    return index_lesson_content(lesson, user=user)
