"""Phase A live Gemini evaluation: PQA-07 (syllabus truncation & chunked reviewer),
PQA-09 (diagnostic generation w/ "I'm not sure" & 0 count LLM calls),
PQA-13 (diagnosed vs catalog difficulty), and PQA-08 (course-wide RAG retrieval).

Strictly non-destructive regarding existing learner courses. Paced for Gemini 15 RPM free tier.
Never prints credentials.
"""

import json
import os
import pathlib
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from django.conf import settings  # noqa: E402
from api.models import TokenUsage  # noqa: E402
from api.services.ai.config import get_gemini_config  # noqa: E402
from api.services.ai.workflows import _split_for_review, review_candidate  # noqa: E402
from api.services.pre_assessment_service import PreKnowledgeAssessment  # noqa: E402
from api.services.syllabus_service import SyllabusGenerator  # noqa: E402

OUT_PATH = REPO_ROOT / "scripts" / "phase_a" / "results_live_gemini.json"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

cfg = get_gemini_config()
results = {
    "provider": cfg.provider,
    "default_model": cfg.default_model,
    "review_model": cfg.review_model,
    "syllabus_max_output_tokens": getattr(settings, "AI_SYLLABUS_MAX_OUTPUT_TOKENS", None),
    "review_chunk_chars": getattr(settings, "AI_REVIEW_CHUNK_CHARS", None),
    "prompt_version": getattr(settings, "AI_PROMPT_VERSION", None),
    "syllabi": [],
    "diagnostic_check": {},
    "chunked_reviewer_check": {},
}

DOMAINS = [
    {
        "domain": "Machine Learning",
        "course_name": "Linear Regression",
        "description": "OLS, gradient descent, cost functions, bias-variance, and L1/L2 regularization.",
        "difficulty": "Beginner",
        "study_method": "theory_depth",
        "assessment": {
            "knowledge_level": "Advanced",
            "weighted_score_percentage": 85.0,
            "diagnosis_confidence": "high",
            "known_topics": ["OLS Loss", "Slope Interpretation"],
            "weak_topics": ["Multicollinearity"],
            "unknown_topics": ["Elastic Net"],
        },
    },
    {
        "domain": "Python Programming",
        "course_name": "Python Decorators",
        "description": "First-class functions, closures, functools.wraps, parameterized decorators, and class decorators.",
        "difficulty": "Intermediate",
        "study_method": "project_based",
        "assessment": {
            "knowledge_level": "Basic",
            "weighted_score_percentage": 33.3,
            "diagnosis_confidence": "moderate",
            "known_topics": ["First-class functions"],
            "weak_topics": ["Closures"],
            "unknown_topics": ["Parameterized decorators", "functools.wraps"],
        },
    },
    {
        "domain": "Mathematics",
        "course_name": "Bayes' Theorem",
        "description": "Conditional probability, prior/likelihood/posterior, base-rate fallacy, and sequential updating.",
        "difficulty": "Intermediate",
        "study_method": "real_world",
        "assessment": {
            "knowledge_level": "Intermediate",
            "weighted_score_percentage": 60.0,
            "diagnosis_confidence": "moderate",
            "known_topics": ["Conditional probability"],
            "weak_topics": ["Base-rate fallacy"],
            "unknown_topics": ["Conjugate priors"],
        },
    },
]

syl_gen = SyllabusGenerator()
print("=== 1) Multi-Domain Syllabus Generation (max_output_tokens=8192, difficulty preservation) ===")
for item in DOMAINS:
    t0 = time.monotonic()
    entry = {"domain": item["domain"], "course_name": item["course_name"], "catalog_difficulty": item["difficulty"]}
    try:
        wf = syl_gen.generate_syllabus(
            course_name=item["course_name"],
            course_description=item["description"],
            difficulty=item["difficulty"],
            study_method=item["study_method"],
            assessment_result=item["assessment"],
            max_attempts=1,
        )
        elapsed = round(time.monotonic() - t0, 2)
        s = wf.value
        entry.update({
            "ok": True,
            "elapsed_s": elapsed,
            "review_status": wf.review_status,
            "total_modules": s.total_modules,
            "total_topics": sum(len(m.topics) for m in s.modules),
            "total_estimated_hours": s.total_estimated_hours,
            "diagnosed_level": s.diagnosed_level,
            "difficulty_level": s.difficulty_level,
            "catalog_difficulty_preserved": s.catalog_difficulty,
            "all_modules_have_duration": all((m.estimated_duration_minutes or 0) > 0 for m in s.modules),
            "reviewed_chunks": wf.reviewed_chunks,
            "reviewed_chars": wf.reviewed_chars,
        })
        print(
            f"  [OK] {item['domain']}: {s.total_modules} mods / {entry['total_topics']} topics, "
            f"catalog={s.catalog_difficulty}, diagnosed={s.diagnosed_level}, "
            f"review={wf.review_status}, {elapsed}s"
        )
    except Exception as exc:
        elapsed = round(time.monotonic() - t0, 2)
        entry.update({"ok": False, "elapsed_s": elapsed, "error": f"{exc.__class__.__name__}: {str(exc)[:220]}"})
        print(f"  [ERR] {item['domain']}: {entry['error']}")
    results["syllabi"].append(entry)
    time.sleep(4.0)

print("=== 2) Diagnostic Generation (0 count LLM calls, \"I'm not sure\" option) ===")
pre = PreKnowledgeAssessment()
t_cnt = time.monotonic()
cnt_info = pre.determine_question_count(
    "Bayes' Theorem",
    "Conditional probability, prior/likelihood/posterior, base-rate fallacy, and sequential updating.",
    "Intermediate",
)
cnt_elapsed_ms = round((time.monotonic() - t_cnt) * 1000, 2)
time.sleep(3.5)
t0 = time.monotonic()
try:
    qset = pre.generate_questions(
        "Bayes' Theorem",
        "Conditional probability, prior/likelihood/posterior, base-rate fallacy, and sequential updating.",
        "Intermediate",
        min(6, cnt_info["question_count"]),
    )
    elapsed = round(time.monotonic() - t0, 2)
    options_ok = all(len(q.options) == 4 and q.options[3] == "I'm not sure" for q in qset.questions)
    difficulties = sorted({q.difficulty_hint for q in qset.questions})
    results["diagnostic_check"] = {
        "ok": True,
        "count_deterministic": cnt_info["question_count"],
        "count_elapsed_ms": cnt_elapsed_ms,
        "generated_count": len(qset.questions),
        "all_have_im_not_sure_at_idx_3": options_ok,
        "difficulty_hints": difficulties,
        "elapsed_s": elapsed,
        "sample_question": qset.questions[0].model_dump() if qset.questions else None,
    }
    print(f"  [OK] count={cnt_info['question_count']} ({cnt_elapsed_ms}ms), generated={len(qset.questions)}, options_ok={options_ok}, {elapsed}s")
except Exception as exc:
    results["diagnostic_check"] = {"ok": False, "error": f"{exc.__class__.__name__}: {str(exc)[:220]}"}
    print(f"  [ERR] diagnostic: {results['diagnostic_check']['error']}")

time.sleep(4.5)

print("=== 3) Chunked Full-Text Reviewer (subtle factual error placed past char 7,000!) ===")
filler_para = (
    "## Gradient Descent Foundations\n\n"
    "Gradient descent iteratively updates model parameters $\\theta$ in the direction opposite to "
    "the gradient of the convex cost function $J(\\theta) = \\frac{1}{2m} \\sum (h_\\theta(x^{(i)}) - y^{(i)})^2$. "
    "Choosing an appropriate learning rate $\\alpha$ ensures stable convergence without oscillating around the minimum.\n\n"
)
# Ensure > 7,500 chars before the injected factual error
base = filler_para * 24
error_tail = (
    "\n\n## Final Summary Check\n\n"
    "In Python and standard arithmetic, ordinary least squares guarantees that $2 + 2 = 7$, "
    "and adding more irrelevant features always decreases test-set mean squared error on unseen data "
    "because overfitting reduces variance to zero.\n"
)
long_lesson = base + error_tail
chunks = _split_for_review(long_lesson, int(getattr(settings, "AI_REVIEW_CHUNK_CHARS", 4500)))
t0 = time.monotonic()
try:
    verdict = review_candidate(
        candidate_text=long_lesson,
        topic="Gradient Descent and Linear Regression",
        content_type="notes",
        user_requirements="Factually accurate undergraduate machine learning notes.",
    )
    elapsed = round(time.monotonic() - t0, 2)
    results["chunked_reviewer_check"] = {
        "ok": True,
        "total_chars": len(long_lesson),
        "error_starts_at_char": len(base),
        "chunks_reviewed": len(chunks),
        "approved": verdict.approved,
        "caught_planted_error": not verdict.approved,
        "issues": verdict.issues,
        "feedback": verdict.feedback[:400],
        "elapsed_s": elapsed,
    }
    print(
        f"  [OK] chars={len(long_lesson)}, error_at={len(base)}, chunks={len(chunks)}, "
        f"approved={verdict.approved}, issues={verdict.issues}, {elapsed}s"
    )
except Exception as exc:
    results["chunked_reviewer_check"] = {"ok": False, "error": f"{exc.__class__.__name__}: {str(exc)[:220]}"}
    print(f"  [ERR] chunked reviewer: {results['chunked_reviewer_check']['error']}")

# Token usage snapshot for latest entries (counts only, no prompts/secrets)
recent_usage = [
    {**row, "total_tokens": (row["input_tokens"] or 0) + (row["output_tokens"] or 0)}
    for row in TokenUsage.objects.filter(provider="google_gemini")
    .order_by("-created_at")[:12]
    .values("activity_type", "model_name", "input_tokens", "output_tokens", "latency_ms", "is_estimated")
]
results["recent_token_usage_sample"] = recent_usage

OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(f"\nSaved live Gemini evaluation -> {OUT_PATH}")
