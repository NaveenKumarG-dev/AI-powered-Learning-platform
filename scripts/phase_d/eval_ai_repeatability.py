"""Phase D Multi-Trial AI Quality Evaluation (Socratic Pedagogy, Mastery Adaptation, Diagnostics).

Runs bounded live Gemini checks to evaluate:
  1. Diagnostic consistency across 2 repeated trials (question count, difficulty mix, IDK option).
  2. Multi-turn Socratic tutoring (Turn 1 conceptual question -> Turn 2 partial guess -> Turn 3 explicit direct request).
  3. Mastery-conditioned explanation contrast (`needs_reinforcement` vs `mastered` on same concept).
  4. Expanded 6-new-domain Coding Lab generation + 26-oracle verification (numerical, DS, string, matrix).

Cleans up all temporary __PHASED_AI_* MySQL rows in finally:.
"""

from __future__ import annotations

import json
import os
import pathlib
import secrets
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from api.models import Concept, Course, Enrollment, LearnerConceptMastery, Lesson, Module, User  # noqa: E402
from api.services.ai import invoke_structured  # noqa: E402
from api.services.ai.prompts import RAG_SOCRATIC_PROMPT  # noqa: E402
from api.services.ai.schemas import GroundedAnswerOutput  # noqa: E402
from api.services.code_problem_service import CodeProblemService  # noqa: E402
from api.services.pre_assessment_service import PreKnowledgeAssessment  # noqa: E402

OUT_JSON = REPO_ROOT / "scripts" / "phase_d" / "results_ai_eval_phase_d.json"
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

stamp = int(time.time())
u = User.objects.create_user(email=f"phased.ai.{stamp}@example.com", password=secrets.token_urlsafe(12), full_name="Eval Learner")
course = Course.objects.create(name=f"__PHASED_AI_{stamp}", title="Machine Learning Foundations", is_sub_topic=True)
mod = Module.objects.create(course=course, title="Optimization", order=1)
les = Lesson.objects.create(
    module=mod,
    title="Gradient Descent",
    order=1,
    content="Gradient descent updates w_{t+1} = w_t - alpha * dJ/dw. Too large alpha overshoots and diverges; too small converges slowly.",
)

report = {"diagnostic_trials": [], "socratic_multiturn": [], "mastery_adaptation": {}, "coding_expanded_6": []}
try:
    # 1) Diagnostic repeatability (2 trials)
    diag = PreKnowledgeAssessment()
    for trial in range(1, 3):
        t0 = time.perf_counter()
        target_n = diag.determine_question_count("Machine Learning Foundations", "Gradient descent, regularization, bias-variance, evaluation.", "intermediate")["question_count"]
        qset = diag.generate_questions(
            "Machine Learning Foundations",
            "Gradient descent, regularization, bias-variance, evaluation.",
            "intermediate",
            target_n,
            user=u,
        )
        qs = [q.model_dump() for q in qset.questions]
        diffs = {}
        idk_ok = 0
        for q in qs:
            d = q.get("difficulty_hint", "unknown")
            diffs[d] = diffs.get(d, 0) + 1
            if any("not sure" in str(o).lower() for o in q.get("options", [])):
                idk_ok += 1
        report["diagnostic_trials"].append({
            "trial": trial,
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "target_count": target_n,
            "returned_count": len(qs),
            "difficulty_counts": diffs,
            "idk_option_present": idk_ok,
        })

    # 2) Multi-turn Socratic pedagogical progression
    sources = "[1] Gradient Descent: w_{t+1} = w_t - alpha * dJ/dw. If learning rate alpha is too large, steps overshoot the minimum and loss can oscillate or diverge. If alpha is too small, convergence is very slow."
    turns = [
        ("vague_question", "Why does my loss explode instead of going down during training?", ""),
        ("partial_guess", "Oh, maybe my step size alpha is too big so it jumps past the bottom?", "Student previously asked why loss explodes. Tutor hinted at step size and slope."),
        ("explicit_direct", "I am stuck, please just tell me the direct answer explaining both too-large and too-small alpha.", "Student made a partial guess about large alpha."),
    ]
    for stage, question, hist in turns:
        t0 = time.perf_counter()
        out, _ = invoke_structured(
            RAG_SOCRATIC_PROMPT,
            {
                "course_name": "Machine Learning Foundations",
                "topic_name": "Gradient Descent",
                "difficulty_instruction": "intermediate intuition plus formula",
                "mastery_brief": "Needs reinforcement on learning rate stability.",
                "sources": sources,
                "history": hist,
                "question": question,
            },
            GroundedAnswerOutput,
            activity_type="chat",
            user=u,
            temperature=0.25,
            max_output_tokens=1024,
        )
        ans = out.answer.strip()
        report["socratic_multiturn"].append({
            "stage": stage,
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "answer": ans,
            "ends_with_question": ans.endswith("?"),
            "gives_direct_explanation": "slow" in ans.lower() and ("overshoot" in ans.lower() or "jump" in ans.lower()),
            "citations": out.cited_chunk_numbers,
        })

    # 3) Mastery-conditioned contrast on identical question
    for label, brief, diff_inst in [
        ("needs_reinforcement", "Learner state: needs_reinforcement (score 32%) on Gradient Descent; repeated mistake confusing alpha with gradient magnitude.", "beginner, concrete analogy, step-by-step"),
        ("mastered", "Learner state: mastered (score 96%, 6 checks) on Gradient Descent; ready for convergence bounds and Lipschitz smoothness.", "advanced, concise mathematical precision"),
    ]:
        out, _ = invoke_structured(
            RAG_SOCRATIC_PROMPT,
            {
                "course_name": "Machine Learning Foundations",
                "topic_name": "Gradient Descent",
                "difficulty_instruction": diff_inst,
                "mastery_brief": brief,
                "sources": sources,
                "history": "",
                "question": "I am stuck, just tell me directly how learning rate affects convergence.",
            },
            GroundedAnswerOutput,
            activity_type="chat",
            user=u,
            temperature=0.2,
            max_output_tokens=768,
        )
        report["mastery_adaptation"][label] = {
            "word_count": len(out.answer.split()),
            "excerpt": out.answer[:320],
            "citations": out.cited_chunk_numbers,
        }

    # 4) Expanded 6 NEW Coding Lab problems covering DS, matrix, stats, string, search, derivative
    csvc = CodeProblemService()
    new_topics = [
        ("Algorithms", "Binary Search Index", "easy", "Given sorted integers on line 1 and target on line 2, return 0-based index or -1."),
        ("Linear Algebra", "Matrix Trace", "easy", "Sum the main diagonal elements of a square matrix given as newline-separated rows."),
        ("Statistics", "Population Standard Deviation", "easy", "Return population standard deviation (divide by N, take sqrt) of space-separated floats."),
        ("Strings", "Levenshtein Edit Distance", "medium", "Compute minimum single-character edit distance between two lines of text."),
        ("Strings", "Run-Length Encoding", "easy", "Compress a string as char+count runs (e.g., aaabbc -> a3b2c1)."),
        ("Deep Learning", "Sigmoid Derivative", "easy", "Compute sigma'(x) = sigma(x)*(1-sigma(x)) for scalar float x."),
    ]
    for c_title, topic, diff, desc in new_topics:
        t0 = time.perf_counter()
        try:
            gen = csvc.generate_problem(
                course_title=c_title,
                topic_name=topic,
                topic_content=desc,
                difficulty=diff,
                user=u,
            )
            report["coding_expanded_6"].append({
                "topic": topic,
                "ok": gen.get("verification_status") in ("oracle_verified", "verified"),
                "elapsed_s": round(time.perf_counter() - t0, 2),
                "verification_status": gen.get("verification_status"),
                "oracle_key": gen.get("oracle_key"),
                "attempts": gen.get("attempts"),
                "tests": len(gen.get("test_cases") or []),
            })
        except Exception as exc:
            report["coding_expanded_6"].append({"topic": topic, "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:140]}"})

    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("DIAG:", report["diagnostic_trials"])
    print("SOCRATIC:", [(x["stage"], x["ends_with_question"], x["gives_direct_explanation"]) for x in report["socratic_multiturn"]])
    print("CODING_NEW_6:", [(x["topic"], x.get("verification_status"), x.get("attempts")) for x in report["coding_expanded_6"]])
    print("Saved ->", OUT_JSON)
finally:
    course.delete()
    u.delete()
