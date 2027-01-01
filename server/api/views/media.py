"""Unified MultimediaJob APIs (Video & Podcast), Gemini TTS Podcast, and Protected Media Serving (Phase C)."""

import hashlib
import hmac
import mimetypes
import os
import time
from pathlib import Path

from django.conf import settings
from django.db.models import Q
from django.http import FileResponse
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import ActivityLog, Enrollment, Lesson, MultimediaJob, Resource, User, VideoTask
from api.serializers import (
    GeneratePersonaOptionsSerializer,
    GeneratePodcastRequestSerializer,
    GenerateScenarioOptionsSerializer,
    MultimediaJobCreateSerializer,
    MultimediaJobSerializer,
    VideoTaskCreateSerializer,
    VideoTaskStatusSerializer,
)
from api.services.mastery_service import build_learner_mastery_brief
from api.services.media_jobs import dispatch_multimedia_job, is_redis_broker_reachable, mark_job_cancelled
from api.services.podcast_service import get_podcast_service
from api.tasks import (
    execute_multimedia_podcast_job,
    execute_multimedia_video_job,
    generate_multimedia_podcast_task,
    generate_multimedia_video_task,
    generate_video_task,
)
from api.throttles import MediaGenerationRateThrottle, MediaPollingRateThrottle

from .helpers import ai_error_response, parse_positive_int, user_has_lesson_access, user_has_resource_access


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


class MultimediaJobListCreateView(APIView):
    """Create or list unified video/podcast MultimediaJob records with separated polling vs creation throttles."""

    permission_classes = [permissions.IsAuthenticated]

    def get_throttles(self):
        if self.request and self.request.method == 'POST':
            return [MediaGenerationRateThrottle()]
        return [MediaPollingRateThrottle()]

    def get(self, request):
        qs = MultimediaJob.objects.filter(owner=request.user)
        job_type = request.query_params.get('job_type')
        lesson_id_raw = request.query_params.get('lesson_id')
        if job_type in (MultimediaJob.JobType.VIDEO, MultimediaJob.JobType.PODCAST):
            qs = qs.filter(job_type=job_type)
        if lesson_id_raw:
            lesson_id, err = parse_positive_int(lesson_id_raw, 'lesson_id')
            if err:
                return err
            qs = qs.filter(lesson_id=lesson_id)
        return Response({
            'jobs': MultimediaJobSerializer(qs[:25], many=True, context={'request': request}).data
        })

    def post(self, request):
        serializer = MultimediaJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        lesson = None
        if d.get('lesson_id'):
            lesson = Lesson.objects.select_related('module__course').filter(pk=d['lesson_id']).first()
            if not lesson or not user_has_lesson_access(request.user, lesson):
                return Response({'error': 'Lesson not found.'}, status=status.HTTP_404_NOT_FOUND)

        enrollment = None
        if d.get('enrollment_id'):
            enrollment = Enrollment.objects.filter(pk=d['enrollment_id'], user=request.user).first()
            if not enrollment:
                return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)

        idem_key = d.get('idempotency_key', '').strip()
        if idem_key:
            existing = MultimediaJob.objects.filter(owner=request.user, idempotency_key=idem_key).first()
            if existing:
                return Response(MultimediaJobSerializer(existing, context={'request': request}).data)

        job = MultimediaJob.objects.create(
            job_type=d['job_type'],
            owner=request.user,
            lesson=lesson,
            enrollment=enrollment,
            topic=d['topic'],
            idempotency_key=idem_key,
            request_params={
                'theme': d.get('theme', 'editorial_warm'),
                'target_scenes': d.get('target_scenes', 5),
                'voice_name': d.get('voice_name', ''),
                'text': d.get('text', ''),
                'instruction': d.get('instruction', ''),
                'person1': d.get('person1', ''),
                'person2': d.get('person2', ''),
                'voice1': d.get('voice1', ''),
                'voice2': d.get('voice2', ''),
                'length_mode': d.get('length_mode', 'standard'),
                'format_mode': d.get('format_mode', 'detailed_discussion'),
            },
        )
        if job.job_type == MultimediaJob.JobType.VIDEO:
            dispatch_multimedia_job(job, generate_multimedia_video_task, execute_multimedia_video_job)
        else:
            dispatch_multimedia_job(job, generate_multimedia_podcast_task, execute_multimedia_podcast_job)

        job.refresh_from_db()
        return Response(
            MultimediaJobSerializer(job, context={'request': request}).data,
            status=status.HTTP_202_ACCEPTED,
        )


class MultimediaJobDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, job_id):
        qs = MultimediaJob.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            qs = qs.filter(owner=request.user)
        job = qs.filter(pk=job_id).first()
        if not job:
            return Response({'detail': 'Job not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(MultimediaJobSerializer(job, context={'request': request}).data)


class MultimediaJobCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, job_id):
        job = MultimediaJob.objects.filter(pk=job_id, owner=request.user).first()
        if not job:
            return Response({'detail': 'Job not found.'}, status=status.HTTP_404_NOT_FOUND)
        if job.status in (MultimediaJob.Status.COMPLETED, MultimediaJob.Status.FAILED, MultimediaJob.Status.CANCELLED):
            return Response(MultimediaJobSerializer(job, context={'request': request}).data)
        job.cancel_requested = True
        job.save(update_fields=['cancel_requested'])
        if job.status == MultimediaJob.Status.QUEUED:
            mark_job_cancelled(str(job.id))
        job.refresh_from_db()
        return Response(MultimediaJobSerializer(job, context={'request': request}).data)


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

        if getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False):
            async_res = generate_video_task.delay(str(video_task.id))
            video_task.celery_task_id = str(getattr(async_res, 'id', '') or '')
            video_task.save(update_fields=['celery_task_id'])
        elif getattr(settings, 'USE_CELERY', True) and is_redis_broker_reachable():
            async_res = generate_video_task.delay(str(video_task.id))
            video_task.celery_task_id = str(getattr(async_res, 'id', '') or '')
            video_task.save(update_fields=['celery_task_id'])
        else:
            video_task.status = VideoTask.Status.FAILED
            video_task.error_message = 'Background worker broker (Redis) is unreachable. Use /api/media/jobs/.'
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
        difficulty = 'intermediate'
        mastery_brief = ''
        if data.get('enrollment_id'):
            enrollment = Enrollment.objects.select_related('course').filter(pk=data['enrollment_id'], user=request.user).first()
            if not enrollment:
                return Response({'error': 'Enrollment not found.'}, status=status.HTTP_404_NOT_FOUND)
            system_prompt = enrollment.ai_system_prompt or None
            difficulty = enrollment.diagnosed_level or 'intermediate'
            mastery_brief = build_learner_mastery_brief(request.user, enrollment.course).get('prompt_summary', '')

        try:
            res = get_podcast_service().generate_podcast(
                text=text,
                instruction=data.get('instruction') or None,
                person1=data.get('person1') or None,
                person2=data.get('person2') or None,
                system_prompt=system_prompt,
                topic_name=data.get('topic_name') or (lesson.title if lesson else 'Podcast'),
                difficulty=difficulty,
                mastery_brief=mastery_brief,
                length_mode=data.get('length_mode', 'standard'),
                format_mode=data.get('format_mode', 'detailed_discussion'),
                voice1=data.get('voice1') or None,
                voice2=data.get('voice2') or None,
                user=request.user,
            )
        except Exception as exc:
            return ai_error_response(exc)

        audio_path = res['audio_path']
        rel_path = os.path.relpath(audio_path, settings.MEDIA_ROOT).replace(os.sep, '/')
        audio_url = request.build_absolute_uri(f'{settings.MEDIA_URL}{rel_path}')

        resource_id = None
        if lesson:
            count = Resource.objects.filter(
                lesson=lesson, resource_type=Resource.ResourceType.AUDIO,
            ).count()
            rec = Resource.objects.create(
                lesson=lesson,
                enrollment=lesson.enrollment or (enrollment if data.get('enrollment_id') else None),
                owner=request.user,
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
                    'instruction': data.get('instruction', ''),
                    'review_status': res['review_status'],
                    'tts_model': res['tts_model'],
                },
                file=rel_path,
                file_size_bytes=os.path.getsize(audio_path) if os.path.exists(audio_path) else 0,
                duration_seconds=res['duration_seconds'],
                is_generated=True,
                generation_provider='google_gemini',
                generation_model=f"gemini+{res['tts_model']}+ffmpeg",
            )
            resource_id = rec.id

        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.PODCAST_GENERATED,
            title=f"Generated Podcast: {res['episode_title']}",
            description=f"Generated chaptered audio episode via Gemini TTS ({res['duration_seconds']}s).",
            metadata={'review_status': res['review_status'], 'tts_model': res['tts_model']},
        )
        return Response({
            'resource_id': resource_id,
            'audio_url': audio_url,
            'episode_title': res['episode_title'],
            'summary': res['summary'],
            'key_takeaways': res['key_takeaways'],
            'chapters': res['chapters'],
            'transcript': res['transcript'],
            'person1': res['person1'],
            'person2': res['person2'],
            'voice1': res['voice1'],
            'voice2': res['voice2'],
            'word_count': res['word_count'],
            'turn_count': res['turn_count'],
            'duration_seconds': res['duration_seconds'],
            'review_status': res['review_status'],
            'tts_model': res['tts_model'],
            'message': 'Podcast generated successfully.',
        })


def _sign_media_stream(user_id: int, rel_path: str, exp: int) -> str:
    payload = f'{user_id}|{rel_path}|{exp}'.encode('utf-8')
    return hmac.new(settings.SECRET_KEY.encode('utf-8'), payload, hashlib.sha256).hexdigest()


def _user_can_access_media(user, normalized: str) -> bool:
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_staff or user.is_superuser:
        return True
    if User.objects.filter(pk=user.pk, avatar=normalized).exists():
        return True
    if VideoTask.objects.filter(owner=user, video_file=normalized).exists():
        return True
    if MultimediaJob.objects.filter(
        Q(artifact_file=normalized) | Q(captions_file=normalized),
        owner=user,
    ).exists():
        return True
    res = Resource.objects.select_related(
        'lesson__module__course', 'lesson__module__enrollment', 'lesson__enrollment', 'enrollment', 'owner',
    ).filter(file=normalized).first()
    if res and user_has_resource_access(user, res):
        return True
    if normalized.endswith('.vtt'):
        sibling_mp4 = normalized[:-4] + '.mp4'
        res = Resource.objects.select_related(
            'lesson__module__course', 'lesson__module__enrollment', 'lesson__enrollment', 'enrollment', 'owner',
        ).filter(file=sibling_mp4).first()
        if res and user_has_resource_access(user, res):
            return True
        if VideoTask.objects.filter(owner=user, video_file=sibling_mp4).exists():
            return True
    return False


class MediaStreamTokenView(APIView):
    """Issues a short-lived, single-resource HMAC stream URL for native HTTP 206 Range playback.

    Avoids buffering entire MP4/MP3 files in browser RAM while NEVER exposing Bearer JWTs in URLs.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        raw_path = str(request.data.get('rel_path') or request.data.get('url') or '').strip()
        if '/api/media/' in raw_path:
            raw_path = raw_path.split('/api/media/', 1)[1].split('?', 1)[0]
        normalized = raw_path.replace('\\', '/').lstrip('/')
        if not normalized or '..' in normalized.split('/'):
            return Response({'detail': 'Invalid media path.'}, status=status.HTTP_400_BAD_REQUEST)

        media_root = Path(settings.MEDIA_ROOT).resolve()
        target = (media_root / normalized).resolve()
        if not target.is_relative_to(media_root) or not target.is_file():
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not _user_can_access_media(request.user, normalized):
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        ttl = 600  # 10 minutes
        exp = int(time.time()) + ttl
        sig = _sign_media_stream(request.user.id, normalized, exp)
        stream_url = f'{settings.MEDIA_URL}{normalized}?uid={request.user.id}&exp={exp}&sig={sig}'
        return Response({'stream_url': stream_url, 'expires_at': exp})


class ProtectedMediaView(APIView):
    """Serves MEDIA_ROOT files with path-traversal guard, ownership auth, HTTP 206 Range streaming.

    Accepts either Bearer JWT auth OR a short-lived single-path HMAC stream signature (never JWT in URL).
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request, rel_path: str):
        normalized = rel_path.replace('\\', '/').lstrip('/')
        media_root = Path(settings.MEDIA_ROOT).resolve()
        target = (media_root / normalized).resolve()
        if not target.is_relative_to(media_root) or not target.is_file():
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        actor = request.user if (request.user and request.user.is_authenticated) else None
        if actor is None:
            uid_raw = request.query_params.get('uid', '')
            exp_raw = request.query_params.get('exp', '')
            sig_raw = request.query_params.get('sig', '')
            try:
                uid = int(uid_raw)
                exp = int(exp_raw)
            except (TypeError, ValueError):
                return Response({'detail': 'Authentication credentials were not provided.'}, status=status.HTTP_401_UNAUTHORIZED)
            if exp < int(time.time()) or not sig_raw:
                return Response({'detail': 'Stream token expired or invalid.'}, status=status.HTTP_401_UNAUTHORIZED)
            expected_sig = _sign_media_stream(uid, normalized, exp)
            if not hmac.compare_digest(expected_sig, sig_raw):
                return Response({'detail': 'Invalid stream signature.'}, status=status.HTTP_403_FORBIDDEN)
            actor = User.objects.filter(pk=uid, is_active=True).first()
            if actor is None:
                return Response({'detail': 'Invalid stream user.'}, status=status.HTTP_401_UNAUTHORIZED)

        if not _user_can_access_media(actor, normalized):
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        content_type, _ = mimetypes.guess_type(str(target))
        if normalized.endswith('.vtt'):
            content_type = 'text/vtt; charset=utf-8'
        content_type = content_type or 'application/octet-stream'
        file_size = target.stat().st_size

        # Support single-range HTTP 206 Partial Content for large MP4/MP3 streaming & seeking.
        range_header = (request.headers.get('Range') or '').strip()
        if range_header.startswith('bytes='):
            spec = range_header[6:].split(',', 1)[0].strip()
            try:
                if spec.startswith('-'):
                    suffix = int(spec[1:])
                    if suffix <= 0:
                        raise ValueError('Invalid suffix length')
                    start = max(0, file_size - suffix)
                    end = file_size - 1
                else:
                    parts = spec.split('-', 1)
                    start = int(parts[0])
                    end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
                if start < 0 or end >= file_size or start > end:
                    raise ValueError('Range out of bounds')
            except ValueError:
                resp_416 = Response({'detail': 'Requested range not satisfiable.'}, status=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE)
                resp_416['Content-Range'] = f'bytes */{file_size}'
                return resp_416

            length = end - start + 1

            def _stream_slice(path: Path, offset: int, count: int, chunk_size: int = 65536):
                remaining = count
                with open(path, 'rb') as fh:
                    fh.seek(offset)
                    while remaining > 0:
                        chunk = fh.read(min(chunk_size, remaining))
                        if not chunk:
                            break
                        remaining -= len(chunk)
                        yield chunk

            from django.http import StreamingHttpResponse

            response = StreamingHttpResponse(
                _stream_slice(target, start, length),
                status=status.HTTP_206_PARTIAL_CONTENT,
                content_type=content_type,
            )
            response['Content-Range'] = f'bytes {start}-{end}/{file_size}'
            response['Content-Length'] = str(length)
            response['Accept-Ranges'] = 'bytes'
            response['X-Content-Type-Options'] = 'nosniff'
            return response

        response = FileResponse(open(target, 'rb'), content_type=content_type)
        response['Content-Length'] = str(file_size)
        response['Accept-Ranges'] = 'bytes'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
