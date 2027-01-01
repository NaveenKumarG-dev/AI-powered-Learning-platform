"""Durable Celery & shared MultimediaJob background tasks (Phase C)."""

from __future__ import annotations

import logging
import os

from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def execute_multimedia_video_job(job_id: str) -> None:
    """Execute redesigned audio-first EducationalVideoPipeline for a MultimediaJob."""
    from api.models import ActivityLog, MultimediaJob, Resource
    from api.services.mastery_service import build_learner_mastery_brief
    from api.services.media_jobs import is_job_cancelled, mark_job_cancelled, mark_job_failed, update_job_stage
    from api.services.video_engine import EducationalVideoPipeline

    job = MultimediaJob.objects.select_related('owner', 'lesson__module__course', 'enrollment').filter(pk=job_id).first()
    if not job:
        logger.error('MultimediaJob %s not found', job_id)
        return
    if job.status == MultimediaJob.Status.COMPLETED:
        return
    if job.cancel_requested:
        mark_job_cancelled(job_id)
        return

    try:
        params = job.request_params or {}
        lesson_content = (
            job.lesson.content if job.lesson and job.lesson.content else params.get('content', '')
        ) or job.topic
        difficulty = params.get('difficulty') or (job.enrollment.diagnosed_level if job.enrollment else 'intermediate') or 'intermediate'
        mastery_summary = ''
        if job.owner and job.lesson:
            mastery_summary = build_learner_mastery_brief(job.owner, job.lesson.module.course).get('prompt_summary', '')

        pipeline = EducationalVideoPipeline(
            job_id=str(job.id),
            user=job.owner,
            progress_cb=lambda **kw: update_job_stage(str(job.id), **kw),
            cancel_cb=lambda: is_job_cancelled(str(job.id)),
        )
        res = pipeline.run(
            topic=job.topic,
            lesson_content=lesson_content,
            difficulty=difficulty,
            mastery_summary=mastery_summary,
            theme=params.get('theme', 'editorial_warm'),
            voice_name=params.get('voice_name') or None,
            target_scenes=int(params.get('target_scenes', 5)),
        )

        rel_mp4 = os.path.relpath(res['mp4_path'], settings.MEDIA_ROOT).replace(os.sep, '/')
        rel_vtt = os.path.relpath(res['vtt_path'], settings.MEDIA_ROOT).replace(os.sep, '/')
        file_size = os.path.getsize(res['mp4_path']) if os.path.exists(res['mp4_path']) else 0

        if is_job_cancelled(str(job.id)):
            mark_job_cancelled(job_id)
            return

        resource = None
        if job.lesson:
            count = Resource.objects.filter(lesson=job.lesson, resource_type=Resource.ResourceType.VIDEO).count()
            resource = Resource.objects.create(
                lesson=job.lesson,
                enrollment=job.enrollment or job.lesson.enrollment,
                owner=job.owner,
                resource_type=Resource.ResourceType.VIDEO,
                title=f'{job.topic} - Video #{count + 1}',
                content_text=res['storyboard'].get('learning_objective', ''),
                content_json={
                    'schema_version': '3.0',
                    'storyboard': res['storyboard'],
                    'chapters': res['chapters'],
                    'transcript': res['transcript'],
                    'captions_url': f'{settings.MEDIA_URL}{rel_vtt}',
                    'quality_report': res['quality_report'],
                    'tts_model': res['tts_model'],
                    'job_id': str(job.id),
                },
                file=rel_mp4,
                file_size_bytes=file_size,
                duration_seconds=res['duration_seconds'],
                is_generated=True,
                generation_provider='google_gemini',
                generation_model=f"gemini+katex+matplotlib+{res['tts_model']}+ffmpeg",
            )

        update_job_stage(
            str(job.id),
            status=MultimediaJob.Status.COMPLETED,
            progress_percent=100,
            progress_message='Educational video ready.',
            current_stage='completed',
            mark_completed_stage='final_validation',
            extra_fields={
                'artifact_file': rel_mp4,
                'captions_file': rel_vtt,
                'storyboard_data': res['storyboard'],
                'transcript_data': res['transcript'],
                'chapters_data': res['chapters'],
                'quality_report': res['quality_report'],
                'duration_seconds': res['duration_seconds'],
                'resource': resource,
                'completed_at': timezone.now(),
            },
        )
        ActivityLog.objects.create(
            user=job.owner,
            activity_type=ActivityLog.ActivityType.VIDEO_GENERATED,
            title=f'Generated video for {job.topic}',
            description=f'Redesigned video job {job.id} completed ({res["duration_seconds"]}s).',
            metadata={'job_id': str(job.id), 'qa_passed': res['quality_report'].get('passed')},
        )
    except InterruptedError:
        mark_job_cancelled(job_id)
    except Exception:
        logger.exception('MultimediaJob video %s failed', job_id)
        mark_job_failed(job_id, 'Video generation failed. Check server logs for details.')


def execute_multimedia_podcast_job(job_id: str) -> None:
    """Execute redesigned chaptered PodcastService for a MultimediaJob (honors format_mode & cancel)."""
    from api.models import ActivityLog, MultimediaJob, Resource
    from api.services.mastery_service import build_learner_mastery_brief
    from api.services.media_jobs import is_job_cancelled, mark_job_cancelled, mark_job_failed, update_job_stage
    from api.services.podcast_service import get_podcast_service

    job = MultimediaJob.objects.select_related('owner', 'lesson__module__course', 'enrollment').filter(pk=job_id).first()
    if not job:
        logger.error('MultimediaJob %s not found', job_id)
        return
    if job.status == MultimediaJob.Status.COMPLETED:
        return
    if job.cancel_requested:
        mark_job_cancelled(job_id)
        return

    try:
        params = job.request_params or {}
        text = (job.lesson.content if job.lesson and job.lesson.content else params.get('text', '')) or job.topic
        difficulty = params.get('difficulty') or (job.enrollment.diagnosed_level if job.enrollment else 'intermediate') or 'intermediate'
        mastery_brief = ''
        style_guidance = job.enrollment.ai_system_prompt if job.enrollment else ''
        if job.owner and job.lesson:
            mastery_brief = build_learner_mastery_brief(job.owner, job.lesson.module.course).get('prompt_summary', '')

        def _check_cancel():
            return is_job_cancelled(str(job.id))

        res = get_podcast_service().generate_podcast(
            text=text,
            instruction=params.get('instruction') or None,
            person1=params.get('person1') or None,
            person2=params.get('person2') or None,
            system_prompt=style_guidance or None,
            topic_name=job.topic,
            difficulty=difficulty,
            mastery_brief=mastery_brief,
            length_mode=params.get('length_mode', 'standard'),
            format_mode=params.get('format_mode', 'detailed_discussion'),
            voice1=params.get('voice1') or None,
            voice2=params.get('voice2') or None,
            user=job.owner,
            progress_cb=lambda **kw: update_job_stage(str(job.id), **kw),
            cancel_cb=_check_cancel,
        )
        if _check_cancel():
            mark_job_cancelled(job_id)
            return

        rel_mp3 = os.path.relpath(res['audio_path'], settings.MEDIA_ROOT).replace(os.sep, '/')
        file_size = os.path.getsize(res['audio_path']) if os.path.exists(res['audio_path']) else 0

        resource = None
        if job.lesson:
            count = Resource.objects.filter(lesson=job.lesson, resource_type=Resource.ResourceType.AUDIO).count()
            resource = Resource.objects.create(
                lesson=job.lesson,
                enrollment=job.enrollment or job.lesson.enrollment,
                owner=job.owner,
                resource_type=Resource.ResourceType.AUDIO,
                title=f"{res['episode_title']} (#{count + 1})",
                content_text=res['summary'],
                content_json={
                    'schema_version': '2.0',
                    'episode_title': res['episode_title'],
                    'summary': res['summary'],
                    'key_takeaways': res['key_takeaways'],
                    'person1': res['person1'],
                    'person2': res['person2'],
                    'voice1': res['voice1'],
                    'voice2': res['voice2'],
                    'chapters': res['chapters'],
                    'transcript': res['transcript'],
                    'word_count': res['word_count'],
                    'turn_count': res['turn_count'],
                    'review_status': res['review_status'],
                    'tts_model': res['tts_model'],
                    'job_id': str(job.id),
                },
                file=rel_mp3,
                file_size_bytes=file_size,
                duration_seconds=res['duration_seconds'],
                is_generated=True,
                generation_provider='google_gemini',
                generation_model=f"gemini+{res['tts_model']}+ffmpeg",
            )

        update_job_stage(
            str(job.id),
            status=MultimediaJob.Status.COMPLETED,
            progress_percent=100,
            progress_message='Podcast episode ready.',
            current_stage='completed',
            mark_completed_stage='synthesizing_audio',
            extra_fields={
                'artifact_file': rel_mp3,
                'storyboard_data': {
                    'schema_version': '2.0',
                    'episode_title': res['episode_title'],
                    'summary': res['summary'],
                    'key_takeaways': res['key_takeaways'],
                    'person1': res['person1'],
                    'person2': res['person2'],
                    'voice1': res['voice1'],
                    'voice2': res['voice2'],
                    'format_mode': params.get('format_mode', 'detailed_discussion'),
                    'tts_model': res['tts_model'],
                },
                'transcript_data': res['transcript'],
                'chapters_data': res['chapters'],
                'quality_report': {
                    'review_status': res['review_status'],
                    'word_count': res['word_count'],
                    'turn_count': res['turn_count'],
                    'tts_model': res['tts_model'],
                    'cache_hits': res['cache_hits'],
                },
                'duration_seconds': res['duration_seconds'],
                'resource': resource,
                'completed_at': timezone.now(),
            },
        )
        ActivityLog.objects.create(
            user=job.owner,
            activity_type=ActivityLog.ActivityType.PODCAST_GENERATED,
            title=f"Generated podcast: {res['episode_title']}",
            description=f'Generated chaptered episode via Gemini TTS ({res["duration_seconds"]}s).',
            metadata={'job_id': str(job.id), 'review_status': res['review_status']},
        )
    except InterruptedError:
        mark_job_cancelled(job_id)
    except Exception:
        logger.exception('MultimediaJob podcast %s failed', job_id)
        mark_job_failed(job_id, 'Podcast generation failed. Check server logs for details.')


@shared_task(bind=True, max_retries=1, soft_time_limit=480, time_limit=540, acks_late=True)
def generate_multimedia_video_task(self, job_id: str):
    execute_multimedia_video_job(job_id)


@shared_task(bind=True, max_retries=1, soft_time_limit=300, time_limit=360, acks_late=True)
def generate_multimedia_podcast_task(self, job_id: str):
    execute_multimedia_podcast_job(job_id)


@shared_task(bind=True, max_retries=1, soft_time_limit=300, time_limit=360, acks_late=True)
def generate_video_task(self, task_id: str):
    """Legacy VideoTask wrapper routed through the redesigned audio-first EducationalVideoPipeline."""
    from api.models import ActivityLog, Resource, VideoTask
    from api.services.video_engine import EducationalVideoPipeline

    try:
        video_task = VideoTask.objects.select_related('owner', 'lesson').get(pk=task_id)
    except VideoTask.DoesNotExist:
        logger.error('VideoTask %s not found', task_id)
        return

    if video_task.status == VideoTask.Status.COMPLETED:
        return

    try:
        lesson_content = video_task.lesson.content if video_task.lesson and video_task.lesson.content else video_task.topic
        VideoTask.objects.filter(pk=task_id).update(status=VideoTask.Status.PROCESSING, progress_message='Planning visual storyboard...')

        def _legacy_cb(**kw):
            msg = kw.get('progress_message', '')
            if msg:
                VideoTask.objects.filter(pk=task_id).update(progress_message=msg)

        res = EducationalVideoPipeline(job_id=str(task_id), user=video_task.owner, progress_cb=_legacy_cb).run(
            topic=video_task.topic,
            lesson_content=lesson_content,
        )
        rel_name = os.path.relpath(res['mp4_path'], settings.MEDIA_ROOT).replace(os.sep, '/')
        rel_vtt = os.path.relpath(res['vtt_path'], settings.MEDIA_ROOT).replace(os.sep, '/')
        video_task.video_file.name = rel_name
        video_task.script_data = {
            'schema_version': '3.0',
            'storyboard': res['storyboard'],
            'chapters': res['chapters'],
            'transcript': res['transcript'],
            'captions_url': f'{settings.MEDIA_URL}{rel_vtt}',
            'quality_report': res['quality_report'],
        }
        video_task.duration_seconds = res['duration_seconds']
        video_task.status = VideoTask.Status.COMPLETED
        video_task.progress_message = 'Educational video ready.'
        video_task.completed_at = timezone.now()
        video_task.save()

        if video_task.lesson:
            existing_count = Resource.objects.filter(lesson=video_task.lesson, resource_type='video').count()
            file_size = os.path.getsize(res['mp4_path']) if os.path.exists(res['mp4_path']) else 0
            Resource.objects.create(
                lesson=video_task.lesson,
                enrollment=video_task.lesson.enrollment,
                owner=video_task.owner,
                resource_type=Resource.ResourceType.VIDEO,
                title=f'{video_task.topic} - Video #{existing_count + 1}',
                content_text=res['storyboard'].get('learning_objective', ''),
                content_json=video_task.script_data,
                file=rel_name,
                file_size_bytes=file_size,
                duration_seconds=res['duration_seconds'],
                is_generated=True,
                generation_provider='google_gemini',
                generation_model=f"gemini+katex+matplotlib+{res['tts_model']}+ffmpeg",
            )

        if video_task.owner:
            ActivityLog.objects.create(
                user=video_task.owner,
                activity_type=ActivityLog.ActivityType.VIDEO_GENERATED,
                title=f'Generated video for {video_task.topic}',
                description=f'Video task {task_id} completed.',
                metadata={'video_task_id': str(task_id)},
            )
    except Exception:
        logger.exception('VideoTask %s failed', task_id)
        VideoTask.objects.filter(pk=task_id).update(
            status=VideoTask.Status.FAILED,
            error_message='Video generation failed. Check server logs for details.',
            progress_message='Generation failed.',
            completed_at=timezone.now(),
        )


@shared_task(bind=True, max_retries=1, soft_time_limit=120, time_limit=150, acks_late=True)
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
        return

    difficulty_map = {'Beginner': 'beginner', 'Intermediate': 'intermediate', 'Advanced': 'advanced'}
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
                    title=cpt.course_title, name=cpt.course_title, description=cpt.course_description,
                    category=cpt.category, difficulty_level=cpt.difficulty_level,
                    estimated_duration=cpt.estimated_duration, thumbnail=cpt.thumbnail,
                    is_sub_topic=False, parent_topic_name='', is_popular=False, created_by=cpt.owner,
                )
                created_course_ids.append(parent.id)
                for item in plan.courses:
                    child = Course.objects.create(
                        title=item.course_name, name=item.course_name, description=item.description,
                        category=cpt.category, difficulty_level=difficulty_map.get(item.difficulty, 'beginner'),
                        estimated_duration=cpt.estimated_duration, thumbnail=cpt.thumbnail,
                        is_sub_topic=True, parent_topic_name=cpt.course_title, is_popular=False,
                        created_by=cpt.owner, prerequisites=item.prerequisites,
                    )
                    created_course_ids.append(child.id)
            else:
                item = plan.courses[0]
                single = Course.objects.create(
                    title=item.course_name, name=item.course_name, description=item.description,
                    category=cpt.category, difficulty_level=difficulty_map.get(item.difficulty, cpt.difficulty_level),
                    estimated_duration=cpt.estimated_duration, thumbnail=cpt.thumbnail,
                    is_sub_topic=True, parent_topic_name='', is_popular=False, created_by=cpt.owner,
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
