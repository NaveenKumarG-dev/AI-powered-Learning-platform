"""Phase D Regression Tests: Range Streaming, Job Reaper, Inline KaTeX, 26 Oracles, OpenAPI & Telemetry."""

from __future__ import annotations

import os
import tempfile
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    ChatHistory,
    CodingProblem,
    Course,
    Enrollment,
    Lesson,
    Module,
    MultimediaJob,
    PersonalizedSyllabus,
    Resource,
    TokenUsage,
    User,
)
from api.services.coding_verification_service import ORACLES, outputs_match, verify_coding_problem_spec
from api.services.media_jobs import dispatch_multimedia_job, reap_stale_multimedia_jobs
from api.services.podcast_service import FORMAT_GUIDANCE_MAP
from api.services.video_engine.renderer import _clean_step_label, _esc_with_inline_math


class PhaseDQualityAndOpsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='phased@example.com', password='StrongPassword!123', full_name='PhaseD User',
        )
        self.staff = User.objects.create_superuser(
            email='staffd@example.com', password='StrongPassword!123', full_name='Staff D',
        )
        self.other = User.objects.create_user(
            email='otherd@example.com', password='StrongPassword!123', full_name='Other D',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)

        self.course = Course.objects.create(title='Phase D Course', name='Phase D Course', category='mathematics')
        self.mod = Module.objects.create(course=self.course, title='Mod 1', order=1)
        self.lesson = Lesson.objects.create(module=self.mod, title='Bayes', order=1, content='Bayes updates priors.')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)

    def test_protected_media_supports_http_206_range_and_rejects_416(self):
        payload = b'0123456789ABCDEFGHIJ'
        with tempfile.TemporaryDirectory() as media_tmp:
            with override_settings(MEDIA_ROOT=media_tmp):
                vid_dir = os.path.join(media_tmp, 'videos')
                os.makedirs(vid_dir, exist_ok=True)
                with open(os.path.join(vid_dir, 'stream.mp4'), 'wb') as fh:
                    fh.write(payload)
                Resource.objects.create(
                    lesson=self.lesson, resource_type=Resource.ResourceType.VIDEO,
                    title='Stream', file='videos/stream.mp4',
                )

                r206 = self.client.get('/api/media/videos/stream.mp4', HTTP_RANGE='bytes=4-9')
                self.assertEqual(r206.status_code, 206)
                self.assertEqual(r206['Content-Range'], 'bytes 4-9/20')
                self.assertEqual(r206['Accept-Ranges'], 'bytes')
                self.assertEqual(b''.join(r206.streaming_content), b'456789')

                rsuf = self.client.get('/api/media/videos/stream.mp4', HTTP_RANGE='bytes=-5')
                self.assertEqual(rsuf.status_code, 206)
                self.assertEqual(b''.join(rsuf.streaming_content), b'FGHIJ')

                r416 = self.client.get('/api/media/videos/stream.mp4', HTTP_RANGE='bytes=99-120')
                self.assertEqual(r416.status_code, 416)
                self.assertEqual(r416['Content-Range'], 'bytes */20')

                other_client = APIClient()
                other_client.force_authenticate(user=self.other)
                self.assertEqual(other_client.get('/api/media/videos/stream.mp4', HTTP_RANGE='bytes=0-3').status_code, 404)

    def test_stale_job_reaper_and_prod_local_thread_block(self):
        job = MultimediaJob.objects.create(
            job_type=MultimediaJob.JobType.VIDEO,
            owner=self.user,
            topic='Stale Job',
            status=MultimediaJob.Status.SYNTHESIZING_AUDIO,
        )
        MultimediaJob.objects.filter(pk=job.pk).update(updated_at=timezone.now() - timedelta(minutes=90))

        dry = reap_stale_multimedia_jobs(max_age_minutes=30, dry_run=True)
        self.assertEqual(dry, {'matched': 1, 'reaped': 0})
        job.refresh_from_db()
        self.assertEqual(job.status, MultimediaJob.Status.SYNTHESIZING_AUDIO)

        call_command('reap_stale_multimedia_jobs', '--max-age-minutes=30')
        job.refresh_from_db()
        self.assertEqual(job.status, MultimediaJob.Status.FAILED)
        self.assertIn('expired', job.error_message.lower())

        # Ensure prod-like config blocks silent local_thread fallback when Redis is offline
        job2 = MultimediaJob.objects.create(
            job_type=MultimediaJob.JobType.PODCAST, owner=self.user, topic='No Broker',
        )
        with override_settings(
            DEBUG=False,
            MEDIA_ALLOW_LOCAL_THREAD=False,
            CELERY_TASK_ALWAYS_EAGER=False,
            MEDIA_DISPATCH_MODE='thread',
        ):
            backend = dispatch_multimedia_job(job2, None, lambda _id: None)
        self.assertEqual(backend, 'unavailable')
        job2.refresh_from_db()
        self.assertEqual(job2.status, MultimediaJob.Status.FAILED)

    def test_renderer_strips_redundant_step_label_and_marks_inline_math_safely(self):
        self.assertEqual(_clean_step_label('Step 1: Joint Probability'), 'Joint Probability')
        self.assertEqual(_clean_step_label('STEP 2 - Posterior'), 'Posterior')

        rendered = _esc_with_inline_math(r'Formula $P(A \mid B)$ and <script>alert(1)</script>')
        self.assertIn('data-inline-latex="P(A \\mid B)"', rendered)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', rendered)
        self.assertNotIn('<script>', rendered)

        bare = _esc_with_inline_math(r'Bayes rule: P(A|B) = \frac{P(B|A)P(A)}{P(B)}')
        self.assertIn('data-inline-latex=', bare)
        self.assertIn('\\frac{P(B|A)P(A)}{P(B)}', bare)

    def test_expanded_26_oracles_and_mutant_rejection(self):
        self.assertGreaterEqual(len(ORACLES), 26)
        self.assertTrue(outputs_match('3', ORACLES['binary_search']('1 3 5 7 9\n7')))
        self.assertTrue(outputs_match('15', ORACLES['matrix_trace']('1 2 3\n4 5 6\n7 8 9')))
        self.assertTrue(outputs_match('2', ORACLES['std_dev']('2 4 4 4 5 5 7 9')))
        self.assertTrue(outputs_match('3', ORACLES['levenshtein_distance']('kitten\nsitting')))
        self.assertTrue(outputs_match('a3b2c1', ORACLES['run_length_encode']('aaabbc')))
        self.assertTrue(outputs_match('0.25', ORACLES['sigmoid_derivative']('0')))
        self.assertFalse(outputs_match('0.5', ORACLES['sigmoid_derivative']('0')))

        bad = verify_coding_problem_spec(
            starter_code='def solve(x):\n    return x\n',
            reference_solution='import subprocess\ndef solve(x):\n    return subprocess.check_output(x).decode()\n',
            tests=[{'input_data': '1', 'expected_output': '1'}, {'input_data': '2', 'expected_output': '2'}],
        )
        self.assertEqual(bad.verification_status, 'invalid')

    def test_podcast_format_modes_exist(self):
        for key in ('quick_concept', 'detailed_discussion', 'guided_revision', 'misconception_focus'):
            self.assertIn(key, FORMAT_GUIDANCE_MAP)

    def test_health_ready_prompt_drift_and_admin_telemetry_and_openapi(self):
        with override_settings(AI_PROMPT_VERSION='2.0.0', AI_EXPECTED_PROMPT_VERSION='3.0.0'):
            rh = self.client.get('/api/health/ready/')
        self.assertEqual(rh.status_code, 200)
        self.assertTrue(rh.data['prompt_version_drift'])
        self.assertEqual(rh.data['prompt_version'], '2.0.0')

        # Seed real telemetry rows
        TokenUsage.objects.create(
            user=self.user, activity_type='chat', provider='google_gemini',
            model_name='gemini-3.5-flash-lite', input_tokens=1000, output_tokens=500,
            latency_ms=420, retry_count=0, status=TokenUsage.Status.SUCCESS, is_estimated=False,
        )
        TokenUsage.objects.create(
            user=self.user, activity_type='chat', provider='google_gemini',
            model_name='gemini-3.5-flash-lite', input_tokens=200, output_tokens=0,
            latency_ms=1100, retry_count=2, status=TokenUsage.Status.ERROR, is_estimated=False,
        )
        PersonalizedSyllabus.objects.create(enrollment=self.enrollment, syllabus_data={'modules': []}, review_status='needs_review')
        CodingProblem.objects.create(
            course=self.course, title='P1', problem_statement='s',
            verification_status=CodingProblem.VerificationStatus.ORACLE_VERIFIED,
        )
        ChatHistory.objects.create(enrollment=self.enrollment, role=ChatHistory.Role.ASSISTANT, content='No sources.', citations=[])

        rs = self.staff_client.get('/api/admin/stats/')
        self.assertEqual(rs.status_code, 200)
        tel = rs.data['telemetry']
        self.assertEqual(tel['latency_sample_count'], 2)
        self.assertIsNotNone(tel['latency_p50_ms'])
        self.assertIsNotNone(tel['latency_p95_ms'])
        self.assertEqual(tel['error_rate'], 0.5)
        self.assertEqual(tel['retry_rate'], 0.5)
        self.assertIn('NOT actual billed', tel['cost_disclaimer'])
        self.assertEqual(tel['syllabus_review']['needs_review_or_rejected'], 1)
        self.assertEqual(tel['rag']['zero_citation_turns'], 1)

        # OpenAPI schema strictly staff-only
        self.assertEqual(self.client.get('/api/schema/').status_code, 403)
        r_schema = self.staff_client.get('/api/schema/')
        self.assertEqual(r_schema.status_code, 200)
        self.assertIn('openapi', r_schema.content.decode('utf-8'))
