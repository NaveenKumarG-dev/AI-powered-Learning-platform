"""Phase A regression tests: educational integrity, mastery gating, diagnostics, RAG, persistence."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    ActivityLog,
    CodingProblem,
    CodingTestCase,
    Enrollment,
    Lesson,
    LessonProgress,
    Module,
    ModuleProgress,
    PersonalizedSyllabus,
    Question,
    QuizAttempt,
    Resource,
    UserAchievement,
)
from api.services.ai import set_test_embeddings, set_test_llm
from api.services.ai.rag import index_lesson_content, retrieve_relevant_chunks
from api.services.ai.schemas import CodingTestCaseOutput
from api.services.ai.workflows import _split_for_review, review_candidate
from api.services.pre_assessment_service import PreKnowledgeAssessment
from api.services.progression_service import (
    compute_user_streak_days,
    reconcile_legacy_completion_report,
    record_topic_quiz_result,
)
from api.services.syllabus_service import SyllabusGenerator
from api.tests.fakes import FakeEmbeddings, FakeGeminiChatModel
from api.tests.utils import create_course_tree, create_user


class PhaseAIntegrityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user('phasea@example.com', 'StrongPass!123')
        self.other = create_user('othera@example.com', 'StrongPass!456')
        self.course, self.mod1, self.lesson1 = create_course_tree(
            'Linear Algebra',
            content='## Vectors\n\nA vector has magnitude and direction in $\\mathbb{R}^n$.',
        )
        self.lesson1b = Lesson.objects.create(
            module=self.mod1,
            title='Matrix Multiplication',
            order=2,
            content='## Matrices\n\nDot product and linear regression weights use matrix multiplication.',
        )
        self.mod2 = Module.objects.create(course=self.course, title='Eigenvalues', order=2)
        self.lesson2 = Lesson.objects.create(
            module=self.mod2,
            title='Eigen Decomposition',
            order=1,
            content='## Eigenvalues\n\n$A v = \\lambda v$.',
        )
        self.other_course, self.other_mod, self.other_lesson = create_course_tree(
            'Secret Vault',
            content='## Secret\n\nThis secret vault lesson is strictly private to another course.',
        )
        self.enrollment = Enrollment.objects.create(
            user=self.user,
            course=self.course,
            diagnosed_level='beginner',
            study_method_preference='project_based',
            learning_style_override='videos',
        )
        # Attach enrollment ownership to personalized modules/lessons (Phase E: IND-01)
        self.mod1.enrollment = self.enrollment
        self.mod1.save(update_fields=['enrollment'])
        self.mod2.enrollment = self.enrollment
        self.mod2.save(update_fields=['enrollment'])
        for _les in (self.lesson1, self.lesson1b, self.lesson2):
            _les.enrollment = self.enrollment
            _les.save(update_fields=['enrollment'])
        PersonalizedSyllabus.objects.create(
            enrollment=self.enrollment,
            syllabus_data={
                'course_name': 'Linear Algebra',
                'difficulty_level': 'beginner',
                'total_modules': 2,
                'modules': [
                    {
                        'module_name': self.mod1.title,
                        'order': 1,
                        'difficulty_level': 'beginner',
                        'topics': [
                            {'topic_name': self.lesson1.title, 'short_description': 'Vectors intro', 'estimated_duration_minutes': 20},
                            {'topic_name': self.lesson1b.title, 'short_description': 'Matrices', 'estimated_duration_minutes': 25},
                        ],
                    },
                    {
                        'module_name': self.mod2.title,
                        'order': 2,
                        'difficulty_level': 'intermediate',
                        'topics': [
                            {'topic_name': self.lesson2.title, 'short_description': 'Eigen', 'estimated_duration_minutes': 30},
                        ],
                    },
                ],
            },
            generated_by_model='gemini-test',
        )
        self.client.force_authenticate(user=self.user)
        set_test_embeddings(FakeEmbeddings())

    def tearDown(self):
        set_test_llm(None)
        set_test_embeddings(None)

    # ── PQA-01: Mastery Gating & Progression Model ──────────────────────────

    @override_settings(MASTERY_PASS_THRESHOLD=80)
    def test_mastery_gating_scores_0_20_79_80_100(self):
        # 0%: needs_review, not completed, next module locked
        r0 = record_topic_quiz_result(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
            score_percent=0, total_questions=5, correct_count=0, weak_areas=['Q1'], threshold=80,
        )
        self.assertFalse(r0['passed'])
        self.assertEqual(r0['lesson_status'], LessonProgress.Status.NEEDS_REVIEW)
        self.assertEqual(r0['mastery_state'], LessonProgress.MasteryState.ATTEMPTED)
        self.assertFalse(r0['next_module_unlocked'])

        # 20%: still needs_review, module 2 locked
        r20 = record_topic_quiz_result(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
            score_percent=20, total_questions=5, correct_count=1, weak_areas=['Q2'], threshold=80,
        )
        self.assertFalse(r20['passed'])
        self.assertEqual(r20['best_quiz_score'], 20.0)
        self.assertEqual(r20['attempts_count'], 2)
        self.assertEqual(r20['overall_progress'], 0.0)

        # 79%: just below 80% threshold — STILL NOT mastered!
        r79 = record_topic_quiz_result(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
            score_percent=79, total_questions=100, correct_count=79, weak_areas=['Q3'], threshold=80,
        )
        self.assertFalse(r79['passed'])
        self.assertEqual(r79['lesson_status'], LessonProgress.Status.NEEDS_REVIEW)
        self.assertEqual(r79['mastery_state'], LessonProgress.MasteryState.FAMILIAR)
        self.assertEqual(r79['best_quiz_score'], 79.0)
        self.assertFalse(r79['module_completed'])
        self.assertFalse(r79['next_module_unlocked'])

        # 80%: exact threshold — mastered! Lesson 1B still unmastered so Module 1 incomplete
        r80 = record_topic_quiz_result(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
            score_percent=80, total_questions=5, correct_count=4, weak_areas=[], threshold=80,
        )
        self.assertTrue(r80['passed'])
        self.assertEqual(r80['lesson_status'], LessonProgress.Status.COMPLETED)
        self.assertEqual(r80['mastery_state'], LessonProgress.MasteryState.MASTERED)
        self.assertFalse(r80['module_completed'])
        self.assertFalse(r80['next_module_unlocked'])

        # 100% on Lesson 1B completes Module 1 and unlocks Module 2
        r100 = record_topic_quiz_result(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1b,
            score_percent=100, total_questions=5, correct_count=5, weak_areas=[], threshold=80,
        )
        self.assertTrue(r100['passed'])
        self.assertTrue(r100['module_completed'])
        self.assertTrue(r100['next_module_unlocked'])
        mp2 = ModuleProgress.objects.get(enrollment=self.enrollment, module=self.mod2)
        self.assertEqual(mp2.status, ModuleProgress.Status.IN_PROGRESS)
        self.assertTrue(UserAchievement.objects.filter(user=self.user, achievement__name='Module Mastered').exists())

    def test_quiz_api_retries_preserve_attempts_and_block_mark_complete_bypass(self):
        questions = [
            Question.objects.create(
                course=self.course, module=self.mod1, lesson=self.lesson1,
                question_type='topic_quiz', difficulty='intermediate',
                question_text=f'Vector Q{i}?', options=['A', 'B', 'C', 'D'], correct_answer_index=1,
            )
            for i in range(5)
        ]
        # Client cannot mark unpassed lesson complete directly
        bypass = self.client.post('/api/lesson-progress/mark_complete/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson1.id,
            'is_completed': True,
        }, format='json')
        self.assertEqual(bypass.status_code, 400)

        # Attempt 1: 1/5 (20%) fails mastery gate
        qids = [q.id for q in questions]
        res1 = self.client.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enrollment.id, 'module_id': 1, 'lesson_id': self.lesson1.id,
            'question_ids': qids, 'answers': ['B', 'A', 'A', 'A', 'A'],
        }, format='json')
        self.assertEqual(res1.status_code, 200)
        self.assertFalse(res1.data['evaluation']['passed'])
        self.assertEqual(res1.data['evaluation']['score_percent'], 20)

        # Skip-ahead marks skipped WITHOUT mastery or completion
        skip_res = self.client.post('/api/assessment/topic/skip/', {
            'enrollment_id': self.enrollment.id, 'lesson_id': self.lesson1.id,
        }, format='json')
        self.assertEqual(skip_res.status_code, 200)
        self.assertEqual(skip_res.data['status'], 'skipped')
        self.assertFalse(skip_res.data['is_completed'])
        self.assertTrue(skip_res.data['skip_acknowledged'])

        # Attempt 2: legitimate retry uses a fresh question set (IND-02 blocks replaying old questions!)
        questions_retry = [
            Question.objects.create(
                course=self.course, enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
                question_type='topic_quiz', difficulty='intermediate',
                question_text=f'Vector Retry Q{i}?', options=['A', 'B', 'C', 'D'], correct_answer_index=1,
            )
            for i in range(5)
        ]
        replay = self.client.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enrollment.id, 'module_id': 1, 'lesson_id': self.lesson1.id,
            'question_ids': qids, 'answers': ['B', 'B', 'B', 'B', 'A'],
        }, format='json')
        self.assertEqual(replay.status_code, 400)

        res2 = self.client.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enrollment.id, 'module_id': 1, 'lesson_id': self.lesson1.id,
            'question_ids': [q.id for q in questions_retry], 'answers': ['B', 'B', 'B', 'B', 'A'],
        }, format='json')
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(res2.data['evaluation']['passed'])
        self.assertEqual(res2.data['evaluation']['attempts_count'], 2)
        self.assertEqual(
            QuizAttempt.objects.filter(enrollment=self.enrollment, lesson=self.lesson1).count(),
            2,
        )

    def test_legacy_reconciliation_report_is_non_destructive(self):
        lp = LessonProgress.objects.create(
            enrollment=self.enrollment, lesson=self.lesson1,
            is_completed=True, status=LessonProgress.Status.COMPLETED,
            mastery_state=LessonProgress.MasteryState.MASTERED,
        )
        QuizAttempt.objects.create(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
            attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
            score_percent=Decimal('20.00'), passed=False, pass_threshold=80,
            correct_answers=1, total_questions=5,
        )
        report = reconcile_legacy_completion_report(enrollment=self.enrollment)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]['lesson_id'], self.lesson1.id)
        self.assertEqual(report[0]['best_score_percent'], 20.0)
        # Verify non-destructive!
        lp.refresh_from_db()
        self.assertTrue(lp.is_completed)

    # ── PQA-03: Unverified Coding Problem Containment ───────────────────────

    def test_coding_problem_containment_and_explanation_clamp(self):
        problem = CodingProblem.objects.create(
            course=self.course, module=self.mod1, lesson=self.lesson1,
            title='Dot Product', problem_statement='Compute dot product.',
            starter_code='def solve(s): return s', reference_solution='SECRET_REF_SOL',
            verification_status=CodingProblem.VerificationStatus.UNVERIFIED,
            is_verified=False,
        )
        CodingTestCase.objects.create(
            problem=problem, input_data='1 2', expected_output='3', is_hidden=False, order=1,
        )
        CodingTestCase.objects.create(
            problem=problem, input_data='9 9', expected_output='18', is_hidden=True, order=2,
        )

        # GET problem exposes verification_status, NEVER reference_solution or hidden test cases
        detail = self.client.get(f'/api/coding/problems/{problem.id}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['verification_status'], 'unverified')
        self.assertFalse(detail.data['is_verified'])
        self.assertNotIn('reference_solution', detail.data)
        self.assertEqual(len(detail.data['test_cases']), 1)

        # Disabled sandbox returns 503
        sub_disabled = self.client.post('/api/coding/submissions/', {
            'enrollment_id': self.enrollment.id, 'problem_id': problem.id, 'source_code': 'print(3)',
        }, format='json')
        self.assertEqual(sub_disabled.status_code, 503)

        # Even if sandbox were enabled & available, unverified problem blocks authoritative grading with 409!
        with patch('api.views.coding.get_code_execution_service') as mock_exec:
            mock_exec.return_value.is_available.return_value = True
            sub_unverified = self.client.post('/api/coding/submissions/', {
                'enrollment_id': self.enrollment.id, 'problem_id': problem.id, 'source_code': 'print(3)',
            }, format='json')
            self.assertEqual(sub_unverified.status_code, 409)

        # Oversized explanation clamped post-decode instead of raising ValidationError
        tc = CodingTestCaseOutput(
            input_data='1', expected_output='1', explanation='x' * 1200, is_hidden=False,
        )
        self.assertEqual(len(tc.explanation), 600)

    # ── PQA-09: Difficulty-Weighted Diagnostic & Confidence ─────────────────

    def test_diagnostic_deterministic_count_and_scoring_profiles(self):
        svc = PreKnowledgeAssessment()
        # No LLM configured at all -> proves 0 LLM calls!
        set_test_llm(None)
        cnt_beg = svc.determine_question_count('Python', 'Intro', 'beginner')
        cnt_adv = svc.determine_question_count('Distributed Systems', 'a, b, c, d, e', 'advanced')
        self.assertEqual(cnt_beg['question_count'], 6)
        self.assertEqual(cnt_adv['question_count'], 12)

        def make_qs(diffs):
            return [
                {'topic': f'T{i}', 'difficulty_hint': d, 'correct_answer_index': 1}
                for i, d in enumerate(diffs)
            ]

        qs = make_qs(['Beginner', 'Beginner', 'Intermediate', 'Intermediate', 'Advanced', 'Advanced'])

        # Beginner (0 right)
        beg = svc.evaluate_assessment(qs, [0, 0, 0, 0, 0, 0])
        self.assertEqual(beg.knowledge_level, 'None')
        self.assertEqual(beg.weighted_score_percentage, 0.0)

        # Intermediate (Beginner + Intermediate right = 6/12 = 50.0%, Advanced IDK)
        inter = svc.evaluate_assessment(qs, [1, 1, 1, 1, 3, 3])
        self.assertEqual(inter.weighted_score_percentage, 50.0)
        self.assertEqual(inter.knowledge_level, 'Intermediate')

        # Basic (Beginner right + 1 Intermediate = 4/12 = 33.3%)
        basic = svc.evaluate_assessment(qs, [1, 1, 1, 0, 3, 3])
        self.assertEqual(basic.knowledge_level, 'Basic')

        # Advanced (all right)
        adv = svc.evaluate_assessment(qs, [1, 1, 1, 1, 1, 1])
        self.assertEqual(adv.knowledge_level, 'Advanced')
        self.assertEqual(adv.weighted_score_percentage, 100.0)

        # 50% IDK + 2 lucky Beginner guesses MUST NOT inflate to Intermediate/Advanced!
        idk = svc.evaluate_assessment(qs, [1, 1, 0, 3, 3, 3])
        self.assertEqual(idk.raw_answered_percentage, 66.67)
        self.assertLess(idk.weighted_score_percentage, 25.0)
        self.assertEqual(idk.diagnosis_confidence, 'low')
        self.assertEqual(idk.knowledge_level, 'None')

        # Contradiction: misses ALL Beginner fundamentals, hits Advanced -> low confidence & capped to Basic (Phase E: PQA-09)!
        contra = svc.evaluate_assessment(qs, [0, 0, 1, 1, 1, 1])
        self.assertTrue(contra.contradiction_detected)
        self.assertEqual(contra.diagnosis_confidence, 'low')
        self.assertEqual(contra.knowledge_level, 'Basic')

    # ── PQA-07 & PQA-13: Chunked Full-Text Review & Study Method Fix ────────

    @override_settings(AI_REVIEW_CHUNK_CHARS=4500)
    def test_chunked_reviewer_catches_error_past_char_7000(self):
        long_text = ('Valid explanation paragraph. ' * 260) + ' ERROR_MARKER_FACT: 2+2=5.'
        self.assertGreater(len(long_text), 7500)
        chunks = _split_for_review(long_text, 4500)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertIn('ERROR_MARKER_FACT', chunks[-1])

        calls = []

        class ChunkAwareFake(FakeGeminiChatModel):
            def with_structured_output(self, schema, **kwargs):
                from langchain_core.runnables import RunnableLambda
                def _run(prompt_val, config=None):
                    text = str(prompt_val)
                    calls.append(text)
                    if 'ERROR_MARKER_FACT' in text:
                        return schema.model_validate({
                            'approved': False,
                            'feedback': 'Arithmetic error 2+2=5 found.',
                            'issues': ['factual_error'],
                        })
                    return schema.model_validate({'approved': True, 'feedback': 'OK', 'issues': []})
                return RunnableLambda(_run)

        set_test_llm(ChunkAwareFake())
        verdict = review_candidate(candidate_text=long_text, topic='Math', content_type='notes', user=self.user)
        self.assertFalse(verdict.approved)
        self.assertTrue(any('factual_error' in issue for issue in verdict.issues))
        self.assertEqual(len(calls), len(chunks))

    def test_syllabus_preserves_catalog_vs_diagnosed_difficulty_and_study_method(self):
        syllabus_payload = {
            'SyllabusSchema': {
                'course_name': 'Linear Algebra',
                'course_objective': 'Learn vectors.',
                'study_method': 'project_based',
                'difficulty_level': 'beginner',
                'catalog_difficulty': 'advanced',
                'diagnosed_level': 'beginner',
                'total_modules': 1,
                'total_estimated_hours': 1.0,
                'modules': [{
                    'module_name': 'Mod 1',
                    'module_description': 'Basics',
                    'difficulty_level': 'beginner',
                    'topics': [{
                        'topic_name': 'Vectors',
                        'short_description': 'Short',
                        'detailed_description': 'Detail',
                        'estimated_duration_minutes': 25,
                    }],
                }],
            },
            'ValidationReview': {'approved': True, 'feedback': 'Good.', 'issues': []},
        }
        set_test_llm(FakeGeminiChatModel(structured_payloads=syllabus_payload))
        wf = SyllabusGenerator().generate_syllabus(
            course_name='Linear Algebra',
            course_description='Matrices, vectors, and eigenvalues.',
            difficulty='advanced',
            study_method='project_based',
            assessment_result=PreKnowledgeAssessment().evaluate_assessment(
                [{'topic': 'Vectors', 'difficulty_hint': 'Beginner', 'correct_answer_index': 1}],
                [0],
            ).model_dump(),
            user=self.user,
        )
        self.assertEqual(wf.value.catalog_difficulty, 'advanced')
        self.assertEqual(wf.value.diagnosed_level, 'beginner')
        self.assertEqual(wf.value.difficulty_level, 'beginner')

        # PQA-13: GenerateTopicContentView passes study_method_preference, NOT learning_style_override
        with patch('api.views.assessments.get_assessment_service') as mock_svc:
            from api.services.ai.workflows import ValidatedWorkflowResult
            mock_svc.return_value.generate_topic_content.return_value = ValidatedWorkflowResult(
                value='Generated notes', review_status='approved', feedback='OK', attempts=1,
            )
            res = self.client.post('/api/assessment/topic/content/', {
                'enrollment_id': self.enrollment.id, 'module_id': 1,
                'topic_name': self.lesson1.title, 'regenerate': True,
            }, format='json')
            self.assertEqual(res.status_code, 200)
            call_args = mock_svc.return_value.generate_topic_content.call_args.args
            self.assertEqual(call_args[2], 'project_based')
            self.assertNotEqual(call_args[2], 'videos')

    # ── PQA-08: Course-Wide RAG With Current-Lesson Boost ───────────────────

    def test_course_wide_rag_retrieves_sibling_and_boosts_current_lesson(self):
        index_lesson_content(self.lesson1, user=self.user)
        index_lesson_content(self.lesson1b, user=self.user)
        index_lesson_content(self.other_lesson, user=self.other)

        hits = retrieve_relevant_chunks(
            query='linear regression matrix secret vault',
            enrollment=self.enrollment,
            lesson=self.lesson1,
            scope='course',
            top_k=5,
        )
        hit_lesson_ids = {h.lesson_id for h in hits}
        self.assertIn(self.lesson1.id, hit_lesson_ids)
        self.assertIn(self.lesson1b.id, hit_lesson_ids)
        self.assertNotIn(self.other_lesson.id, hit_lesson_ids)

    # ── PQA-10: Study Heartbeat, Streak Days & Achievements ─────────────────

    def test_study_heartbeat_caps_delta_computes_streak_and_awards_achievements(self):
        # Phase E (IND-07): First ping capped at 60s; rapid burst cannot inflate study time!
        hb = self.client.post('/api/progress/study-heartbeat/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson1.id,
            'seconds_delta': 9999,
        }, format='json')
        self.assertEqual(hb.status_code, 200)
        self.assertEqual(hb.data['duration_seconds'], 60)
        self.assertEqual(hb.data['total_study_time_minutes'], 1)
        self.assertGreaterEqual(hb.data['streak_days'], 1)

        hb_spam = self.client.post('/api/progress/study-heartbeat/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson1.id,
            'seconds_delta': 300,
        }, format='json')
        self.assertEqual(hb_spam.status_code, 200)
        self.assertEqual(hb_spam.data['duration_seconds'], 60)
        self.assertEqual(hb_spam.data['total_study_time_minutes'], 1)

        # Backdate two consecutive prior UTC days to verify streak == 3
        now = timezone.now()
        ActivityLog.objects.create(user=self.user, activity_type='study_session', title='Yesterday')
        ActivityLog.objects.filter(title='Yesterday').update(created_at=now - timedelta(days=1))
        ActivityLog.objects.create(user=self.user, activity_type='study_session', title='Day before')
        ActivityLog.objects.filter(title='Day before').update(created_at=now - timedelta(days=2))
        self.assertEqual(compute_user_streak_days(self.user), 3)

        dash = self.client.get('/api/dashboard/')
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.data['stats']['streak_days'], 3)
        self.assertTrue(UserAchievement.objects.filter(user=self.user, achievement__name='3-Day Learning Streak').exists())

    # ── PQA-15: Persistent Remediation & Zero-LLM Cache Hydration ───────────

    def test_remediation_persists_and_cached_get_uses_zero_llm_calls(self):
        set_test_llm(FakeGeminiChatModel(structured_payloads={
            'RemediationOutput': {
                'remediation_notes': [
                    {'sub_topic': 'Vector Norms', 'content': 'The L2 norm is $\\|v\\|_2 = \\sqrt{\\sum v_i^2}$.'},
                ],
            },
            'ValidationReview': {'approved': True, 'feedback': 'Clear.', 'issues': []},
        }))
        rem = self.client.post('/api/assessment/topic/remediation/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson1.id,
            'topic_name': self.lesson1.title,
            'weak_areas': ['Vector Norms'],
        }, format='json')
        self.assertEqual(rem.status_code, 200)
        self.assertEqual(rem.data['version'], 1)
        self.assertTrue(
            Resource.objects.filter(
                lesson=self.lesson1, resource_type=Resource.ResourceType.REMEDIATION,
            ).exists()
        )

        # Now clear test LLM -> GET hydration MUST succeed with 0 LLM calls!
        set_test_llm(None)
        cached = self.client.get('/api/assessment/topic/content/', {
            'enrollment_id': self.enrollment.id,
            'module_id': 1,
            'topic_name': self.lesson1.title,
        })
        self.assertEqual(cached.status_code, 200)
        self.assertTrue(cached.data['exists'])
        self.assertTrue(cached.data['cached'])
        self.assertEqual(len(cached.data['remediation_notes']), 1)
        self.assertEqual(cached.data['remediation_notes'][0]['sub_topic'], 'Vector Norms')
        self.assertEqual(cached.data['lesson_progress']['status'], LessonProgress.Status.VIEWED)
        self.assertFalse(cached.data['lesson_progress']['is_completed'])
