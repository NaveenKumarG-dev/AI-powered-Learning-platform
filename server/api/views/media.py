"""Video generation (Celery), podcast generation (FFmpeg), and authenticated media serving."""

import mimetypes
import os
from pathlib import Path

from django.conf import settings
from django.http import FileResponse
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import ActivityLog, Enrollment, Lesson, Resource, User, VideoTask
from api.serializers import (
    GeneratePersonaOptionsSerializer,
    GeneratePodcastRequestSerializer,
    GenerateScenarioOptionsSerializer,
    VideoTaskCreateSerializer,
    VideoTaskStatusSerializer,
)
from api.services.podcast_service import get_podcast_service
from api.tasks import generate_video_task
from api.throttles import MediaGenerationRateThrottle

from .helpers import ai_error_response, user_has_lesson_access


def _resolve_podcast_text(request, lesson_id, fallback_text: str):
    if lesson_id:
        lesson = Lesson.objects.select_related('module__course').filter(pk=lesson_id).first()
        if not lesson or not user_has_lesson_access(request.user, lesson):
            return None, None, Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)
        text = lesson.content or fallback_text
        if not text:
            return None, None, Response({'error': 'Lesson content is empty.'}, status=status.HTTP_400_BAD_REQUEST)
        return lesson, text, None
    if not fallback_text.strip():
        return None, None, Response({'error': 'lesson_id or text is required.'}, status=status.HTTP_400_BAD_REQUEST)
    return None, fallback_text, None


class GenerateVideoView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [MediaGenerationRateThrottle]

    def post(self, request):
        serializer = VideoTaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lesson_id = serializer.validated_data.get('lesson_id')

        if lesson_id:
            lesson = Lesson.objects.select_related('module__course').filter(pk=lesson_id).first()
            if not lesson or not user_has_lesson_access(request.user, lesson):
                return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)

        idem_key = serializer.validated_data.get('idempotency_key', '').strip()
        if idem_key:
            existing = VideoTask.objects.filter(owner=request.user, idempotency_key=idem_key).first()
            if existing:
                return Response(VideoTaskStatusSerializer(existing, context={'request': request}).data)

        video_task = VideoTask.objects.create(
            owner=request.user,
            topic=serializer.validated_data['topic'],
            lesson_id=lesson_id,
            idempotency_key=idem_key,
        )

        if getattr(settings, 'USE_CELERY', True) or getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False):
            async_res = generate_video_task.delay(str(video_task.id))
            video_task.celery_task_id = str(getattr(async_res, 'id', '') or '')
            video_task.save(update_fields=['celery_task_id'])
        else:
            video_task.status = VideoTask.Status.FAILED
            video_task.error_message = 'Background worker queue is disabled.'
            video_task.save(update_fields=['status', 'error_message'])
            return Response(
                VideoTaskStatusSerializer(video_task, context={'request': request}).data,
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        video_task.refresh_from_db()
        return Response(
            VideoTaskStatusSerializer(video_task, context={'request': request}).data,
            status=status.HTTP_202_ACCEPTED,
        )


class VideoTaskStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, task_id):
        qs = VideoTask.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            qs = qs.filter(owner=request.user)
        task = qs.filter(pk=task_id).first()
        if not task:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(VideoTaskStatusSerializer(task, context={'request': request}).data)


class GeneratePersonaOptionsView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [MediaGenerationRateThrottle]

    def post(self, request):
        serializer = GeneratePersonaOptionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _, text, err = _resolve_podcast_text(
            request,
            serializer.validated_data.get('lesson_id'),
            serializer.validated_data.get('text', ''),
        )
        if err:
            return err
        try:
            options = get_podcast_service().generate_persona_options(text, user=request.user)
        except Exception as exc:
            return ai_error_response(exc)
        return Response({'options': options})


class GenerateScenarioOptionsView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [MediaGenerationRateThrottle]

    def post(self, request):
        serializer = GenerateScenarioOptionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _, text, err = _resolve_podcast_text(
            request,
            serializer.validated_data.get('lesson_id'),
            serializer.validated_data.get('text', ''),
        )
        if err:
            return err
        try:
            options = get_podcast_service().generate_scenario_options(
                text,
                serializer.validated_data.get('personas'),
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)
        return Response({'options': options})


class GeneratePodcastView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [MediaGenerationRateThrottle]

    def post(self, request):
        serializer = GeneratePodcastRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        lesson, text, err = _resolve_podcast_text(request, data.get('lesson_id'), data.get('text', ''))
        if err:
            return err

        system_prompt = None
        if data.get('enrollment_id'):
            enrollment = Enrollment.objects.filter(pk=data['enrollment_id'], user=request.user).first()
            if not enrollment:
                return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
            system_prompt = enrollment.ai_system_prompt or None

        try:
            res = get_podcast_service().generate_podcast(
                text=text,
                instruction=data.get('instruction') or None,
                person1=data.get('person1') or None,
                person2=data.get('person2') or None,
                system_prompt=system_prompt,
                topic_name=data.get('topic_name') or (lesson.title if lesson else 'Podcast'),
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        audio_path = res['audio_path']
        rel_path = os.path.relpath(audio_path, settings.MEDIA_ROOT).replace(os.sep, '/')
        audio_url = request.build_absolute_uri(f'{settings.MEDIA_URL}{rel_path}')

        if lesson:
            count = Resource.objects.filter(lesson=lesson, resource_type=Resource.ResourceType.AUDIO).count()
            Resource.objects.create(
                lesson=lesson,
                resource_type=Resource.ResourceType.AUDIO,
                title=f"{data.get('topic_name') or lesson.title} - Podcast #{count + 1}",
                content_text=f"Podcast: {res['person1']} & {res['person2']}",
                content_json={
                    'person1': res['person1'],
                    'person2': res['person2'],
                    'instruction': data.get('instruction', ''),
                    'review_status': res['review_status'],
                },
                file=rel_path,
                file_size_bytes=os.path.getsize(audio_path) if os.path.exists(audio_path) else 0,
                duration_seconds=res['duration_seconds'],
                is_generated=True,
                generation_provider='google_gemini',
                generation_model='gemini+edge-tts+ffmpeg',
            )

        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.PODCAST_GENERATED,
            title='Generated Podcast',
            description='Generated audio podcast via Gemini and Edge-TTS.',
            metadata={'review_status': res['review_status']},
        )
        return Response({
            'audio_url': audio_url,
            'duration_seconds': res['duration_seconds'],
            'review_status': res['review_status'],
            'message': 'Podcast generated successfully.',
        })


class ProtectedMediaView(APIView):
    """Serves MEDIA_ROOT files when DEBUG=False with path-traversal AND ownership authorization."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, rel_path: str):
        normalized = rel_path.replace('\\', '/').lstrip('/')
        media_root = Path(settings.MEDIA_ROOT).resolve()
        target = (media_root / normalized).resolve()
        if not target.is_relative_to(media_root) or not target.is_file():
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Enforce object-level ownership before opening file (404 prevents existence leaks).
        authorized = bool(request.user.is_staff or request.user.is_superuser)
        if not authorized:
            # 1. User avatar owned by requesting user
            if User.objects.filter(pk=request.user.pk, avatar=normalized).exists():
                authorized = True
            # 2. Generated video task owned by requesting user
            elif VideoTask.objects.filter(owner=request.user, video_file=normalized).exists():
                authorized = True
            # 3. Lesson resource belonging to an enrolled/authored course (or public catalog course)
            else:
                res = Resource.objects.select_related('lesson__module__course').filter(file=normalized).first()
                if res and user_has_lesson_access(request.user, res.lesson):
                    authorized = True

        if not authorized:
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        content_type, _ = mimetypes.guess_type(str(target))
        response = FileResponse(
            open(target, 'rb'),
            content_type=content_type or 'application/octet-stream',
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response
