"""Phase E regression tests for IND-01..IND-11, SEC-08 quota reservations, SEC-15 refresh lock."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from api.models import (
    AIQuotaReservation,
    CodingProblem,
    Concept,
    Course,
    Enrollment,
    LearnerConceptMastery,
    LessonProgress,
    MasteryEvidence,
    Module,
    ModuleProgress,
    MultimediaJob,
    PersonalizedSyllabus,
    Question,
    QuizAttempt,
    QuizSession,
    RemediationRecord,
    Resource,
    TokenUsage,
    User,
)
from api.services.ai import set_test_embeddings
from api.services.ai.client import (
    AIQuotaExceededError,
    release_token_quota,
    reserve_daily_token_quota,
    settle_token_quota,
)
from api.services.ai.rag import _repair_json_latex_escapes, index_lesson_content, retrieve_relevant_chunks
from api.services.code_execution_service import CodeExecutionService
from api.services.coding_verification_service import (
    ORACLES,
    outputs_match,
    validate_python_ast_contract,
)
from api.services.mastery_service import recompute_mastery_from_evidence, record_mastery_evidence
from api.services.progression_service import recalculate_module_progress, record_study_heartbeat
from api.tests.fakes import FakeEmbeddings
from api.tests.utils import create_user
from api.views.helpers import get_or_create_lesson_for_enrollment, get_or_create_module_from_syllabus


class PhaseERemediationTests(TestCase):
    def setUp(self):
        self.alice = create_user('alice.e@example.com', 'StrongPass!111')
        self.bob = create_user('bob.e@example.com', 'StrongPass!222')
        self.eve = create_user('eve.e@example.com', 'StrongPass!333')
        self.staff = User.objects.create_superuser(
            email='staff.e@example.com', full_name='Staff E', password='StrongPass!444',
        )
        self.course = Course.objects.create(
            name='Linear Regression E',
            title='Linear Regression E',
            is_sub_topic=True,
            category='ai_ml',
        )
        self.enr_a = Enrollment.objects.create(
            user=self.alice, course=self.course, diagnosed_level='beginner', study_method_preference='real_world',
        )
        self.enr_b = Enrollment.objects.create(
            user=self.bob, course=self.course, diagnosed_level='advanced', study_method_preference='theory_depth',
        )
        PersonalizedSyllabus.objects.create(
            enrollment=self.enr_a,
            syllabus_data={
                'modules': [
                    {'order': 1, 'module_name': 'Alice Mod 1 (Beginner)', 'difficulty_level': 'beginner', 'topics': [{'topic_name': 'Intro Slope'}]},
                    {'order': 2, 'module_name': 'Alice Mod 2', 'difficulty_level': 'beginner', 'topics': [{'topic_name': 'Residuals'}]},
                ],
            },
        )
        PersonalizedSyllabus.objects.create(
            enrollment=self.enr_b,
            syllabus_data={
                'modules': [
                    {'order': 1, 'module_name': 'Bob Mod 1 (Advanced)', 'difficulty_level': 'advanced', 'topics': [{'topic_name': 'Intro Slope'}]},
                ],
            },
        )
        self.c_alice = APIClient()
        self.c_alice.force_authenticate(user=self.alice)
        self.c_bob = APIClient()
        self.c_bob.force_authenticate(user=self.bob)
        self.c_eve = APIClient()
        self.c_eve.force_authenticate(user=self.eve)
        self.c_staff = APIClient()
        self.c_staff.force_authenticate(user=self.staff)
        self.c_anon = APIClient()

    def tearDown(self):
        set_test_embeddings(None)

    def test_ind01_multi_user_isolation_across_all_layers(self):
        mod_a = get_or_create_module_from_syllabus(self.enr_a, 1)
        mod_b = get_or_create_module_from_syllabus(self.enr_b, 1)
        self.assertNotEqual(mod_a.pk, mod_b.pk)
        self.assertEqual(mod_a.title, 'Alice Mod 1 (Beginner)')
        self.assertEqual(mod_b.title, 'Bob Mod 1 (Advanced)')

        les_a, _ = get_or_create_lesson_for_enrollment(self.enr_a, mod_a, 'Intro Slope', content='ALICE_PRIVATE_SLOPE_NOTES')
        les_b, _ = get_or_create_lesson_for_enrollment(self.enr_b, mod_b, 'Intro Slope', content='BOB_ADVANCED_NORMAL_EQ')
        self.assertNotEqual(les_a.pk, les_b.pk)

        rem_a = Resource.objects.create(
            lesson=les_a, enrollment=self.enr_a, owner=self.alice,
            resource_type=Resource.ResourceType.REMEDIATION, title='Alice Rem',
            content_json={'remediation_notes': [{'sub_topic': 'Slope', 'content': 'SECRET_ALICE_WEAKNESS'}]},
            is_generated=True,
        )
        prob_a = CodingProblem.objects.create(
            course=self.course, enrollment=self.enr_a, module=mod_a, lesson=les_a,
            title='Alice Private Coding Problem', problem_statement='Solve', is_generated=True,
        )

        # Unenrolled Eve & peer Bob CANNOT list or fetch Alice's objects by direct ID
        for client in (self.c_eve, self.c_bob):
            self.assertNotIn('SECRET_ALICE_WEAKNESS', str(client.get('/api/resources/').data))
            self.assertNotIn('ALICE_PRIVATE_SLOPE_NOTES', str(client.get('/api/lessons/').data))
            self.assertNotIn('Alice Mod 1', str(client.get(f'/api/modules/?course={self.course.id}').data))
            self.assertEqual(client.get(f'/api/resources/{rem_a.id}/').status_code, 404)
            self.assertEqual(client.get(f'/api/lessons/{les_a.id}/').status_code, 404)
            self.assertEqual(client.get(f'/api/modules/{mod_a.id}/').status_code, 404)
            self.assertEqual(client.get(f'/api/coding/problems/{prob_a.id}/').status_code, 403)

        # Bob hydrating same topic name on same catalog course gets ZERO Alice remediation
        r_bob = self.c_bob.get(f'/api/assessment/topic/content/?enrollment_id={self.enr_b.id}&module_id=1&topic_name=Intro+Slope')
        self.assertEqual(r_bob.status_code, 200)
        self.assertNotIn('SECRET_ALICE_WEAKNESS', str(r_bob.data))
        self.assertNotIn('ALICE_PRIVATE_SLOPE_NOTES', str(r_bob.data))

        # Unauthenticated rejected
        self.assertEqual(self.c_anon.get('/api/resources/').status_code, 401)
        self.assertEqual(self.c_anon.get('/api/lessons/').status_code, 401)

        # Staff retains visibility
        self.assertIn('SECRET_ALICE_WEAKNESS', str(self.c_staff.get(f'/api/resources/{rem_a.id}/').data))

        # RAG isolation on the EXACT same catalog course!
        set_test_embeddings(FakeEmbeddings())
        index_lesson_content(les_a, user=self.alice)
        index_lesson_content(les_b, user=self.bob)
        bob_chunks = retrieve_relevant_chunks(query='slope notes', enrollment=self.enr_b, top_k=10, scope='course')
        self.assertTrue(all('ALICE_PRIVATE_SLOPE_NOTES' not in c.content for c in bob_chunks))
        self.assertTrue(any('BOB_ADVANCED_NORMAL_EQ' in c.content for c in bob_chunks))

        # enrollments_with_curricula requires explicit opt-in (default False!)
        r_cur = self.c_eve.get(f'/api/courses/{self.course.id}/enrollments_with_curricula/')
        self.assertEqual(r_cur.status_code, 200)
        self.assertEqual(r_cur.data['total_enrollments'], 0)
        self.enr_a.share_curriculum_anonymously = True
        self.enr_a.save(update_fields=['share_curriculum_anonymously'])
        r_cur2 = self.c_eve.get(f'/api/courses/{self.course.id}/enrollments_with_curricula/')
        self.assertEqual(r_cur2.data['total_enrollments'], 1)
        self.assertNotIn(str(self.enr_a.id), str(r_cur2.data))

    def test_ind02_quiz_session_blocks_cross_lesson_remediation_and_replay(self):
        m1 = get_or_create_module_from_syllabus(self.enr_a, 1)
        m2 = get_or_create_module_from_syllabus(self.enr_a, 2)
        l1, _ = get_or_create_lesson_for_enrollment(self.enr_a, m1, 'Intro Slope', content='Notes 1')
        l2, _ = get_or_create_lesson_for_enrollment(self.enr_a, m2, 'Residuals', content='Notes 2')

        q_l1 = Question.objects.create(
            course=self.course, enrollment=self.enr_a, module=m1, lesson=l1,
            question_type=Question.QuestionType.TOPIC_QUIZ, difficulty='easy',
            question_text='2+2?', options=['4', '1', '2', '3'], correct_answer_index=0,
        )
        q_rem = Question.objects.create(
            course=self.course, enrollment=self.enr_a, module=m2, lesson=l2,
            question_type=Question.QuestionType.REMEDIATION, difficulty='easy',
            question_text='Rem Q?', options=['Yes', 'No', 'Maybe', 'Skip'], correct_answer_index=0,
        )

        # Cross-lesson bypass blocked
        r_cross = self.c_alice.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enr_a.id, 'module_id': 2, 'lesson_id': l2.id,
            'question_ids': [q_l1.id], 'answers': ['4'],
        }, format='json')
        self.assertEqual(r_cross.status_code, 400)

        # Remediation question blocked from topic quiz gate
        r_rem_q = self.c_alice.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enr_a.id, 'module_id': 2, 'lesson_id': l2.id,
            'question_ids': [q_rem.id], 'answers': ['Yes'],
        }, format='json')
        self.assertEqual(r_rem_q.status_code, 400)

        # Valid QuizSession succeeds ONCE and rejects replay
        q_l2 = Question.objects.create(
            course=self.course, enrollment=self.enr_a, module=m2, lesson=l2,
            question_type=Question.QuestionType.TOPIC_QUIZ, difficulty='intermediate',
            question_text='Residual?', options=['y-yhat', 'x', '0', '1'], correct_answer_index=0,
        )
        qs = QuizSession.objects.create(
            user=self.alice, enrollment=self.enr_a, module=m2, lesson=l2,
            session_type=QuizSession.SessionType.TOPIC_QUIZ, question_ids=[q_l2.id],
            expires_at=timezone.now() + timedelta(hours=1),
        )
        ok = self.c_alice.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enr_a.id, 'module_id': 2, 'lesson_id': l2.id,
            'quiz_session_id': str(qs.id), 'question_ids': [q_l2.id], 'answers': ['y-yhat'],
        }, format='json')
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.data['evaluation']['passed'])

        replay = self.c_alice.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enr_a.id, 'module_id': 2, 'lesson_id': l2.id,
            'quiz_session_id': str(qs.id), 'question_ids': [q_l2.id], 'answers': ['y-yhat'],
        }, format='json')
        self.assertEqual(replay.status_code, 400)
        self.assertEqual(QuizAttempt.objects.filter(quiz_session=qs).count(), 1)

        # Bob cannot submit Alice's session
        bob_try = self.c_bob.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enr_b.id, 'module_id': 1, 'quiz_session_id': str(qs.id),
            'question_ids': [q_l2.id], 'answers': ['y-yhat'],
        }, format='json')
        self.assertIn(bob_try.status_code, (400, 404))

    def test_ind03_unlocking_locked_module_2_persists_updated_at(self):
        m1 = get_or_create_module_from_syllabus(self.enr_a, 1)
        m2 = get_or_create_module_from_syllabus(self.enr_a, 2)
        l1, _ = get_or_create_lesson_for_enrollment(self.enr_a, m1, 'Intro Slope', content='Notes')
        ModuleProgress.objects.create(enrollment=self.enr_a, module=m2, status=ModuleProgress.Status.LOCKED)
        LessonProgress.objects.create(
            enrollment=self.enr_a, lesson=l1, is_completed=True,
            status=LessonProgress.Status.COMPLETED, mastery_state=LessonProgress.MasteryState.MASTERED,
        )
        recalculate_module_progress(self.enr_a, m1, latest_score=100.0)
        mp2 = ModuleProgress.objects.get(enrollment=self.enr_a, module=m2)
        self.assertEqual(mp2.status, ModuleProgress.Status.IN_PROGRESS)
        self.assertIsNotNone(mp2.updated_at)

    def test_ind06_throttles_separated_and_course_plan_broker_guard(self):
        from api.views.media import MultimediaJobListCreateView
        from rest_framework.test import APIRequestFactory
        rf = APIRequestFactory()
        v_get = MultimediaJobListCreateView()
        v_get.request = rf.get('/api/media/jobs/')
        v_post = MultimediaJobListCreateView()
        v_post.request = rf.post('/api/media/jobs/')
        self.assertEqual([t.__class__.__name__ for t in v_get.get_throttles()], ['MediaPollingRateThrottle'])
        self.assertEqual([t.__class__.__name__ for t in v_post.get_throttles()], ['MediaGenerationRateThrottle'])

        with override_settings(CELERY_TASK_ALWAYS_EAGER=False, USE_CELERY=True):
            with patch('api.views.courses.is_redis_broker_reachable', return_value=False):
                r_plan = self.c_alice.post('/api/courses/plan/', {
                    'course_title': 'Quantum Error Correction Unique XYZ',
                    'course_description': 'Surface codes and stabilizers',
                    'category': 'physics',
                }, format='json')
                self.assertEqual(r_plan.status_code, 503)

    def test_ind07_heartbeat_wall_clock_cap_and_ind08_retry_and_400(self):
        m1 = get_or_create_module_from_syllabus(self.enr_a, 1)
        l1, _ = get_or_create_lesson_for_enrollment(self.enr_a, m1, 'Intro Slope', content='Notes')
        for _ in range(10):
            res = record_study_heartbeat(enrollment=self.enr_a, lesson=l1, seconds_delta=300)
        self.assertLessEqual(res['total_study_time_minutes'], 1)

        # Invalid module_id returns 400 (never 500)
        bad = self.c_alice.get(f'/api/assessment/topic/content/?enrollment_id={self.enr_a.id}&module_id=abc&topic_name=x')
        self.assertEqual(bad.status_code, 400)

        # Remediation retry wrong -> right increments evidence 1 -> 2 and updates score
        c = Concept.objects.create(slug='rem-retry-e', title='Rem Retry', domain='ai_ml')
        q = Question.objects.create(
            course=self.course, enrollment=self.enr_a, module=m1, lesson=l1, primary_concept=c,
            question_type=Question.QuestionType.REMEDIATION, difficulty='intermediate',
            question_text='Slope?', options=['3', '1', '0', '-3'], correct_answer_index=0,
        )
        rec = RemediationRecord.objects.create(
            user=self.alice, enrollment=self.enr_a, lesson=l1, concept=c,
            dedup_hash='rem-e-1', follow_up_question_ids=[q.id],
        )
        self.c_alice.post(f'/api/mastery/remediation/{rec.id}/practice/evaluate/', {'question_ids': [q.id], 'answers': ['1']}, format='json')
        self.assertEqual(MasteryEvidence.objects.filter(user=self.alice, concept=c).count(), 1)
        r2 = self.c_alice.post(f'/api/mastery/remediation/{rec.id}/practice/evaluate/', {'question_ids': [q.id], 'answers': ['3']}, format='json')
        self.assertEqual(r2.data['status'], 'resolved')
        self.assertEqual(MasteryEvidence.objects.filter(user=self.alice, concept=c).count(), 2)
        self.assertGreater(float(LearnerConceptMastery.objects.get(user=self.alice, concept=c).mastery_score), 0.0)

    def test_ind09_pure_mastery_recompute_and_safe_latex_repair(self):
        c = Concept.objects.create(slug='pure-e', title='Pure E', domain='ai_ml')
        for i in range(5):
            record_mastery_evidence(
                user=self.alice, concept=c, source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                outcome=MasteryEvidence.Outcome.CORRECT, difficulty='intermediate', idempotency_key=f'pe:{i}',
            )
        _, m1, _ = record_mastery_evidence(
            user=self.alice, concept=c, source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
            outcome=MasteryEvidence.Outcome.INCORRECT, difficulty='intermediate', idempotency_key='pe:miss',
        )
        m2 = recompute_mastery_from_evidence(self.alice, c)
        self.assertEqual(m1.state, m2.state)
        self.assertEqual(m1.mastery_score, m2.mastery_score)

        prose = 'First line\nnot a formula.\nmidway through the proof,\nequality holds.\nnatural log.'
        self.assertEqual(_repair_json_latex_escapes(prose), prose)
        math_str = 'Bayes: $P(A \\nmid B) = \x0crac{P(B \\thinspace|\\thinspace A)P(A)}{P(B)}$'
        fixed = _repair_json_latex_escapes(math_str)
        self.assertIn('\\frac{', fixed)
        self.assertIn('P(A \\mid B)', fixed)

    def test_ind10_ind11_oracles_ast_and_docker_cmd(self):
        self.assertTrue(outputs_match('yes', 'true'))
        self.assertTrue(outputs_match('true', 'yes'))
        self.assertFalse(outputs_match('no', 'true'))
        self.assertTrue(validate_python_ast_contract("import io\ndef solve(x):\n    return io.open('/etc/passwd').read()\n"))
        self.assertTrue(validate_python_ast_contract("import codecs\ndef solve(x):\n    return codecs.open('a').read()\n"))
        self.assertTrue(validate_python_ast_contract("import runpy\ndef solve(x):\n    return str(runpy.run_path('a'))\n"))
        with self.assertRaises(ValueError):
            ORACLES['matrix_trace']('1 2 3\n4 5 6')
        with self.assertRaises(ValueError):
            ORACLES['ols_slope']('5 5 5\n1 2 3')
        self.assertEqual(ORACLES['std_dev']('2 4 4 4 5 5 7 9'), '2')
        self.assertAlmostEqual(float(ORACLES['sample_std_dev']('2 4 4 4 5 5 7 9')), 2.13809, places=4)
        cmd = CodeExecutionService()._build_docker_cmd(container_name='lp_test', tmpdir='work_dir', entry='/work/batch_runner.py')
        self.assertIn('--network=none', cmd)
        self.assertIn('--user', cmd)
        self.assertIn('65534:65534', cmd)

    @override_settings(AI_DAILY_TOKEN_QUOTA_PER_USER=5000)
    def test_sec08_quota_reservation_settle_and_release(self):
        r1 = reserve_daily_token_quota(self.alice, estimated_tokens=3000)
        self.assertIsNotNone(r1)
        with self.assertRaises(AIQuotaExceededError):
            reserve_daily_token_quota(self.alice, estimated_tokens=3000)
        release_token_quota(r1)
        r2 = reserve_daily_token_quota(self.alice, estimated_tokens=3000)
        settle_token_quota(r2, 1200)
        TokenUsage.objects.create(
            user=self.alice, activity_type='chat', provider='google_gemini',
            model_name='gemini-3.5-flash-lite', input_tokens=800, output_tokens=400,
        )
        self.assertEqual(AIQuotaReservation.objects.get(pk=r2.pk).status, AIQuotaReservation.Status.SETTLED)
        r3 = reserve_daily_token_quota(self.alice, estimated_tokens=3000)
        self.assertIsNotNone(r3)
        release_token_quota(r3)

    def test_sec15_refresh_fail_closed_on_blacklist_error(self):
        ref = RefreshToken.for_user(self.alice)
        self.c_anon.cookies['refresh_token'] = str(ref)
        with patch.object(RefreshToken, 'blacklist', side_effect=RuntimeError('db down')):
            resp = self.c_anon.post('/api/auth/token/refresh/', {}, format='json')
        self.assertEqual(resp.status_code, 503)
        self.assertNotIn('access', resp.data)

    def test_quarantine_report_command_read_only(self):
        qm = Module.objects.create(
            course=self.course, title='Legacy Orphan', order=99, is_generated=True, is_quarantined=True,
        )
        out = StringIO()
        call_command('report_quarantined_content', '--json', stdout=out)
        self.assertIn('Legacy Orphan', out.getvalue())
        self.assertTrue(Module.objects.filter(pk=qm.pk, is_quarantined=True).exists())

    def test_podcast_cancel_stops_before_completion(self):
        from api.tasks import execute_multimedia_podcast_job
        job = MultimediaJob.objects.create(
            job_type=MultimediaJob.JobType.PODCAST, owner=self.alice,
            topic='Cancelled Podcast', cancel_requested=True,
            request_params={'format_mode': 'misconception_focus'},
        )
        execute_multimedia_podcast_job(str(job.id))
        job.refresh_from_db()
        self.assertEqual(job.status, MultimediaJob.Status.CANCELLED)

    def test_signed_media_stream_token_supports_range_and_blocks_tampering(self):
        import os
        import tempfile
        from django.conf import settings
        media_dir = os.path.join(settings.MEDIA_ROOT, 'test_stream')
        os.makedirs(media_dir, exist_ok=True)
        fp = os.path.join(media_dir, 'clip.mp4')
        try:
            with open(fp, 'wb') as fh:
                fh.write(b'0123456789ABCDEF' * 16)
            rel = 'test_stream/clip.mp4'
            job = MultimediaJob.objects.create(
                job_type=MultimediaJob.JobType.VIDEO, owner=self.alice,
                topic='Stream Test', status=MultimediaJob.Status.COMPLETED, artifact_file=rel,
            )
            # Bob cannot mint a stream token for Alice's artifact
            deny = self.c_bob.post('/api/media/stream-token/', {'rel_path': rel}, format='json')
            self.assertEqual(deny.status_code, 404)
            # Alice gets a short-lived signed URL (zero JWT in URL!)
            tok = self.c_alice.post('/api/media/stream-token/', {'rel_path': rel}, format='json')
            self.assertEqual(tok.status_code, 200)
            stream_url = tok.data['stream_url']
            self.assertIn('sig=', stream_url)
            self.assertNotIn('Bearer', stream_url)
            # Native unauthenticated Range request succeeds with HTTP 206!
            r206 = self.c_anon.get(stream_url, HTTP_RANGE='bytes=0-15')
            self.assertEqual(r206.status_code, 206)
            self.assertEqual(b''.join(r206.streaming_content), b'0123456789ABCDEF')
            # Tampered signature fails closed with 403
            r_bad = self.c_anon.get(stream_url[:-4] + 'dead', HTTP_RANGE='bytes=0-15')
            self.assertEqual(r_bad.status_code, 403)
            job.delete()
        finally:
            if os.path.exists(fp):
                os.remove(fp)
            if os.path.isdir(media_dir) and not os.listdir(media_dir):
                os.rmdir(media_dir)
        _ = tempfile.gettempdir()

    def test_video_semantic_consistency_validator(self):
        from api.services.video_engine.validator import validate_storyboard_semantics

        bad_sb = {
            'scenes': [
                {
                    'scene_id': 's1',
                    'scene_type': 'concept_definition',
                    'visual_analogy': 'A ball rolling down a valley toward the lowest bowl.',
                    'narration_beats': [{'text': 'Think of this like driving on a highway with heavy traffic.'}],
                },
                {
                    'scene_id': 's2',
                    'scene_type': 'equation_derivation',
                    'steps': [{'label': 'Loss', 'latex': 'J(w) = w^2', 'note': ''}],
                    'narration_beats': [{'text': 'We minimize the loss.'}],
                },
                {
                    'scene_id': 's3',
                    'scene_type': 'math_plot',
                    'series': [{'label': 'f(x) = x^2', 'expr': 'x**2'}],
                    'x_label': 'x',
                    'y_label': 'y',
                    'narration_beats': [{'text': 'Notice the parabola.'}],
                },
                {
                    'scene_id': 's4',
                    'scene_type': 'process_flow',
                    'formal_statement': 'CRISPR deletes bad DNA directly.',
                    'narration_beats': [{'text': 'CRISPR deletes bad DNA easily.'}],
                },
                {
                    'scene_id': 's5',
                    'scene_type': 'knowledge_check',
                    'narration_beats': [{'text': 'Check your understanding.'}],
                },
            ]
        }
        rep = validate_storyboard_semantics(bad_sb)
        self.assertFalse(rep['passed'])
        self.assertTrue(any('Analogy mismatch' in i for i in rep['issues']))
        self.assertTrue(any('CRISPR' in i for i in rep['issues']))
        self.assertTrue(any('notation' in w.lower() for w in rep['warnings']))
        self.assertTrue(any('summary_takeaways' in w for w in rep['warnings']))

        good_sb = {
            'scenes': [
                {
                    'scene_id': 's1',
                    'scene_type': 'concept_definition',
                    'visual_analogy': 'A ball rolling down a valley.',
                    'narration_beats': [{'text': 'Imagine a ball rolling downhill into a valley.'}],
                },
                {
                    'scene_id': 's2',
                    'scene_type': 'equation_derivation',
                    'steps': [{'label': 'Loss', 'latex': 'J(w) = w^2', 'note': ''}],
                    'narration_beats': [{'text': 'Loss J of w equals w squared.'}],
                },
                {
                    'scene_id': 's3',
                    'scene_type': 'math_plot',
                    'series': [{'label': 'J(w) = w^2', 'expr': 'x**2'}],
                    'x_label': 'w',
                    'y_label': 'J(w)',
                    'narration_beats': [{'text': 'Plotting J of w against parameter w shows the valley minimum.'}],
                },
                {
                    'scene_id': 's4',
                    'scene_type': 'worked_example',
                    'worked_steps': [{'heading': 'Plug in w=2', 'detail': 'J(w) = 4'}],
                    'narration_beats': [{'text': 'At w equals 2, the loss is 4.'}],
                },
                {
                    'scene_id': 's5',
                    'scene_type': 'summary_takeaways',
                    'narration_beats': [{'text': 'To recap, gradient descent follows the slope downhill.'}],
                },
            ]
        }
        good_rep = validate_storyboard_semantics(good_sb)
        self.assertTrue(good_rep['passed'])
        self.assertEqual(good_rep['issues'], [])
        self.assertEqual(good_rep['warnings'], [])



class PhaseEConcurrencyMySQLTests(TransactionTestCase):
    """Real multi-thread MySQL tests for concurrent enrollments & quota reservations."""

    def test_concurrent_module_creation_isolated_and_refresh_single_use(self):
        alice = create_user('conc.a@example.com', 'StrongPass!111')
        course = Course.objects.create(name='Conc Course', title='Conc Course', is_sub_topic=True)
        enr = Enrollment.objects.create(user=alice, course=course)
        PersonalizedSyllabus.objects.create(
            enrollment=enr,
            syllabus_data={'modules': [{'order': 1, 'module_name': 'Mod 1', 'topics': []}]},
        )

        def _create_mod(_):
            close_old_connections()
            m = get_or_create_module_from_syllabus(enr, 1)
            return m.pk if m else None

        with ThreadPoolExecutor(max_workers=4) as ex:
            pks = list(ex.map(_create_mod, range(4)))
        self.assertEqual(len(set(pks)), 1)
        self.assertIsNotNone(pks[0])

        # Concurrent refresh replay: exactly ONE 200 and rest 401!
        ref_str = str(RefreshToken.for_user(alice))

        def _refresh(_):
            close_old_connections()
            c = APIClient()
            c.cookies['refresh_token'] = ref_str
            return c.post('/api/auth/token/refresh/', {}, format='json').status_code

        with ThreadPoolExecutor(max_workers=3) as ex:
            statuses = list(ex.map(_refresh, range(3)))
        self.assertEqual(statuses.count(200), 1)
        self.assertTrue(all(s == 401 for s in statuses if s != 200))
