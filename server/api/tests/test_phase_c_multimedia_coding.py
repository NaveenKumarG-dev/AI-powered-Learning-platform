"""Phase C Regression Tests: Gemini TTS, Video Engine, MultimediaJob, and Oracle Coding Verification."""

from __future__ import annotations

import os
import shutil
import tempfile
import wave
from unittest.mock import MagicMock, patch

import numpy as np
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from pydantic import ValidationError
from rest_framework.test import APIClient

from api.models import (
    CodingProblem,
    Course,
    Enrollment,
    Lesson,
    Module,
    MultimediaJob,
    TokenUsage,
    User,
)
from api.services.ai.rag import _repair_json_latex_escapes
from api.services.coding_verification_service import (
    ORACLES,
    validate_python_ast_contract,
    verify_coding_problem_spec,
)
from api.services.tts_service import (
    GeminiTTSService,
    TTSSynthesisResult,
    create_silence_wav,
    prepare_spoken_text,
    probe_audio_duration,
)
from api.services.video_engine.charts import safe_eval_math_expr
from api.services.video_engine.pipeline import EducationalVideoPipeline, build_webvtt
from api.services.video_engine.schemas import VideoStoryboard


def _make_fake_pcm_bytes(duration_s: float = 0.6, rate: int = 24000) -> bytes:
    """Create tiny valid signed 16-bit PCM sine wave bytes for realistic audio/FFmpeg tests."""
    t = np.linspace(0, duration_s, int(rate * duration_s), endpoint=False)
    samples = (0.3 * 32767 * np.sin(2 * np.pi * 440.0 * t)).astype('<i2')
    return samples.tobytes()


class PhaseCMultimediaAndCodingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='phasec@example.com', password='StrongPassword!123', full_name='PhaseC Learner',
        )
        self.other = User.objects.create_user(
            email='otherc@example.com', password='StrongPassword!123', full_name='Other User',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.course = Course.objects.create(title='Phase C Course', name='Phase C Course', category='mathematics')
        self.mod = Module.objects.create(course=self.course, title='Module 1', order=1)
        self.lesson = Lesson.objects.create(module=self.mod, title='Bayes Intro', order=1, content='Bayes updates priors.')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)

    # ── Phase B carry-over: P(A \nmid B) LaTeX repair ─────────────────────────

    def test_repair_json_latex_escapes_probability_nmid(self):
        fixed = _repair_json_latex_escapes(r'Compute $P(A \nmid B)$ and $a \nmid b$.')
        self.assertIn(r'P(A \mid B)', fixed)
        self.assertIn(r'a \nmid b', fixed)

    # ── Subphase C1: Centralized Gemini TTS ───────────────────────────────────

    def test_prepare_spoken_text_normalizes_latex(self):
        out = prepare_spoken_text(r'Compute $\frac{a}{b}$ with $\alpha$ and $P(A \mid B)$ **now**.')
        self.assertIn('a over b', out)
        self.assertIn('alpha', out)
        self.assertIn('given', out)
        self.assertNotIn('$', out)
        self.assertNotIn('**', out)

    def test_tts_caches_handles_pcm_and_tracks_usage(self):
        with tempfile.TemporaryDirectory() as media_tmp:
            with override_settings(MEDIA_ROOT=media_tmp):
                fake_client = MagicMock()
                fake_inline = MagicMock(data=_make_fake_pcm_bytes(0.7), mime_type='audio/L16;codec=pcm;rate=24000')
                fake_part = MagicMock(inline_data=fake_inline)
                fake_resp = MagicMock()
                fake_resp.candidates = [MagicMock(content=MagicMock(parts=[fake_part]))]
                fake_resp.usage_metadata = MagicMock(prompt_token_count=12, candidates_token_count=85)
                fake_client.models.generate_content.return_value = fake_resp

                svc = GeminiTTSService(client=fake_client)
                r1 = svc.synthesize_text('Bayes theorem updates prior beliefs.', user=self.user)
                self.assertFalse(r1.cache_hit)
                self.assertGreater(r1.duration_seconds, 0.4)
                self.assertTrue(os.path.exists(r1.audio_path))
                self.assertEqual(TokenUsage.objects.filter(user=self.user, activity_type='tts', is_estimated=False).count(), 1)

                # Second call MUST hit SHA-256 disk cache without calling Gemini again!
                r2 = svc.synthesize_text('Bayes theorem updates prior beliefs.', user=self.user)
                self.assertTrue(r2.cache_hit)
                self.assertEqual(fake_client.models.generate_content.call_count, 1)

    # ── Subphase C2: Video Storyboard Diversity & AST-Safe Charts ─────────────

    def test_storyboard_rejects_repetitive_layouts(self):
        with self.assertRaises(ValidationError):
            VideoStoryboard.model_validate({
                'topic': 'Repetitive',
                'learning_objective': 'Test diversity rule.',
                'scenes': [
                    {
                        'scene_id': f's{i}',
                        'scene_type': 'concept_definition',
                        'chapter_title': f'C{i}',
                        'title': f'T{i}',
                        'term': 'Term',
                        'formal_statement': 'Some formal definition sentence here.',
                        'narration_beats': [{'text': 'This is one short narration beat.'}],
                    }
                    for i in range(4)
                ],
            })

    def test_safe_eval_math_expr_blocks_code_execution(self):
        xs = np.array([-2.0, 0.0, 2.0])
        np.testing.assert_allclose(safe_eval_math_expr('x**2 + 1', xs), [5.0, 1.0, 5.0])
        sig = safe_eval_math_expr('sigmoid(x)', np.array([0.0]))
        self.assertAlmostEqual(float(sig[0]), 0.5, places=6)

        for evil in ("__import__('os').system('echo pwn')", "eval('1+1')", "x.__class__", "open('/etc/passwd')"):
            with self.assertRaises(ValueError):
                safe_eval_math_expr(evil, xs)

    def test_webvtt_builder_format(self):
        vtt = build_webvtt([
            {'start_seconds': 0.0, 'end_seconds': 2.5, 'text': 'Hello learners.'},
            {'start_seconds': 2.5, 'end_seconds': 5.1, 'text': 'Let us derive Bayes rule.'},
        ])
        self.assertTrue(vtt.startswith('WEBVTT'))
        self.assertIn('00:00:00.000 --> 00:00:02.500', vtt)

    def test_video_pipeline_end_to_end_local_render_and_qa(self):
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            self.skipTest('FFmpeg not available')

        with tempfile.TemporaryDirectory() as media_tmp:
            with override_settings(MEDIA_ROOT=media_tmp):
                # Mock TTS with real sine-wave WAVs so we verify Chromium + KaTeX + Matplotlib + Pygments + FFmpeg + QA
                def _fake_synth(text, *, voice_name=None, pronunciation_hint='', output_path=None, user=None, **_kw):
                    pcm = _make_fake_pcm_bytes(0.8)
                    with wave.open(output_path, 'wb') as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(24000)
                        wf.writeframes(pcm)
                    return TTSSynthesisResult(
                        audio_path=output_path,
                        duration_seconds=probe_audio_duration(output_path),
                        model_used='mock-tts',
                        voice_name='Kore',
                        cache_hit=False,
                        input_tokens=0,
                        output_tokens=0,
                        latency_ms=1,
                    )

                mock_tts = MagicMock(primary_model='mock-tts')
                mock_tts.synthesize_text.side_effect = _fake_synth

                storyboard = {
                    'theme': 'editorial_warm',
                    'topic': 'Bayes & Regularization Test',
                    'learning_objective': 'Verify diverse scene rendering and audio-first sync.',
                    'target_difficulty': 'intermediate',
                    'scenes': [
                        {
                            'scene_id': 'intro', 'scene_type': 'title_intro', 'chapter_title': 'Intro',
                            'title': 'Bayes Theorem', 'subtitle': 'Updating Beliefs',
                            'learning_objective': 'Compute posterior probability.',
                            'prerequisites': ['Conditional Prob'],
                            'narration_beats': [{'text': 'Welcome to this concise Bayes theorem walkthrough.', 'reveal_step': 0}],
                        },
                        {
                            'scene_id': 'eq', 'scene_type': 'equation_derivation', 'chapter_title': 'Formula',
                            'title': 'Posterior Derivation',
                            'steps': [
                                {'label': 'Joint', 'latex': r'P(A, B) = P(B \mid A)P(A)', 'note': 'Product rule'},
                                {'label': 'Bayes', 'latex': r'P(A \mid B) = \frac{P(B \mid A)P(A)}{P(B)}', 'note': 'Normalize'},
                            ],
                            'narration_beats': [
                                {'text': 'Start with the joint probability product rule.', 'reveal_step': 0},
                                {'text': 'Divide by marginal evidence to obtain the posterior.', 'reveal_step': 1},
                            ],
                        },
                        {
                            'scene_id': 'plot', 'scene_type': 'math_plot', 'chapter_title': 'Chart',
                            'title': 'Convex Loss Curve', 'chart_kind': 'line_function',
                            'x_min': -2.0, 'x_max': 2.0,
                            'series': [{'label': 'f(x)=x^2', 'expr': 'x**2'}],
                            'caption': 'Quadratic loss has one global minimum.',
                            'narration_beats': [{'text': 'Observe the smooth convex parabola centered at zero.', 'reveal_step': 0}],
                        },
                        {
                            'scene_id': 'code', 'scene_type': 'code_walkthrough', 'chapter_title': 'Code',
                            'title': 'Python Implementation', 'language': 'python',
                            'code': 'def bayes(prior, sens, fpr):\n    ev = sens * prior + fpr * (1 - prior)\n    return (sens * prior) / ev',
                            'highlights': [{'lines': [2], 'note': 'Total probability denominator'}, {'lines': [3], 'note': 'Posterior ratio'}],
                            'output_preview': '0.0917',
                            'narration_beats': [
                                {'text': 'First compute the total probability of a positive test.', 'reveal_step': 0},
                                {'text': 'Then divide true positives by total positives.', 'reveal_step': 1},
                            ],
                        },
                    ],
                }
                res = EducationalVideoPipeline(job_id='test-vid-1', user=self.user, tts_service=mock_tts).run(
                    topic='Bayes Test',
                    lesson_content='Bayes',
                    storyboard_override=storyboard,
                )
                qa = res['quality_report']
                self.assertTrue(qa['passed'], f"QA failed: {qa['issues']}")
                self.assertEqual(qa['scene_diversity_count'], 4)
                self.assertEqual(qa['blank_frame_count'], 0)
                self.assertEqual(qa['overflow_frame_count'], 0)
                self.assertTrue(qa['captions']['valid'])
                self.assertLessEqual(qa['mp4']['av_duration_delta_seconds'], 0.75)
                self.assertTrue(os.path.exists(res['mp4_path']))
                self.assertTrue(os.path.exists(res['vtt_path']))

    # ── Shared MultimediaJob Lifecycle & Protected Media Ownership ────────────

    def test_multimedia_job_ownership_cancel_and_protected_media(self):
        with tempfile.TemporaryDirectory() as media_tmp:
            with override_settings(MEDIA_ROOT=media_tmp, DEBUG=False):
                job = MultimediaJob.objects.create(
                    job_type=MultimediaJob.JobType.VIDEO,
                    owner=self.user,
                    lesson=self.lesson,
                    topic='Owned Video',
                    status=MultimediaJob.Status.QUEUED,
                )
                job.artifact_file.save('owned.mp4', ContentFile(b'fake-mp4-bytes'))
                job.captions_file.save('owned.vtt', ContentFile(b'WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHi\n'))

                # Owner can view & download; other user gets 404 on both status & media!
                self.assertEqual(self.client.get(f'/api/media/jobs/{job.id}/').status_code, 200)
                r_mp4 = self.client.get(f'/api/media/{job.artifact_file.name}')
                r_vtt = self.client.get(f'/api/media/{job.captions_file.name}')
                try:
                    self.assertEqual(r_mp4.status_code, 200)
                    self.assertEqual(r_vtt.status_code, 200)
                finally:
                    for resp in (r_mp4, r_vtt):
                        for closer in getattr(resp, '_resource_closers', ()):
                            closer()
                        if hasattr(resp, 'streaming_content') and hasattr(resp.streaming_content, 'close'):
                            resp.streaming_content.close()

                other_client = APIClient()
                other_client.force_authenticate(user=self.other)
                self.assertEqual(other_client.get(f'/api/media/jobs/{job.id}/').status_code, 404)
                self.assertEqual(other_client.get(f'/api/media/{job.artifact_file.name}').status_code, 404)
                self.assertEqual(other_client.post(f'/api/media/jobs/{job.id}/cancel/').status_code, 404)

                # Owner cancels queued job cleanly
                cancel_res = self.client.post(f'/api/media/jobs/{job.id}/cancel/')
                self.assertEqual(cancel_res.status_code, 200)
                self.assertEqual(cancel_res.data['status'], 'cancelled')

    # ── Subphase C4: Coding AST Safety & Independent Oracle Verification ──────

    def test_coding_ast_and_oracle_verification(self):
        # Rejects unsafe imports/calls
        bad = validate_python_ast_contract('import os\ndef solve(x):\n    return os.getcwd()')
        self.assertTrue(any('os' in i for i in bad))

        # Catches hallucinated AI expected_output even if AI reference_solution shares the bug!
        wrong = verify_coding_problem_spec(
            starter_code='def solve(raw_input: str) -> str:\n    return ""\n',
            reference_solution='def solve(raw_input: str) -> str:\n    return "7"\n',
            oracle_key='l2_norm',
            tests=[
                {'input_data': '3 4', 'expected_output': '7', 'is_hidden': False},
                {'input_data': '6 8', 'expected_output': '14', 'is_hidden': True},
            ],
        )
        self.assertEqual(wrong.verification_status, 'invalid')
        self.assertFalse(wrong.is_verified)
        self.assertEqual(len(wrong.mismatched_cases), 2)

        # Accepts accurate oracle-backed tests
        good = verify_coding_problem_spec(
            starter_code='def solve(raw_input: str) -> str:\n    return ""\n',
            reference_solution='import math\ndef solve(raw_input: str) -> str:\n    return str(math.sqrt(sum(float(v)**2 for v in raw_input.split())))\n',
            oracle_key='l2_norm',
            tests=[
                {'input_data': '3 4', 'expected_output': '5.0', 'is_hidden': False},
                {'input_data': '5 12', 'expected_output': '13', 'is_hidden': True},
            ],
        )
        self.assertEqual(good.verification_status, 'oracle_verified')
        self.assertTrue(good.is_verified)
        self.assertGreaterEqual(len(ORACLES), 20)

        # No oracle + no Docker -> static_checked (NOT verified!)
        unmatched = verify_coding_problem_spec(
            starter_code='def solve(raw_input: str) -> str:\n    return ""\n',
            reference_solution='def solve(raw_input: str) -> str:\n    return raw_input.strip()\n',
            oracle_key='',
            tests=[
                {'input_data': 'alpha', 'expected_output': 'alpha', 'is_hidden': False},
                {'input_data': 'beta', 'expected_output': 'beta', 'is_hidden': True},
            ],
        )
        self.assertEqual(unmatched.verification_status, 'static_checked')
        self.assertFalse(unmatched.is_verified)

    def test_unverified_coding_submission_blocked_and_no_mastery_leak(self):
        prob = CodingProblem.objects.create(
            course=self.course, module=self.mod, lesson=self.lesson,
            title='Practice Test', problem_statement='Return x.',
            starter_code='def solve(raw_input: str) -> str:\n    return ""\n',
            verification_status=CodingProblem.VerificationStatus.STATIC_CHECKED,
            is_verified=False,
        )
        res = self.client.post('/api/coding/submissions/', {
            'enrollment_id': self.enrollment.id,
            'problem_id': prob.id,
            'source_code': 'def solve(x):\n    return x\n',
            'language': 'python',
        }, format='json')
        self.assertIn(res.status_code, (409, 503))

        # Reference solution must NEVER leak via API serializer!
        detail = self.client.get(f'/api/coding/problems/{prob.id}/')
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn('reference_solution', detail.data)
        self.assertEqual(detail.data['verification_status'], 'static_checked')
        # Also verify create_silence_wav helper returns exact duration
        with tempfile.TemporaryDirectory() as tmp:
            p = create_silence_wav(0.3, os.path.join(tmp, 's.wav'))
            self.assertAlmostEqual(probe_audio_duration(p), 0.3, delta=0.05)

    def test_podcast_api_uses_shared_tts_and_persists_transcript(self):
        with tempfile.TemporaryDirectory() as media_tmp:
            with override_settings(MEDIA_ROOT=media_tmp):
                fake_podcast = {
                    'audio_path': os.path.join(media_tmp, 'podcasts', 'ep1.mp3'),
                    'duration_seconds': 42,
                    'episode_title': 'Bayes Deep Dive',
                    'summary': 'Explains priors and base rates.',
                    'key_takeaways': ['Never ignore priors.'],
                    'chapters': [{'title': 'Intro', 'start_seconds': 0.0, 'end_seconds': 42.0}],
                    'transcript': [{'index': 0, 'speaker': 'Dr. Maya', 'voice': 'Kore', 'chapter_title': 'Intro', 'text': 'Welcome.', 'start_seconds': 0.0, 'end_seconds': 4.0}],
                    'word_count': 200,
                    'turn_count': 1,
                    'review_status': 'approved',
                    'review_feedback': '',
                    'person1': 'Dr. Maya',
                    'person2': 'Alex',
                    'voice1': 'Kore',
                    'voice2': 'Puck',
                    'tts_model': 'gemini-3.8-flash-lite-tts',
                    'cache_hits': 0,
                }
                os.makedirs(os.path.dirname(fake_podcast['audio_path']), exist_ok=True)
                with open(fake_podcast['audio_path'], 'wb') as f:
                    f.write(b'ID3fake-mp3')
                with patch('api.views.media.get_podcast_service') as mock_get:
                    mock_get.return_value.generate_podcast.return_value = fake_podcast
                    r = self.client.post('/api/podcast/generate/', {
                        'lesson_id': self.lesson.id,
                        'enrollment_id': self.enrollment.id,
                        'person1': 'Dr. Maya',
                        'person2': 'Alex',
                        'length_mode': 'concise',
                    }, format='json')
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.data['episode_title'], 'Bayes Deep Dive')
                self.assertEqual(len(r.data['chapters']), 1)
                self.assertEqual(len(r.data['transcript']), 1)
                self.assertEqual(r.data['tts_model'], 'gemini-3.8-flash-lite-tts')

    def test_video_renderer_finds_local_katex_and_embeds_it(self):
        from api.services.video_engine.renderer import _find_katex_dist, build_scene_html

        katex_dir = _find_katex_dist()
        self.assertIsNotNone(katex_dir)
        self.assertTrue((katex_dir / 'katex.min.js').is_file())
        self.assertTrue((katex_dir / 'katex.min.css').is_file())
        html_out = build_scene_html(
            {
                'scene_id': 's3',
                'scene_type': 'equation_derivation',
                'chapter_title': 'Derivation',
                'title': 'Bayes Rule',
                'steps': [{'label': 'Posterior', 'latex': r'P(A \mid B) = \frac{P(B \mid A)P(A)}{P(B)}', 'note': 'Formula'}],
            },
            theme='editorial_warm',
            scene_index=3,
            total_scenes=4,
            reveal_step=0,
            course_topic='Bayes Theorem',
        )
        self.assertIn('katex.min.js', html_out)
        self.assertIn('katex.render', html_out)

    def test_protected_media_authorizes_resource_sibling_vtt_only_for_enrolled_user(self):
        from api.models import Resource

        with tempfile.TemporaryDirectory() as media_tmp:
            with override_settings(MEDIA_ROOT=media_tmp):
                vid_dir = os.path.join(media_tmp, 'videos')
                os.makedirs(vid_dir, exist_ok=True)
                with open(os.path.join(vid_dir, 'clip.mp4'), 'wb') as f:
                    f.write(b'\x00\x00\x00\x18ftypmp42')
                with open(os.path.join(vid_dir, 'clip.vtt'), 'w', encoding='utf-8') as f:
                    f.write('WEBVTT\n\n1\n00:00:00.000 --> 00:00:02.000\nHello.\n')

                Resource.objects.create(
                    lesson=self.lesson,
                    resource_type=Resource.ResourceType.VIDEO,
                    title='Clip',
                    file='videos/clip.mp4',
                )
                r_ok = self.client.get('/api/media/videos/clip.vtt')
                self.assertEqual(r_ok.status_code, 200)
                self.assertIn('text/vtt', r_ok['Content-Type'])
                for closer in getattr(r_ok, '_resource_closers', []):
                    closer()
                sc_close = getattr(getattr(r_ok, 'streaming_content', None), 'close', None)
                if callable(sc_close):
                    sc_close()

                other_client = APIClient()
                other_client.force_authenticate(user=self.other)
                r_denied = other_client.get('/api/media/videos/clip.vtt')
                self.assertEqual(r_denied.status_code, 404)
