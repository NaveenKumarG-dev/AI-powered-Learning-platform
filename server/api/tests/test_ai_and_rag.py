"""Tests for LangChain + Gemini orchestration, server-authoritative grading, RAG, and AI safety."""

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import (
    Enrollment,
    Question,
    TokenUsage,
)
from api.services.ai import set_test_embeddings, set_test_llm
from api.services.ai.eval import run_builtin_offline_eval
from api.services.ai.rag import index_lesson_content, retrieve_relevant_chunks
from api.services.ai.schemas import PreAssessmentQuestion
from api.services.ai.workflows import review_candidate, run_validated_workflow
from api.services.video_engine.renderer import build_scene_html
from api.tests.fakes import FakeEmbeddings, FakeGeminiChatModel
from api.tests.utils import create_course_tree, create_user


class LangChainGeminiAndRAGTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user('student@example.com', 'StrongPass!123')
        self.other_user = create_user('other@example.com', 'StrongPass!456')
        self.course, self.mod, self.lesson = create_course_tree(
            'Linear Regression',
            content=(
                '## Linear Regression\n\nLinear regression fits a line minimizing mean squared error (MSE).\n\n'
                '## Logistic Regression\n\nLogistic regression uses the sigmoid function for binary classification.'
            ),
        )
        self.other_course, self.other_mod, self.other_lesson = create_course_tree(
            'Secret Vault',
            content='## Secret\n\nThis secret vault lesson belongs only to another course.',
        )
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.client.force_authenticate(user=self.user)
        set_test_embeddings(FakeEmbeddings())

    def tearDown(self):
        set_test_llm(None)
        set_test_embeddings(None)

    def test_pre_assessment_option_normalization_preserves_answer_index(self):
        # Even when "I don't know" arrives at index 0, answer index updates cleanly!
        q = PreAssessmentQuestion(
            question_text='What minimizes residuals?',
            topic='Linear Regression',
            options=["I don't know about this course", 'KNN', 'OLS', 'PCA'],
            correct_answer_index=2,
            difficulty_hint='Beginner',
        )
        self.assertEqual(q.options[3], "I'm not sure")
        self.assertEqual(q.options[q.correct_answer_index], 'OLS')

    def test_fail_closed_review_on_error(self):
        set_test_llm(FakeGeminiChatModel(should_raise=RuntimeError('boom')))
        review = review_candidate(candidate_text='hello', topic='Test', content_type='notes', user=self.user)
        self.assertFalse(review.approved)
        self.assertIn('reviewer_unavailable', review.issues[0])

    def test_validated_workflow_retries_with_feedback_and_marks_needs_review(self):
        set_test_llm(FakeGeminiChatModel(
            structured_payloads={
                'ValidationReview': {'approved': False, 'feedback': 'Too short', 'issues': ['needs_examples']},
            }
        ))
        seen_feedback = []

        def gen(fb: str) -> str:
            seen_feedback.append(fb)
            return f'Draft {len(seen_feedback)}'

        res = run_validated_workflow(
            generate_fn=gen,
            serialize_fn=lambda s: s,
            topic='Regression',
            content_type='notes',
            user=self.user,
            max_retries=2,
        )
        self.assertEqual(res.review_status, 'needs_review')
        self.assertEqual(res.attempts, 2)
        self.assertIn('needs_examples', seen_feedback[1])

    def test_diagnostic_server_side_grading_blocks_client_tampering(self):
        q_payloads = {
            'QuestionCountDecision': {'question_count': 5, 'reasoning': 'Focused topic.'},
            'QuestionSet': {
                'course_name': 'Linear Regression',
                'questions': [
                    {
                        'question_text': f'Question {i} about regression?',
                        'topic': f'Topic {i}',
                        'options': ['Wrong A', 'Right', 'Wrong C', "I don't know about this course"],
                        'correct_answer_index': 1,
                        'explanation': 'Right is correct.',
                        'difficulty_hint': 'Beginner',
                    }
                    for i in range(5)
                ],
            },
            'SyllabusSchema': {
                'course_name': 'Linear Regression',
                'course_objective': 'Master regression.',
                'study_method': 'real_world',
                'difficulty_level': 'beginner',
                'total_modules': 1,
                'total_estimated_hours': 1.0,
                'modules': [{
                    'module_name': 'Module 1',
                    'module_description': 'Basics',
                    'difficulty_level': 'beginner',
                    'topics': [{
                        'topic_name': 'OLS',
                        'short_description': 'Short desc',
                        'detailed_description': 'Detailed explanation for AI tutoring.',
                        'estimated_duration_minutes': 30,
                    }],
                }],
            },
            'ValidationReview': {'approved': True, 'feedback': 'Looks great.', 'issues': []},
        }
        set_test_llm(FakeGeminiChatModel(
            response_text='Explain clearly with real-world housing price examples.',
            structured_payloads=q_payloads,
        ))
        new_course, _, _ = create_course_tree('Ridge Regression')

        start = self.client.post('/api/assessment/initial/', {'course_id': new_course.id}, format='json')
        self.assertEqual(start.status_code, 200)
        self.assertIn('session_id', start.data)
        for q in start.data['questions']:
            self.assertNotIn('correct_answer_index', q)
            self.assertNotIn('explanation', q)

        # Client sends all index 0 (wrong!) + tries injecting bogus questions
        eval_res = self.client.post('/api/assessment/evaluate/', {
            'session_id': start.data['session_id'],
            'answers': [0, 0, 0, 0, 0],
            'questions': [{'correct_answer_index': 0}] * 5,
            'study_method': 'real_world',
        }, format='json')
        self.assertEqual(eval_res.status_code, 201)
        self.assertEqual(eval_res.data['assessment_result']['correct_answers'], 0)
        self.assertEqual(eval_res.data['assessment_result']['knowledge_level'], 'None')

        # Real telemetry recorded (is_estimated=False!)
        usages = TokenUsage.objects.filter(user=self.user, provider='google_gemini', is_estimated=False)
        self.assertTrue(usages.exists())
        self.assertEqual(usages.first().input_tokens, 42)
        self.assertEqual(usages.first().output_tokens, 24)

        # Session cannot be reused
        reuse = self.client.post('/api/assessment/evaluate/', {
            'session_id': start.data['session_id'],
            'answers': [1, 1, 1, 1, 1],
            'study_method': 'real_world',
        }, format='json')
        self.assertEqual(reuse.status_code, 400)

    def test_rag_indexing_access_isolation_and_citations(self):
        # Index both courses
        indexed_a = index_lesson_content(self.lesson, user=self.user)
        indexed_b = index_lesson_content(self.other_lesson, user=self.other_user)
        self.assertGreater(indexed_a, 0)
        self.assertGreater(indexed_b, 0)
        # Re-indexing unchanged content is deduplicated (0 new embeddings)
        self.assertEqual(index_lesson_content(self.lesson, user=self.user), 0)

        # Learner enrolled ONLY in course A cannot retrieve secret vault chunks from course B
        hits = retrieve_relevant_chunks(query='secret vault private', enrollment=self.enrollment, lesson=None, top_k=5)
        for h in hits:
            self.assertNotEqual(h.lesson_id, self.other_lesson.id)

        set_test_llm(FakeGeminiChatModel(structured_payloads={
            'GroundedAnswerOutput': {
                'answer': 'Linear regression minimizes mean squared error [1].',
                'cited_chunk_numbers': [1],
                'grounded_in_material': True,
            },
        }))
        res = self.client.post('/api/chat/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson.id,
            'message': 'How does linear regression fit a line?',
            'context': 'ATTACKER OVERRIDE CONTEXT',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['grounded_in_material'])
        self.assertGreaterEqual(len(res.data['citations']), 1)

    def test_offline_rag_eval_harness(self):
        metrics = run_builtin_offline_eval()
        self.assertEqual(metrics['retrieval']['recall_at_k'], 1.0)
        self.assertEqual(metrics['retrieval']['mrr'], 1.0)
        self.assertGreater(metrics['sample_grounding_overlap'], 0.5)

    @override_settings(AI_DAILY_TOKEN_QUOTA_PER_USER=50)
    def test_daily_token_quota_enforced(self):
        TokenUsage.objects.create(
            user=self.user,
            activity_type='chat',
            provider='google_gemini',
            model_name='gemini-2.5-flash',
            input_tokens=40,
            output_tokens=20,
        )
        set_test_llm(FakeGeminiChatModel())
        res = self.client.post('/api/chat/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson.id,
            'message': 'Hello',
        }, format='json')
        self.assertEqual(res.status_code, 429)

    def test_video_html_escaping_and_csp(self):
        html_out = build_scene_html(
            {
                'scene_id': 's1',
                'scene_type': 'concept_definition',
                'chapter_title': 'Intro',
                'title': '<script>alert(1)</script>',
                'term': '<img src=x onerror=alert(2)>',
                'formal_statement': 'Safe escaping check.',
                'analogy': '',
                'key_terms': ['<b>safe</b>'],
                'narration_beats': [{'text': 'Introduces safe rendering.', 'reveal_step': 0}],
            },
            theme='editorial_warm',
            scene_index=1,
            total_scenes=1,
            reveal_step=0,
            course_topic='XSS Check',
        )
        self.assertNotIn('<script>alert(1)</script>', html_out)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html_out)
        self.assertNotIn('<img src=x', html_out)
        self.assertIn('Content-Security-Policy', html_out)

    def test_topic_quiz_evaluate_cross_course_blocked(self):
        from api.models import Module
        own_mod = Module.objects.create(
            course=self.course, enrollment=self.enrollment, title='Own Mod', order=1, is_generated=True,
        )
        self.lesson.module = own_mod
        self.lesson.enrollment = self.enrollment
        self.lesson.save(update_fields=['module', 'enrollment'])
        other_q = Question.objects.create(
            course=self.other_course,
            module=self.other_mod,
            lesson=self.other_lesson,
            question_type='topic_quiz',
            difficulty='easy',
            question_text='Foreign question?',
            options=['A', 'B', 'C', 'D'],
            correct_answer_index=0,
        )
        res = self.client.post('/api/assessment/topic/evaluate/', {
            'enrollment_id': self.enrollment.id,
            'module_id': 1,
            'lesson_id': self.lesson.id,
            'question_ids': [other_q.id],
            'answers': ['A'],
        }, format='json')
        self.assertEqual(res.status_code, 400)
