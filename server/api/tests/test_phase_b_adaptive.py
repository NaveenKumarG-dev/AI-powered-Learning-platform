"""Phase B comprehensive regression tests: concept DAG, mastery engine, RAG rewrite/hybrid,
indexing observability, adaptive dual-mode tutor, remediation practice, duplicate detection,
and dry-run reconciliation command.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    CourseConcept,
    Enrollment,
    LearnerConceptMastery,
    Lesson,
    LessonProgress,
    MasteryEvidence,
    PersonalizedSyllabus,
    QuizAttempt,
    RemediationRecord,
)
from api.services.ai import set_test_embeddings, set_test_llm
from api.services.ai.rag import (
    answer_with_rag,
    cosine_rank,
    index_lesson_content,
    mark_lesson_index_stale,
    should_rewrite_query,
)
from api.services.concept_service import (
    add_prerequisite,
    detect_duplicate_courses,
    resolve_or_create_concept,
    topological_sort_concepts,
    would_create_cycle,
)
from api.services.mastery_service import (
    build_learner_mastery_brief,
    recompute_mastery_from_evidence,
    record_mastery_evidence,
)
from api.services.pre_assessment_service import PreKnowledgeAssessment
from api.tests.fakes import FakeEmbeddings, FakeGeminiChatModel
from api.tests.utils import create_course_tree, create_user


class PhaseBAdaptiveLearningTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = create_user('learnerb@example.com', 'StrongPass!123')
        self.other = create_user('otherb@example.com', 'StrongPass!456')
        self.course, self.mod1, self.lesson1 = create_course_tree(
            'Linear Regression',
            content='## Linear Regression\n\nLinear regression fits a line minimizing mean squared error (MSE).',
        )
        self.lesson1b = Lesson.objects.create(
            module=self.mod1,
            title='Logistic Regression',
            order=2,
            content='## Logistic Regression\n\nLogistic regression uses the sigmoid function for binary classification.',
        )
        self.other_course, self.other_mod, self.other_lesson = create_course_tree(
            'Secret Vault',
            content='## Secret\n\nThis secret vault lesson belongs strictly to another course.',
        )
        self.enrollment = Enrollment.objects.create(
            user=self.user, course=self.course, diagnosed_level='intermediate',
        )
        self.client.force_authenticate(user=self.user)
        set_test_embeddings(FakeEmbeddings())

    def tearDown(self):
        set_test_llm(None)
        set_test_embeddings(None)

    # ── Concept DAG & Duplicate Prevention ───────────────────────────────────

    def test_concept_alias_dedup_cycle_rejection_and_topo_sort(self):
        a = resolve_or_create_concept('Linear Model Hypothesis', domain='ai_ml', difficulty='beginner')
        a_dup = resolve_or_create_concept('linear model hypothesis', domain='ai_ml', difficulty='beginner')
        self.assertEqual(a.id, a_dup.id)
        b = resolve_or_create_concept('Mean Squared Error Loss', domain='ai_ml', difficulty='intermediate')
        c = resolve_or_create_concept('Gradient Descent Optimization', domain='ai_ml', difficulty='advanced')

        add_prerequisite(b, a)
        add_prerequisite(c, b)

        # Direct self-loop and indirect 3-node cycle must be rejected!
        self.assertTrue(would_create_cycle(a.id, a.id))
        self.assertTrue(would_create_cycle(a.id, c.id))
        with self.assertRaises(ValidationError):
            add_prerequisite(a, c)

        ordered = [x.id for x in topological_sort_concepts([c, b, a])]
        self.assertEqual(ordered, [a.id, b.id, c.id])

        # Duplicate course detector catches near-identical titles
        dups = detect_duplicate_courses('linear regression', category='ai_ml')
        self.assertTrue(any(d.id == self.course.id for d in dups))

        res_dup = self.client.post('/api/courses/', {
            'name': 'Linear Regression!',
            'title': 'Linear Regression!',
            'category': 'ai_ml',
            'difficulty_level': 'beginner',
        }, format='json')
        # Non-staff user gets 403 or if staff gets 409
        staff = create_user('staffb@example.com', 'StaffPass!123', is_staff=True)
        self.client.force_authenticate(user=staff)
        res_dup = self.client.post('/api/courses/', {
            'name': 'Linear Regression!',
            'title': 'Linear Regression!',
            'category': 'ai_ml',
            'difficulty_level': 'beginner',
        }, format='json')
        self.assertEqual(res_dup.status_code, 409)
        self.assertTrue(res_dup.data['duplicates'])

    # ── Mastery Engine (Deterministic, Explainable, Idempotent) ─────────────

    def test_mastery_states_uncertainty_contradiction_and_idempotency(self):
        c1 = resolve_or_create_concept('Vectors', domain='mathematics', difficulty='beginner')
        c2 = resolve_or_create_concept('Matrices', domain='mathematics', difficulty='intermediate')
        CourseConcept.objects.create(course=self.course, concept=c1, order=1)
        CourseConcept.objects.create(course=self.course, concept=c2, order=2)

        # Single lucky correct answer MUST NOT reach mastered!
        _, m1, created = record_mastery_evidence(
            user=self.user, concept=c1,
            source_type=MasteryEvidence.SourceType.DIAGNOSTIC,
            outcome=MasteryEvidence.Outcome.CORRECT,
            difficulty='beginner', idempotency_key='ev-1',
        )
        self.assertTrue(created)
        self.assertNotEqual(m1.state, LearnerConceptMastery.State.MASTERED)
        self.assertLessEqual(float(m1.mastery_score), 75.0)

        # Replaying same idempotency_key does NOT inflate evidence count!
        _, m1_dup, created2 = record_mastery_evidence(
            user=self.user, concept=c1,
            source_type=MasteryEvidence.SourceType.DIAGNOSTIC,
            outcome=MasteryEvidence.Outcome.CORRECT,
            difficulty='beginner', idempotency_key='ev-1',
        )
        self.assertFalse(created2)
        self.assertEqual(m1_dup.evidence_count, 1)

        # Adding quiz correct evidence reaches mastered & schedules spaced review!
        for k in range(2):
            _, m1, _ = record_mastery_evidence(
                user=self.user, concept=c1,
                source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                outcome=MasteryEvidence.Outcome.CORRECT,
                difficulty='intermediate', idempotency_key=f'ev-q-{k}',
            )
        self.assertEqual(m1.state, LearnerConceptMastery.State.MASTERED)
        self.assertIsNotNone(m1.next_review_at)
        self.assertGreaterEqual(m1.interval_days, 1)

        # Subsequent incorrect quiz miss triggers needs_reinforcement without touching unrelated c2!
        _, m1_drop, _ = record_mastery_evidence(
            user=self.user, concept=c1,
            source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
            outcome=MasteryEvidence.Outcome.INCORRECT,
            difficulty='intermediate', idempotency_key='ev-miss',
            metadata={'misconception_tag': 'sign_error'},
        )
        self.assertEqual(m1_drop.state, LearnerConceptMastery.State.NEEDS_REINFORCEMENT)
        self.assertFalse(LearnerConceptMastery.objects.filter(user=self.user, concept=c2).exists())

        # Contradiction (misses beginner, hits advanced) sets contradiction_flag and blocks mastery!
        record_mastery_evidence(
            user=self.user, concept=c2,
            source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
            outcome=MasteryEvidence.Outcome.INCORRECT,
            difficulty='beginner', idempotency_key='c2-b',
        )
        _, m2, _ = record_mastery_evidence(
            user=self.user, concept=c2,
            source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
            outcome=MasteryEvidence.Outcome.CORRECT,
            difficulty='advanced', idempotency_key='c2-a',
        )
        self.assertTrue(m2.contradiction_flag)
        self.assertNotEqual(m2.state, LearnerConceptMastery.State.MASTERED)

        # Uncertain answers lower score & confidence; old evidence decays smoothly
        c3 = resolve_or_create_concept('Eigen', domain='mathematics', difficulty='advanced')
        ev_old, _, _ = record_mastery_evidence(
            user=self.user, concept=c3,
            source_type=MasteryEvidence.SourceType.DIAGNOSTIC,
            outcome=MasteryEvidence.Outcome.UNCERTAIN,
            difficulty='beginner', idempotency_key='c3-u',
        )
        MasteryEvidence.objects.filter(pk=ev_old.id).update(recorded_at=timezone.now() - timedelta(days=90))
        m3 = recompute_mastery_from_evidence(self.user, c3)
        self.assertEqual(m3.uncertain_count, 1)
        self.assertEqual(float(m3.mastery_score), 0.0)
        self.assertLess(float(m3.confidence), 0.35)

        brief = build_learner_mastery_brief(self.user, self.course)
        self.assertIn('Vectors', brief['gaps'])

    def test_diagnostic_count_validation_retries_short_response(self):
        class ShortThenFullFake(FakeGeminiChatModel):
            calls: int = 0

            def with_structured_output(self, schema, **kwargs):
                from langchain_core.runnables import RunnableLambda
                def _run(_in, config=None):
                    self.calls += 1
                    n = 5 if self.calls == 1 else 6
                    return schema.model_validate({
                        'course_name': 'Math',
                        'questions': [
                            {
                                'question_text': f'Question {i}?',
                                'topic': f'Topic {i}',
                                'options': ['A', 'B', 'C', "I'm not sure"],
                                'correct_answer_index': 1,
                                'explanation': 'B is right.',
                                'difficulty_hint': ['Beginner', 'Intermediate', 'Advanced'][i % 3],
                            }
                            for i in range(n)
                        ],
                    })
                return RunnableLambda(_run)

        fake = ShortThenFullFake()
        set_test_llm(fake)
        qset = PreKnowledgeAssessment().generate_questions('Math', 'Core concepts', 'Beginner', 6, user=self.user)
        self.assertEqual(len(qset.questions), 6)
        self.assertEqual(fake.calls, 2)

    # ── Remediation Deduplication & Follow-Up Practice Grading ──────────────

    def test_remediation_dedup_and_follow_up_practice_updates_mastery(self):
        set_test_llm(FakeGeminiChatModel(structured_payloads={
            'RemediationOutput': {
                'remediation_notes': [{
                    'sub_topic': 'MSE Loss',
                    'content': 'Mean squared error squares residuals before averaging them across samples.',
                    'likely_misconception': '',
                    'uncertainty_note': 'Single miss — checking basic formula recall.',
                    'worked_example': 'Residuals [1, -2] -> (1 + 4)/2 = 2.5.',
                }],
                'follow_up_questions': [{
                    'question': 'What is MSE for residuals [2, -2]?',
                    'options': ['0', '2', '4', '8'],
                    'correct_answer_index': 2,
                    'explanation': '(4 + 4)/2 = 4.',
                    'concept_tag': 'MSE Loss',
                }],
            },
            'ValidationReview': {'approved': True, 'feedback': 'Clear.', 'issues': []},
        }))

        r1 = self.client.post('/api/assessment/topic/remediation/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson1.id,
            'topic_name': self.lesson1.title,
            'weak_areas': ['MSE formula'],
        }, format='json')
        self.assertEqual(r1.status_code, 200)
        self.assertFalse(r1.data['cached'])
        self.assertNotIn('correct_answer_index', r1.data['follow_up_questions'][0])
        rec_id = r1.data['remediation_record_id']
        fq_id = r1.data['follow_up_questions'][0]['id']

        # Identical weak areas reuse existing open RemediationRecord (dedup, 0 extra LLM calls!)
        set_test_llm(None)
        r2 = self.client.post('/api/assessment/topic/remediation/', {
            'enrollment_id': self.enrollment.id,
            'lesson_id': self.lesson1.id,
            'topic_name': self.lesson1.title,
            'weak_areas': ['MSE formula'],
        }, format='json')
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.data['cached'])
        self.assertEqual(r2.data['remediation_record_id'], rec_id)

        # Cross-user cannot read or submit another user's remediation record
        self.client.force_authenticate(user=self.other)
        self.assertEqual(
            self.client.post(f'/api/mastery/remediation/{rec_id}/practice/evaluate/', {
                'question_ids': [fq_id], 'answers': ['4'],
            }, format='json').status_code,
            404,
        )

        # Owner completes follow-up practice -> resolves record & updates mastery evidence!
        self.client.force_authenticate(user=self.user)
        ev = self.client.post(f'/api/mastery/remediation/{rec_id}/practice/evaluate/', {
            'question_ids': [fq_id], 'answers': ['4'],
        }, format='json')
        self.assertEqual(ev.status_code, 200)
        self.assertEqual(ev.data['status'], RemediationRecord.Status.RESOLVED)
        self.assertEqual(ev.data['score_percent'], 100.0)
        self.assertTrue(MasteryEvidence.objects.filter(user=self.user, source_type='follow_up_practice').exists())

    # ── RAG Indexing Status, Stale Invalidation, Rewrite, Hybrid & Socratic ─

    def test_rag_indexing_status_stale_invalidation_and_reindex_api(self):
        cnt = index_lesson_content(self.lesson1, user=self.user)
        self.assertGreater(cnt, 0)
        self.lesson1.refresh_from_db()
        self.assertEqual(self.lesson1.index_status, Lesson.IndexStatus.INDEXED)
        self.assertGreater(self.lesson1.indexed_chunk_count, 0)

        self.lesson1.content = '## Linear Regression Revised\n\nUpdated derivation of ordinary least squares.'
        self.lesson1.save(update_fields=['content'])
        mark_lesson_index_stale(self.lesson1)
        self.lesson1.refresh_from_db()
        self.assertEqual(self.lesson1.index_status, Lesson.IndexStatus.STALE)

        status_res = self.client.get(f'/api/lessons/{self.lesson1.id}/index-status/')
        self.assertEqual(status_res.status_code, 200)
        self.assertEqual(status_res.data['index_status'], 'stale')

        reidx = self.client.post(f'/api/lessons/{self.lesson1.id}/reindex/', {}, format='json')
        self.assertEqual(reidx.status_code, 200)
        self.assertEqual(reidx.data['index_status'], 'indexed')

        # Cross-user cannot inspect or trigger reindex
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(f'/api/lessons/{self.lesson1.id}/index-status/').status_code, 404)

    def test_rag_query_rewrite_dedup_and_socratic_mode(self):
        index_lesson_content(self.lesson1, user=self.user)
        index_lesson_content(self.lesson1b, user=self.user)
        index_lesson_content(self.other_lesson, user=self.other)

        self.assertTrue(should_rewrite_query('How does it differ?', [{'role': 'user', 'content': 'Tell me about logistic regression'}]))
        self.assertFalse(should_rewrite_query('Explain mean squared error loss carefully.', []))

        set_test_llm(FakeGeminiChatModel(structured_payloads={
            'RewrittenQueryOutput': {
                'standalone_query': 'How does logistic regression sigmoid differ from linear regression MSE? secret vault',
                'needs_rewrite': True,
                'reasoning': 'Resolved pronoun "it".',
            },
            'GroundedAnswerOutput': {
                'answer': 'Before I give the answer directly, what output range does sigmoid produce [1]?',
                'cited_chunk_numbers': [1],
                'grounded_in_material': True,
            },
        }))

        # Even if rewritten query mentions "secret vault", SQL filter blocks Course B!
        res = answer_with_rag(
            question='How does it differ?',
            enrollment=self.enrollment,
            lesson=self.lesson1,
            topic_name=self.lesson1.title,
            chat_history=[{'role': 'user', 'content': 'Explain logistic regression'}],
            user=self.user,
            tutor_mode='socratic',
            difficulty_override='beginner',
        )
        self.assertEqual(res['tutor_mode'], 'socratic')
        self.assertEqual(res['difficulty_applied'], 'beginner')
        self.assertTrue(res['rewritten_query'])
        for c in res['citations']:
            self.assertNotEqual(c['lesson_id'], self.other_lesson.id)

        # Near-duplicate chunk removal check
        class FakeChunk:
            def __init__(self, cid, text, emb):
                self.id = cid
                self.lesson_id = 1
                self.topic_name = 'T'
                self.content = text
                self.embedding = emb
                self.chunk_index = cid

        ranked = cosine_rank(
            [1.0, 0.0],
            [
                FakeChunk(1, 'linear regression fits a line minimizing MSE error', [1.0, 0.0]),
                FakeChunk(2, 'linear regression fits a line minimizing MSE error', [0.99, 0.01]),
                FakeChunk(3, 'sigmoid function classifies binary targets cleanly', [0.9, 0.1]),
            ],
            query_text='linear regression',
            top_k=3,
        )
        self.assertEqual([r.chunk_id for r in ranked], [1, 3])

    def test_reconcile_legacy_completions_dry_run_command(self):
        lp = LessonProgress.objects.create(
            enrollment=self.enrollment, lesson=self.lesson1,
            is_completed=True, status=LessonProgress.Status.COMPLETED,
            mastery_state=LessonProgress.MasteryState.MASTERED,
        )
        QuizAttempt.objects.create(
            enrollment=self.enrollment, module=self.mod1, lesson=self.lesson1,
            attempt_type=QuizAttempt.AttemptType.TOPIC_QUIZ,
            score_percent=20, passed=False, pass_threshold=80,
            correct_answers=1, total_questions=5,
        )
        out = StringIO()
        call_command('reconcile_legacy_completions', '--json', stdout=out)
        self.assertIn('"mode": "dry_run"', out.getvalue())
        self.assertIn('"flagged_count": 1', out.getvalue())
        lp.refresh_from_db()
        self.assertTrue(lp.is_completed)  # Dry-run MUST NOT mutate DB!

    def test_concept_graph_and_syllabus_preferences_api(self):
        c1 = resolve_or_create_concept('Hypothesis', domain='ai_ml', difficulty='beginner')
        CourseConcept.objects.create(course=self.course, concept=c1, order=1)
        PersonalizedSyllabus.objects.create(
            enrollment=self.enrollment,
            syllabus_data={'course_name': 'LR', 'modules': [{'module_name': 'M1', 'order': 1}, {'module_name': 'M2', 'order': 2}]},
        )

        g = self.client.get(f'/api/courses/{self.course.id}/concept_graph/')
        self.assertEqual(g.status_code, 200)
        self.assertEqual(len(g.data['nodes']), 1)

        prof = self.client.get(f'/api/mastery/profile/?course_id={self.course.id}')
        self.assertEqual(prof.status_code, 200)
        self.assertIn('summary', prof.data)

        # Phase E (PQA-13): Reversing core prerequisite sequence is rejected (400),
        # while changing study_method succeeds and refreshes ai_system_prompt!
        rev = self.client.put(f'/api/assessment/syllabus/{self.enrollment.id}/preferences/', {
            'study_method': 'theory_depth',
            'module_order': [1, 0],
        }, format='json')
        self.assertEqual(rev.status_code, 400)

        upd = self.client.put(f'/api/assessment/syllabus/{self.enrollment.id}/preferences/', {
            'study_method': 'theory_depth',
        }, format='json')
        self.assertEqual(upd.status_code, 200)
        self.assertTrue(upd.data['ai_system_prompt_updated'])
        self.enrollment.refresh_from_db()
        self.assertIn('deep theoretical foundations', self.enrollment.ai_system_prompt)

        bad = self.client.put(f'/api/assessment/syllabus/{self.enrollment.id}/preferences/', {
            'module_order': [0, 0],
        }, format='json')
        self.assertEqual(bad.status_code, 400)

    def test_repair_json_latex_escapes(self):
        from api.services.ai.rag import _repair_json_latex_escapes
        corrupted = '$P(A \thinspace|\thinspace B) = \x0crac{P(B \thinspace|\thinspace A)P(A)}{P(B)}$'
        repaired = _repair_json_latex_escapes(corrupted)
        self.assertIn('\\frac{', repaired)
        self.assertIn('\\thinspace', repaired)
        self.assertNotIn('\x0c', repaired)
        self.assertNotIn('\t', repaired)


class PhaseBConcurrencyTests(TransactionTestCase):
    """Validates concurrent duplicate mastery evidence submissions on real MySQL row locks."""

    def test_concurrent_mastery_evidence_idempotency(self):
        user = create_user('conc@example.com', 'StrongPass!123')
        concept = resolve_or_create_concept('Concurrency Concept', domain='mathematics', difficulty='intermediate')

        def _submit(_i):
            close_old_connections()
            _, m, created = record_mastery_evidence(
                user=user,
                concept=concept,
                source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                outcome=MasteryEvidence.Outcome.CORRECT,
                difficulty='intermediate',
                idempotency_key='same-submission-key-1',
            )
            return created, m.evidence_count

        with ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(_submit, range(4)))

        created_flags = [r[0] for r in results]
        self.assertEqual(created_flags.count(True), 1)
        self.assertEqual(MasteryEvidence.objects.filter(user=user, concept=concept).count(), 1)
        self.assertEqual(LearnerConceptMastery.objects.get(user=user, concept=concept).evidence_count, 1)
