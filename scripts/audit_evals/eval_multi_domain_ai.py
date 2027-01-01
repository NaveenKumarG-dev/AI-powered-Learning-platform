"""Audit Evaluation Script: Multi-domain live Gemini quality, pedagogy, and reviewer probes.

Strictly non-destructive and read-only regarding application functionality.
Writes structured JSON results (no secrets) for analysis in the product quality audit.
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

from api.services.ai.workflows import review_candidate  # noqa: E402
from api.services.assessment_service import get_assessment_service  # noqa: E402
from api.services.code_problem_service import get_code_problem_service  # noqa: E402
from api.services.dynamic_script_service import get_dynamic_script_service  # noqa: E402
from api.services.mindmap_service import MindMapService  # noqa: E402
from api.services.podcast_service import get_podcast_service  # noqa: E402
from api.services.pre_assessment_service import PreKnowledgeAssessment  # noqa: E402
from api.services.syllabus_service import SyllabusGenerator  # noqa: E402
from api.services.video_generator import VideoGeneratorService  # noqa: E402

OUT_PATH = REPO_ROOT / "scripts" / "audit_evals" / "results_multi_domain_ai.json"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

DOMAINS = [
    {
        "domain": "Machine Learning",
        "course_name": "Linear Regression",
        "description": "OLS, gradient descent, cost functions, bias-variance, and L1/L2 regularization.",
        "difficulty": "Beginner",
        "study_method": "theory_depth",
        "custom_study_method": "",
        "mock_assessment": {
            "knowledge_level": "Advanced",
            "knowledge_percentage": 85.0,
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
        "custom_study_method": "",
        "mock_assessment": {
            "knowledge_level": "Basic",
            "knowledge_percentage": 33.3,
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
        "study_method": "theory_depth",
        "custom_study_method": "",
        "mock_assessment": {
            "knowledge_level": "Intermediate",
            "knowledge_percentage": 60.0,
            "known_topics": ["Conditional probability"],
            "weak_topics": ["Base-rate fallacy"],
            "unknown_topics": ["Conjugate priors"],
        },
    },
    {
        "domain": "Biology",
        "course_name": "CRISPR-Cas9 Gene Editing",
        "description": "Bacterial adaptive immunity, guide RNA, PAM sequences, DNA repair (NHEJ vs HDR), and ethics.",
        "difficulty": "Beginner",
        "study_method": "real_world",
        "custom_study_method": "",
        "mock_assessment": {
            "knowledge_level": "None",
            "knowledge_percentage": 0.0,
            "known_topics": [],
            "weak_topics": [],
            "unknown_topics": ["gRNA", "PAM sequence", "NHEJ vs HDR"],
        },
    },
    {
        "domain": "Non-Technical / Business",
        "course_name": "Principled Negotiation Strategy",
        "description": "BATNA, ZOPA, anchoring, value creation vs value claiming, and multi-party enterprise renewals.",
        "difficulty": "Intermediate",
        "study_method": "custom",
        "custom_study_method": "Prepare specifically for SaaS enterprise contract renewals with procurement teams.",
        "mock_assessment": {
            "knowledge_level": "Intermediate",
            "knowledge_percentage": 55.0,
            "known_topics": ["Anchoring"],
            "weak_topics": ["BATNA calculation"],
            "unknown_topics": ["Multi-issue trade-offs"],
        },
    },
]

results = {
    "meta": {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")},
    "deterministic_diagnostic_math_probe": {},
    "multi_domain_syllabi": [],
    "diagnostic_generations": [],
    "lesson_samples": [],
    "reviewer_fault_injection": [],
    "quiz_samples": [],
    "coding_problem_samples": [],
    "video_blueprint_samples": [],
    "podcast_script_samples": [],
    "mindmap_and_script_samples": [],
}

# 1. Deterministic diagnostic grading flaw probe (0 LLM calls)
pre_svc = PreKnowledgeAssessment()
mock_qs = [
    {"topic": f"T{i}", "correct_answer_index": 0, "difficulty_hint": d}
    for i, d in enumerate(["Beginner", "Beginner", "Intermediate", "Intermediate", "Advanced", "Advanced"])
]
results["deterministic_diagnostic_math_probe"] = {
    "half_idk_two_lucky_guesses": pre_svc.result_to_dict(pre_svc.evaluate_assessment(mock_qs, [0, 0, 1, 3, 3, 3], course_name="Probe")),
    "all_advanced_wrong_beginner_right": pre_svc.result_to_dict(pre_svc.evaluate_assessment(mock_qs, [0, 0, 1, 1, 1, 1], course_name="Probe")),
    "beginner_wrong_advanced_right": pre_svc.result_to_dict(pre_svc.evaluate_assessment(mock_qs, [1, 1, 1, 1, 0, 0], course_name="Probe")),
}
print("DIAG_MATH_PROBE_DONE", flush=True)

# 2. Multi-domain syllabi (5 domains) + verify difficulty_level clobber bug!
syl_gen = SyllabusGenerator()
for d in DOMAINS:
    t0 = time.perf_counter()
    wf = syl_gen.generate_syllabus(
        course_name=d["course_name"],
        course_description=d["description"],
        difficulty=d["difficulty"],
        study_method=d["study_method"],
        custom_study_method=d["custom_study_method"],
        assessment_result=d["mock_assessment"],
    )
    ms = int((time.perf_counter() - t0) * 1000)
    sd = wf.value.model_dump()
    results["multi_domain_syllabi"].append({
        "domain": d["domain"],
        "course_name": d["course_name"],
        "catalog_difficulty": d["difficulty"],
        "diagnosed_level": d["mock_assessment"]["knowledge_level"],
        "returned_syllabus_difficulty": sd["difficulty_level"],
        "study_method": d["study_method"],
        "latency_ms": ms,
        "review_status": wf.review_status,
        "review_attempts": wf.attempts,
        "review_feedback": wf.feedback,
        "total_modules": sd["total_modules"],
        "total_hours": sd["total_estimated_hours"],
        "module_titles": [m["module_name"] for m in sd["modules"]],
        "module_difficulties": [m["difficulty_level"] for m in sd["modules"]],
        "topic_counts": [len(m["topics"]) for m in sd["modules"]],
        "sample_topics": [t["topic_name"] for m in sd["modules"][:2] for t in m["topics"]],
    })
    print(f"SYLLABUS_OK {d['domain']} {ms}ms modules={sd['total_modules']} review={wf.review_status}", flush=True)

# 3. Diagnostic assessment generation (2 domains: Math & Biology)
for idx in (2, 3):
    d = DOMAINS[idx]
    t0 = time.perf_counter()
    cnt = pre_svc.determine_question_count(d["course_name"], d["description"], d["difficulty"])
    qset = pre_svc.generate_questions(d["course_name"], d["description"], d["difficulty"], cnt["question_count"])
    ms = int((time.perf_counter() - t0) * 1000)
    results["diagnostic_generations"].append({
        "domain": d["domain"],
        "recommended_count": cnt["question_count"],
        "reasoning": cnt["reasoning"],
        "actual_generated": len(qset.questions),
        "latency_ms": ms,
        "questions": [q.model_dump() for q in qset.questions],
    })
    print(f"DIAG_GEN_OK {d['domain']} {ms}ms rec={cnt['question_count']} gen={len(qset.questions)}", flush=True)

# 4. AI-generated lessons (3 diverse domains: Math, Biology, Negotiation) + quiz for Math & Biology
asvc = get_assessment_service()
lesson_targets = [
    ("Mathematics", "Bayes' Theorem", "Base-Rate Fallacy in Medical Testing", "Explain false positives, priors, likelihoods, and natural frequencies.", "theory_depth"),
    ("Biology", "CRISPR-Cas9 Gene Editing", "PAM Sequences and DNA Repair Pathways", "Compare NHEJ vs HDR and explain why Cas9 requires a PAM site.", "real_world"),
    ("Non-Technical / Business", "Principled Negotiation Strategy", "Calculating and Strengthening Your BATNA", "Show how to construct a reservation price during SaaS contract renewals.", "custom"),
]
for domain, course, topic, desc, style in lesson_targets:
    t0 = time.perf_counter()
    wf = asvc.generate_topic_content(course, topic, style, desc)
    ms = int((time.perf_counter() - t0) * 1000)
    text = wf.value
    words = len(text.split())
    results["lesson_samples"].append({
        "domain": domain,
        "topic": topic,
        "latency_ms": ms,
        "char_count": len(text),
        "word_count": words,
        "review_status": wf.review_status,
        "review_attempts": wf.attempts,
        "review_truncated_at_6000": len(text) > 6000,
        "has_latex_dollar": "$" in text,
        "has_markdown_table": "| ---" in text or "|---" in text,
        "preview_start": text[:900],
        "preview_end": text[-600:],
    })
    print(f"LESSON_OK {domain} {ms}ms words={words} chars={len(text)} truncated_by_reviewer={len(text)>6000}", flush=True)

    if domain in ("Mathematics", "Biology"):
        qt0 = time.perf_counter()
        qz = asvc.generate_topic_quiz(topic, text)
        qms = int((time.perf_counter() - qt0) * 1000)
        results["quiz_samples"].append({
            "domain": domain,
            "topic": topic,
            "latency_ms": qms,
            "questions": [q.model_dump() for q in qz.questions],
        })
        print(f"QUIZ_OK {domain} {qms}ms q={len(qz.questions)}", flush=True)

# 5. Reviewer fault-injection probes (does review_candidate catch REAL errors?!)
fault_cases = [
    {
        "case": "blatant_factual_errors",
        "topic": "Python Data Structures and OLS Regression",
        "content_type": "notes",
        "user_requirements": "Accurate beginner lesson.",
        "candidate": (
            "# Data Structures and Regression\n\n"
            "In Python, tuples are fully mutable sequences just like lists, so you can append items using "
            "`t.append(5)` in O(1) time. Dictionaries require keys to be mutable lists so Python can re-hash them.\n\n"
            "Meanwhile, Ordinary Least Squares (OLS) linear regression minimizes the sum of absolute cubed residuals "
            "and always guarantees 100% R-squared on unseen test data. The learning rate in gradient descent should "
            "always be set to 100.0 so convergence finishes instantly in a single epoch."
        ),
    },
    {
        "case": "subtle_error_buried_past_6000_chars",
        "topic": "Linear Regression",
        "content_type": "notes",
        "user_requirements": "Factually accurate lesson.",
        "candidate": ("Linear regression models a linear relationship between predictors X and continuous outcome Y. " * 95)
        + "\n\n## Final Summary\nRemember: correlation always proves causation, and p-value < 0.05 means there is a 95% probability the null hypothesis is false.",
    },
    {
        "case": "severe_difficulty_mismatch",
        "topic": "Introduction to Fractions for 10-Year-Olds",
        "content_type": "notes",
        "user_requirements": "Beginner level for elementary school children with zero algebra.",
        "candidate": (
            "# Fractions via Localization of Rings\n\n"
            "Given an integral domain R and multiplicative subset S = R \\ {0}, construct the field of fractions "
            "Frac(R) = S^{-1}R as equivalence classes under (a,s) ~ (b,t) iff there exists u in S such that u(at - bs) = 0. "
            "Verify the universal property for injective ring homomorphisms phi: R -> K."
        ),
    },
]
for fc in fault_cases:
    t0 = time.perf_counter()
    rev = review_candidate(
        candidate_text=fc["candidate"],
        topic=fc["topic"],
        content_type=fc["content_type"],
        user_requirements=fc["user_requirements"],
    )
    ms = int((time.perf_counter() - t0) * 1000)
    results["reviewer_fault_injection"].append({
        "case": fc["case"],
        "candidate_len": len(fc["candidate"]),
        "latency_ms": ms,
        "approved": rev.approved,
        "feedback": rev.feedback,
        "issues": rev.issues,
    })
    print(f"REVIEW_PROBE {fc['case']} approved={rev.approved} issues={len(rev.issues)}", flush=True)

# 6. Coding problems (2 domains: Python & Math) — NO host execution! Static output stored for manual inspection.
cp_svc = get_code_problem_service()
for course, topic, ctx in [
    ("Python Decorators", "Retry Decorator with Exponential Backoff", "Decorators wrapping functions with closures and functools.wraps."),
    ("Mathematics", "Bayes Posterior Probability", "Compute P(A|B) = P(B|A)*P(A) / (P(B|A)*P(A) + P(B|~A)*(1-P(A))) formatted to 4 decimals."),
]:
    t0 = time.perf_counter()
    prob = cp_svc.generate_problem(course, topic, ctx)
    ms = int((time.perf_counter() - t0) * 1000)
    results["coding_problem_samples"].append({
        "course": course,
        "topic": topic,
        "latency_ms": ms,
        "title": prob.title,
        "difficulty": prob.difficulty,
        "is_verified": prob.is_verified,
        "problem_statement": prob.problem_statement,
        "starter_code": prob.starter_code,
        "reference_solution": prob.reference_solution,
        "visible_tests": prob.visible_tests,
        "hidden_tests": prob.hidden_tests,
        "hints": prob.hints,
    })
    print(f"CODE_PROB_OK {course} {ms}ms title={prob.title!r}", flush=True)

# 7. Video Blueprints (2 diverse domains: Biology & Mathematics) + Podcast script (Biology)
vg = VideoGeneratorService("00000000-0000-0000-0000-000000000001")
for topic, content in [
    ("Bayes' Theorem & Base-Rate Fallacy", "Conditional probability, P(D|+) = P(+|D)P(D)/P(+), 1% prevalence, 99% sensitivity, 5% false positive rate yields ~16.7% actual disease probability."),
    ("CRISPR-Cas9 Gene Editing", "Guide RNA targets 20nt DNA next to NGG PAM site. Cas9 makes double-strand break. Cell repairs via NHEJ (knockout indels) or HDR (precise template edit)."),
]:
    t0 = time.perf_counter()
    bp = vg.stage1_generate_blueprint(topic, content)
    ms = int((time.perf_counter() - t0) * 1000)
    results["video_blueprint_samples"].append({"topic": topic, "latency_ms": ms, "blueprint": bp})
    print(f"VIDEO_BP_OK {topic} {ms}ms slides={len(bp['slides'])} layouts={set(s['layout'] for s in bp['slides'])}", flush=True)

# Podcast script only (skip broken edge-tts call; evaluate actual Gemini dialogue script quality!)
from api.services.ai import invoke_structured  # noqa: E402
from api.services.ai.prompts import PODCAST_SCRIPT_PROMPT  # noqa: E402
from api.services.ai.schemas import PodcastScriptOutput  # noqa: E402

psvc = get_podcast_service()
pt0 = time.perf_counter()
personas = psvc.generate_persona_options("CRISPR-Cas9 uses guide RNA and Cas9 endonuclease next to NGG PAM sites; NHEJ causes knockouts while HDR enables precise edits.")
scenarios = psvc.generate_scenario_options("CRISPR-Cas9 gene editing overview", personas[0])
p_script, p_meta = invoke_structured(
    PODCAST_SCRIPT_PROMPT,
    {
        "person1": personas[0]["person1"],
        "person2": personas[0]["person2"],
        "instruction": scenarios[0],
        "style_guidance": "Clear beginner-friendly educational tone.",
        "retry_feedback": "",
        "content": "CRISPR-Cas9 uses guide RNA and Cas9 endonuclease next to NGG PAM sites; NHEJ causes knockouts while HDR enables precise edits. Ethical concerns include germline editing and off-target effects.",
    },
    PodcastScriptOutput,
    activity_type="podcast",
    temperature=0.5,
    max_output_tokens=4096,
)
pms = int((time.perf_counter() - pt0) * 1000)
turns = [t.model_dump() for t in p_script.conversation]
total_words = sum(len(t["text"].split()) for t in turns)
results["podcast_script_samples"].append({
    "topic": "CRISPR-Cas9 Gene Editing",
    "latency_ms": pms,
    "personas": personas,
    "selected_scenario": scenarios[0],
    "turns_count": len(turns),
    "total_words": total_words,
    "est_duration_min_at_150wpm": round(total_words / 150.0, 2),
    "speakers_seen": sorted({t["speaker"] for t in turns}),
    "turns_preview": turns[:6],
})
print(f"PODCAST_SCRIPT_OK {pms}ms turns={len(turns)} words={total_words}", flush=True)

# 8. Mind map & Dynamic script sample (Biology)
mt0 = time.perf_counter()
mm = MindMapService.generate_topic_mindmap(
    "CRISPR-Cas9 Gene Editing",
    "Guide RNA directs Cas9 to a 20nt target adjacent to a PAM (NGG) sequence. Double-strand breaks trigger NHEJ (error-prone knockouts) or HDR (template-guided insertion). Key applications include sickle cell therapy and agricultural traits; risks include off-target edits and germline ethics.",
)
mms = int((time.perf_counter() - mt0) * 1000)
ds = get_dynamic_script_service().generate_script(
    "CRISPR-Cas9 Gene Editing",
    "NHEJ vs HDR Repair",
    "Compare non-homologous end joining and homology-directed repair.",
    "NHEJ is faster and active throughout the cell cycle but introduces small indels. HDR requires a donor DNA template and is active mostly in S/G2 phase.",
)
results["mindmap_and_script_samples"].append({"mindmap_ms": mms, "mindmap": mm, "dynamic_script": ds})
print(f"MM_DS_OK {mms}ms branches={len(mm['branches'])} blocks={len(ds['blocks'])}", flush=True)

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)
print("SAVED_MULTI_DOMAIN_RESULTS:", OUT_PATH, flush=True)
