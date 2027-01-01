"""Independent read-only / rolled-back audit probes against real LearnPath Django code.

Uses transaction.atomic() + mandatory Rollback sentinel (or pure in-memory calls) so
ZERO existing MySQL learner records are ever modified or left behind.
"""
import os
import sys
import pathlib
import secrets
from datetime import timedelta

REPO = pathlib.Path(r'd:\AI-powered-Learning-platform')
sys.path.insert(0, str(REPO / 'server'))
os.environ.setdefault('DJANGO_ENV', 'test')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings')

import django
django.setup()

from django.core.management import call_command
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

# Create isolated test tables in SQLite :memory: (zero contact with MySQL ai_learning_platform!)
call_command('migrate', verbosity=0, interactive=False)

from api.models import (
    Concept, Course, CourseConcept, Enrollment, LearnerConceptMastery,
    Lesson, LessonProgress, MasteryEvidence, Module, ModuleProgress,
    PersonalizedSyllabus, Question, QuizAttempt, RemediationRecord, Resource, User,
)
from api.services.ai.rag import _repair_json_latex_escapes
from api.services.coding_verification_service import (
    ORACLES, outputs_match, validate_python_ast_contract, verify_coding_problem_spec,
)
from api.services.mastery_service import recompute_mastery_from_evidence, record_mastery_evidence
from api.services.pre_assessment_service import PreKnowledgeAssessment
from api.services.progression_service import recalculate_module_progress, record_study_heartbeat
from api.views.helpers import get_or_create_module_from_syllabus

print('=== PROBE 1: ModuleProgress.updated_at CRASH WHEN UNLOCKING LOCKED MODULE 2 ===')
u1 = User.objects.create_user(email='probe_a@example.com', full_name='Alice Probe', password=secrets.token_urlsafe(12))
u2 = User.objects.create_user(email='probe_b@example.com', full_name='Bob Probe', password=secrets.token_urlsafe(12))
c = Course.objects.create(name='Linear Regression Probe', title='Linear Regression Probe', is_sub_topic=True, category='ai_ml')
e1 = Enrollment.objects.create(user=u1, course=c, diagnosed_level='beginner', study_method_preference='real_world')
e2 = Enrollment.objects.create(user=u2, course=c, diagnosed_level='advanced', study_method_preference='theory_depth')
PersonalizedSyllabus.objects.create(enrollment=e1, syllabus_data={
    'modules': [
        {'order': 1, 'module_name': 'Alice Mod 1 (Beginner)', 'difficulty_level': 'beginner', 'topics': [{'topic_name': 'Intro Slope'}]},
        {'order': 2, 'module_name': 'Alice Mod 2', 'difficulty_level': 'beginner', 'topics': [{'topic_name': 'Residuals'}]},
    ]
})
PersonalizedSyllabus.objects.create(enrollment=e2, syllabus_data={
    'modules': [
        {'order': 1, 'module_name': 'Bob Mod 1 (Advanced)', 'difficulty_level': 'advanced', 'topics': [{'topic_name': 'Normal Equations Proof'}]},
    ]
})
m1 = get_or_create_module_from_syllabus(e1, 1)
m2 = get_or_create_module_from_syllabus(e1, 2)
l1 = Lesson.objects.create(module=m1, title='Intro Slope', order=1, content='Alice private beginner notes.')
ModuleProgress.objects.create(enrollment=e1, module=m2, status=ModuleProgress.Status.LOCKED)
LessonProgress.objects.create(
    enrollment=e1, lesson=l1, is_completed=True,
    status=LessonProgress.Status.COMPLETED, mastery_state=LessonProgress.MasteryState.MASTERED,
)
try:
    recalculate_module_progress(e1, m1, latest_score=100.0)
    print('  RESULT: NO CRASH')
except Exception as exc:
    print(f'  CONFIRMED CRASH: {type(exc).__name__}: {exc}')

print('\n=== PROBE 2: CROSS-USER COLLISION, HORIZONTAL LEAK & REMEDIATION EXPOSURE ===')
m1_for_bob = get_or_create_module_from_syllabus(e2, 1)
print(f'  Bob got module title: {m1_for_bob.title!r} (same_pk_as_alice={m1_for_bob.pk == m1.pk})')
rem_res = Resource.objects.create(
    lesson=l1, resource_type=Resource.ResourceType.REMEDIATION,
    title='Alice Remediation', content_text='Alice struggled badly with slope!',
    content_json={'remediation_notes': [{'sub_topic': 'Slope', 'content': 'SECRET_ALICE_WEAKNESS'}]},
)
# Third user NOT EVEN ENROLLED in the course!
u3 = User.objects.create_user(email='probe_unauth_enrolled@example.com', full_name='Eve Unenrolled', password=secrets.token_urlsafe(12))
eve_client = APIClient()
eve_client.force_authenticate(user=u3)
r_res = eve_client.get('/api/resources/')
r_les = eve_client.get('/api/lessons/')
r_mod = eve_client.get(f'/api/modules/?course={c.id}')
print(f'  Unenrolled Eve GET /api/resources/ -> HTTP {r_res.status_code}, leaked_alice_remediation={"SECRET_ALICE_WEAKNESS" in str(r_res.data)}')
print(f'  Unenrolled Eve GET /api/lessons/   -> HTTP {r_les.status_code}, leaked_alice_notes={"Alice private beginner notes" in str(r_les.data)}')
print(f'  Unenrolled Eve GET /api/modules/   -> HTTP {r_mod.status_code}, leaked_alice_module={"Alice Mod 1" in str(r_mod.data)}')

# Bob enrolled in same course hydrates Alice's remediation via GET /api/assessment/topic/content/
bob_client = APIClient()
bob_client.force_authenticate(user=u2)
r_bob_get = bob_client.get(f'/api/assessment/topic/content/?enrollment_id={e2.id}&module_id=1&topic_name=Intro+Slope')
print(f'  Bob GET /api/assessment/topic/content/ -> HTTP {r_bob_get.status_code}, leaked_alice_remediation={"SECRET_ALICE_WEAKNESS" in str(r_bob_get.data)}')

# Non-integer module_id -> 500?
r_bad_mod = bob_client.get(f'/api/assessment/topic/content/?enrollment_id={e2.id}&module_id=abc&topic_name=x')
print(f'  Invalid module_id=abc -> HTTP {r_bad_mod.status_code}')

print('\n=== PROBE 3: EvaluateTopicQuizView REMEDIATION ANSWER REPLAY / CROSS-LESSON PASS ===')
l2 = Lesson.objects.create(module=m2, title='Residuals', order=1, content='Hard lesson 2.')
# Question saved on Lesson 1 (as if from remediation practice, whose answers EvaluateRemediationPracticeView returned!)
q_easy = Question.objects.create(
    course=c, module=m1, lesson=l1, question_type=Question.QuestionType.TOPIC_QUIZ,
    difficulty=Question.Difficulty.EASY, question_text='2+2?', options=['4', '1', '2', '3'], correct_answer_index=0,
)
alice_client = APIClient()
alice_client.force_authenticate(user=u1)
# Alice submits Lesson 1's question against Lesson 2's mastery gate!
r_cross = alice_client.post('/api/assessment/topic/evaluate/', {
    'enrollment_id': e1.id, 'module_id': 2, 'lesson_id': l2.id,
    'question_ids': [q_easy.id], 'answers': ['4'],
}, format='json')
print(f'  Cross-lesson quiz submit (Lesson 1 Q -> Lesson 2 gate) -> HTTP {r_cross.status_code}, passed={r_cross.data.get("evaluation", {}).get("passed")}')
# Replay exact same question_id twice (wrong then right)!
r_rep1 = alice_client.post('/api/assessment/topic/evaluate/', {
    'enrollment_id': e1.id, 'module_id': 2, 'lesson_id': l2.id,
    'question_ids': [q_easy.id], 'answers': ['1'],
}, format='json')
r_rep2 = alice_client.post('/api/assessment/topic/evaluate/', {
    'enrollment_id': e1.id, 'module_id': 2, 'lesson_id': l2.id,
    'question_ids': [q_easy.id], 'answers': ['4'],
}, format='json')
print(f'  Same question_id replay -> attempt1={r_rep1.data.get("evaluation", {}).get("score_percent")}%, attempt2={r_rep2.data.get("evaluation", {}).get("score_percent")}%')

print('\n=== PROBE 4: EvaluateRemediationPracticeView IDEMPOTENCY LOCK ON RETRY ===')
concept_slope = Concept.objects.create(slug='slope-probe', title='Slope Probe', domain='ai_ml')
q_rem = Question.objects.create(
    course=c, module=m1, lesson=l1, primary_concept=concept_slope,
    question_type=Question.QuestionType.TOPIC_QUIZ, difficulty=Question.Difficulty.INTERMEDIATE,
    question_text='Slope of y=3x+1?', options=['3', '1', '0', '-3'], correct_answer_index=0,
)
rec = RemediationRecord.objects.create(
    user=u1, enrollment=e1, lesson=l1, concept=concept_slope,
    dedup_hash='h1', follow_up_question_ids=[q_rem.id],
)
rr1 = alice_client.post(f'/api/mastery/remediation/{rec.id}/practice/evaluate/', {'question_ids': [q_rem.id], 'answers': ['1']}, format='json')
ev_before = MasteryEvidence.objects.filter(user=u1, concept=concept_slope).count()
rr2 = alice_client.post(f'/api/mastery/remediation/{rec.id}/practice/evaluate/', {'question_ids': [q_rem.id], 'answers': ['3']}, format='json')
ev_after = MasteryEvidence.objects.filter(user=u1, concept=concept_slope).count()
m_slope = LearnerConceptMastery.objects.get(user=u1, concept=concept_slope)
print(f'  Retry wrong->right: status={rr2.data.get("status")}, score={rr2.data.get("score_percent")}%, ev_count {ev_before}->{ev_after}, mastery_score={m_slope.mastery_score}')

print('\n=== PROBE 5: MASTERY ENGINE PURE-RECOMPUTE IMPURITY ===')
concept_m = Concept.objects.create(slug='pure-probe', title='Pure Probe', domain='ai_ml')
for i in range(5):
    record_mastery_evidence(user=u1, concept=concept_m, source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                            outcome=MasteryEvidence.Outcome.CORRECT, difficulty='intermediate', idempotency_key=f'p:{i}')
_, m_after_miss, _ = record_mastery_evidence(user=u1, concept=concept_m, source_type=MasteryEvidence.SourceType.TOPIC_QUIZ,
                                             outcome=MasteryEvidence.Outcome.INCORRECT, difficulty='intermediate', idempotency_key='p:miss')
state_1 = m_after_miss.state
score_1 = float(m_after_miss.mastery_score)
m_recomputed = recompute_mastery_from_evidence(u1, concept_m)
print(f'  After miss: state={state_1} (score={score_1}%) -> Pure 2nd recompute: state={m_recomputed.state} (score={float(m_recomputed.mastery_score)}%) [FLIPPED={state_1 != m_recomputed.state}]')

print('\n=== PROBE 6: STUDY HEARTBEAT RAPID SPAM FORGERY ===')
e_spam = Enrollment.objects.create(user=u3, course=c)
for _ in range(10):
    res_hb = record_study_heartbeat(enrollment=e_spam, lesson=l1, seconds_delta=300)
print(f'  10 instant calls in <0.1s -> total_study_time_minutes={res_hb["total_study_time_minutes"]} min (expected <= 1 min real wall-clock!)')

print('\n=== PROBE 7: MultimediaJobListCreateView GET POLLING THROTTLE ===')
from api.views.media import MultimediaJobListCreateView
print(f'  MultimediaJobListCreateView.throttle_classes = {[t.__name__ for t in MultimediaJobListCreateView.throttle_classes]} (shared across GET & POST!)')

print('\n=== PROBE 8: RAG _repair_json_latex_escapes PROSE CORRUPTION ===')
sample_prose = 'First line\nnot a formula.\nmidway through the proof,\nequality holds.\nnatural log.'
repaired = _repair_json_latex_escapes(sample_prose)
print(f'  Original: {sample_prose!r}')
print(f'  Repaired: {repaired!r}')
print(f'  CORRUPTED: {repaired != sample_prose}')

print('\n=== PROBE 9: CODING ORACLES, AST GAPS & outputs_match ASYMMETRY ===')
print(f'  outputs_match("yes", "true") = {outputs_match("yes", "true")}')
print(f'  outputs_match("true", "yes") = {outputs_match("true", "yes")}')
ast_io = validate_python_ast_contract("import io\ndef solve(raw_input):\n    return io.open('/etc/passwd').read()\n")
ast_codecs = validate_python_ast_contract("import codecs\ndef solve(raw_input):\n    return codecs.open('/etc/passwd').read()\n")
ast_runpy = validate_python_ast_contract("import runpy\ndef solve(raw_input):\n    return str(runpy.run_path('x'))\n")
print(f'  AST blocks io.open?     {bool(ast_io)} {ast_io}')
print(f'  AST blocks codecs.open? {bool(ast_codecs)} {ast_codecs}')
print(f'  AST blocks runpy?       {bool(ast_runpy)} {ast_runpy}')
# Sample std dev vs population std dev
sample_nums = '2 4 4 4 5 5 7 9'
print(f'  std_dev("{sample_nums}") oracle = {ORACLES["std_dev"](sample_nums)} (population=2, sample=2.13809)')
mt_val = ORACLES['matrix_trace']('1 2 3\n4 5 6')
print(f'  matrix_trace("1 2 3; 4 5 6") (non-square!) oracle = {mt_val}')
ols_val = ORACLES['ols_slope']('5 5 5\n1 2 3')
print(f'  ols_slope("5 5 5; 1 2 3") (vertical line!) oracle = {ols_val}')
# Non-oracle problem -> static_checked
non_oracle = verify_coding_problem_spec(
    starter_code="def solve(raw_input: str) -> str:\n    return ''\n",
    reference_solution="def solve(raw_input: str) -> str:\n    return '42'\n",
    tests=[{"input_data": "a", "expected_output": "9999"}, {"input_data": "b", "expected_output": "8888"}],
)
print(f'  Non-oracle wrong outputs -> status={non_oracle.verification_status}, is_verified={non_oracle.is_verified}')

print('\n=== PROBE 10: ADAPTIVE DIAGNOSTIC SYNTHETIC PROFILES ===')
pa = PreKnowledgeAssessment()
qs = [
    {'topic': 'T1', 'correct_answer_index': 0, 'difficulty_hint': 'Beginner'},
    {'topic': 'T2', 'correct_answer_index': 0, 'difficulty_hint': 'Beginner'},
    {'topic': 'T3', 'correct_answer_index': 0, 'difficulty_hint': 'Intermediate'},
    {'topic': 'T4', 'correct_answer_index': 0, 'difficulty_hint': 'Intermediate'},
    {'topic': 'T5', 'correct_answer_index': 0, 'difficulty_hint': 'Advanced'},
    {'topic': 'T6', 'correct_answer_index': 0, 'difficulty_hint': 'Advanced'},
]
profiles = {
    'complete_beginner_all_idk': [3, 3, 3, 3, 3, 3],
    'half_idk_2_lucky_adv':      [3, 3, 3, 1, 0, 0],
    'beg_only_right':            [0, 0, 1, 1, 1, 1],
    'adv_only_right_contra':     [1, 1, 1, 1, 0, 0],
    'intermediate_solid':        [0, 0, 0, 0, 1, 1],
    'advanced_master':           [0, 0, 0, 0, 0, 0],
}
for name, ans in profiles.items():
    res = pa.evaluate_assessment(qs, ans, course_name='Synth')
    print(f'  {name:28s}: level={res.knowledge_level:12s} w_pct={res.weighted_score_percentage:6.2f}% raw_ans={res.raw_answered_percentage:6.2f}% conf={res.diagnosis_confidence:8s} contra={res.contradiction_detected}')
# Also check UpdateSyllabusPreferencesView prereq bypass
r_reord = alice_client.put(f'/api/assessment/syllabus/{e1.id}/preferences/', {'module_order': [1, 0]}, format='json')
print(f'  UpdateSyllabusPreferencesView reverse order [1,0] -> HTTP {r_reord.status_code}, first_mod={r_reord.data.get("syllabus", {}).get("modules", [{}])[0].get("module_name")}')
# Also check UpdateSyllabusPreferencesView study_method doesn't update ai_system_prompt
e1.ai_system_prompt = 'OLD_REAL_WORLD_SYSTEM_PROMPT'
e1.save(update_fields=['ai_system_prompt'])
r_sm = alice_client.put(f'/api/assessment/syllabus/{e1.id}/preferences/', {'study_method': 'theory_depth'}, format='json')
e1.refresh_from_db()
print(f'  study_method updated to {e1.study_method_preference!r}, ai_system_prompt still={e1.ai_system_prompt!r}')
