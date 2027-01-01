"""Audit Eval Part 2: Diagnostic math probe, Video Blueprint + slide PNGs, Podcast script, Mind Map, Dynamic Script.

Respects Gemini 15 RPM free-tier limit with short pacing sleeps and graceful exception capture.
"""

import json
import os
import pathlib
import shutil
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from api.services.ai import invoke_structured  # noqa: E402
from api.services.ai.prompts import PODCAST_SCRIPT_PROMPT  # noqa: E402
from api.services.ai.schemas import PodcastScriptOutput  # noqa: E402
from api.services.code_problem_service import get_code_problem_service  # noqa: E402
from api.services.dynamic_script_service import get_dynamic_script_service  # noqa: E402
from api.services.mindmap_service import MindMapService  # noqa: E402
from api.services.podcast_service import get_podcast_service  # noqa: E402
from api.services.pre_assessment_service import PreKnowledgeAssessment  # noqa: E402
from api.services.video_generator import VideoGeneratorService  # noqa: E402

OUT_PATH = REPO_ROOT / "scripts" / "audit_evals" / "results_media_and_probes.json"
SLIDES_DIR = REPO_ROOT / "assets" / "audit-screenshots"
SLIDES_DIR.mkdir(parents=True, exist_ok=True)

out = {
    "deterministic_diagnostic_math_probe": {},
    "video_blueprints": [],
    "rendered_slides": [],
    "podcast_script": {},
    "mindmap": {},
    "dynamic_script": {},
    "coding_problem_math": {},
}

# 1. Deterministic diagnostic grading math flaw probe (0 LLM calls)
pre_svc = PreKnowledgeAssessment()
mock_qs = [
    {"topic": f"T{i}", "correct_answer_index": 0, "difficulty_hint": d}
    for i, d in enumerate(["Beginner", "Beginner", "Intermediate", "Intermediate", "Advanced", "Advanced"])
]
out["deterministic_diagnostic_math_probe"] = {
    "half_idk_two_lucky_guesses": pre_svc.result_to_dict(pre_svc.evaluate_assessment(mock_qs, [0, 0, 1, 3, 3, 3], course_name="Probe")),
    "all_advanced_wrong_beginner_right": pre_svc.result_to_dict(pre_svc.evaluate_assessment(mock_qs, [0, 0, 1, 1, 1, 1], course_name="Probe")),
    "beginner_wrong_advanced_right": pre_svc.result_to_dict(pre_svc.evaluate_assessment(mock_qs, [1, 1, 1, 1, 0, 0], course_name="Probe")),
}
print("DIAG_MATH_PROBE:", json.dumps({k: (v["knowledge_percentage"], v["knowledge_level"], v["dont_know_answers"]) for k, v in out["deterministic_diagnostic_math_probe"].items()}), flush=True)

# 2. Video blueprints + ACTUAL 1920x1080 rendered PNGs (default ENABLE_DDGS_IMAGE_SEARCH=False!)
vg = VideoGeneratorService("00000000-0000-0000-0000-000000000001")
workdir = str(SLIDES_DIR / "_tmp_slides")
os.makedirs(workdir, exist_ok=True)
try:
    for idx, (topic, content) in enumerate([
        ("Bayes' Theorem & Base-Rate Fallacy", "Conditional probability P(D|+) = P(+|D)P(D)/P(+). With 1% prevalence, 99% sensitivity, 5% false positive rate, actual probability is ~16.7%."),
        ("CRISPR-Cas9 Gene Editing", "Guide RNA directs Cas9 to 20nt DNA next to NGG PAM site. Double-strand break repaired by NHEJ (indels/knockout) or HDR (template/precise edit)."),
    ]):
        t0 = time.perf_counter()
        bp = vg.stage1_generate_blueprint(topic, content)
        ms = int((time.perf_counter() - t0) * 1000)
        slides = bp.get("slides", [])
        out["video_blueprints"].append({
            "topic": topic,
            "latency_ms": ms,
            "theme": bp.get("theme"),
            "slide_count": len(slides),
            "unique_layouts": sorted({s["layout"] for s in slides}),
            "narration_word_counts": [len(s["narration"].split()) for s in slides],
            "total_narration_words": sum(len(s["narration"].split()) for s in slides),
            "est_duration_min_at_140wpm": round(sum(len(s["narration"].split()) for s in slides) / 140.0, 2),
            "slides_preview": slides[:3],
        })
        tpl = vg.stage2_get_template(bp.get("theme", "modern_dark"))
        for s_i in [0, min(2, len(slides) - 1)]:
            html_str = vg.populate_template(tpl, slides[s_i], None)
            png_path = str(SLIDES_DIR / f"video_slide_{idx+1}_s{s_i+1}_{bp.get('theme')}.png")
            vg._screenshot_html(html_str, png_path, workdir)
            out["rendered_slides"].append({"topic": topic, "slide_num": s_i + 1, "path": pathlib.Path(png_path).name, "bytes": os.path.getsize(png_path)})
        print(f"VIDEO_OK {topic} {ms}ms slides={len(slides)} theme={bp.get('theme')}", flush=True)
        time.sleep(2)
finally:
    shutil.rmtree(workdir, ignore_errors=True)

# 3. Podcast dialogue script quality (skipping broken edge-tts 403)
try:
    psvc = get_podcast_service()
    personas = psvc.generate_persona_options("CRISPR-Cas9 uses guide RNA and Cas9 endonuclease next to NGG PAM sites; NHEJ causes knockouts while HDR enables precise edits.")
    time.sleep(2)
    scenarios = psvc.generate_scenario_options("CRISPR-Cas9 gene editing overview", personas[0])
    time.sleep(2)
    t0 = time.perf_counter()
    p_script, _ = invoke_structured(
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
    pms = int((time.perf_counter() - t0) * 1000)
    turns = [t.model_dump() for t in p_script.conversation]
    tw = sum(len(t["text"].split()) for t in turns)
    out["podcast_script"] = {
        "status": "PASS",
        "latency_ms": pms,
        "personas": personas,
        "selected_scenario": scenarios[0],
        "turns_count": len(turns),
        "total_words": tw,
        "est_duration_min_at_150wpm": round(tw / 150.0, 2),
        "speakers": sorted({t["speaker"] for t in turns}),
        "turns": turns,
    }
    print(f"PODCAST_OK {pms}ms turns={len(turns)} words={tw}", flush=True)
except Exception as exc:
    out["podcast_script"] = {"status": "FAIL", "error": str(exc)[:300]}
    print("PODCAST_FAIL", exc, flush=True)

time.sleep(2)

# 4. Mind map & Dynamic script
try:
    t0 = time.perf_counter()
    mm = MindMapService.generate_topic_mindmap(
        "CRISPR-Cas9 Gene Editing",
        "Guide RNA directs Cas9 to a 20nt target adjacent to a PAM (NGG) sequence. Double-strand breaks trigger NHEJ (error-prone knockouts) or HDR (template-guided insertion). Key applications include sickle cell therapy and agriculture; risks include off-target edits and germline ethics.",
    )
    out["mindmap"] = {"status": "PASS", "latency_ms": int((time.perf_counter() - t0) * 1000), "data": mm}
    print(f"MINDMAP_OK branches={len(mm['branches'])}", flush=True)
except Exception as exc:
    out["mindmap"] = {"status": "FAIL", "error": str(exc)[:300]}

time.sleep(2)

try:
    t0 = time.perf_counter()
    ds = get_dynamic_script_service().generate_script(
        "CRISPR-Cas9 Gene Editing",
        "NHEJ vs HDR Repair",
        "Compare non-homologous end joining and homology-directed repair.",
        "NHEJ is faster and active throughout the cell cycle but introduces small indels. HDR requires a donor DNA template and is active mostly in S/G2 phase.",
    )
    out["dynamic_script"] = {"status": "PASS", "latency_ms": int((time.perf_counter() - t0) * 1000), "block_types": [b["type"] for b in ds["blocks"]], "data": ds}
    print(f"DYNAMIC_SCRIPT_OK blocks={len(ds['blocks'])} types={[b['type'] for b in ds['blocks']]}", flush=True)
except Exception as exc:
    out["dynamic_script"] = {"status": "FAIL", "error": str(exc)[:300]}

time.sleep(2)

# 5. Math coding problem (no host exec — static review only!)
try:
    t0 = time.perf_counter()
    prob = get_code_problem_service().generate_problem(
        "Mathematics",
        "Bayes Posterior Probability",
        "Compute P(A|B) = P(B|A)*P(A) / (P(B|A)*P(A) + P(B|~A)*(1-P(A))) rounded to 4 decimals.",
    )
    out["coding_problem_math"] = {
        "status": "PASS",
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "title": prob.title,
        "difficulty": prob.difficulty,
        "is_verified": prob.is_verified,
        "visible_tests": prob.visible_tests,
        "hidden_tests": prob.hidden_tests,
        "reference_solution": prob.reference_solution,
    }
    print(f"CODING_MATH_OK title={prob.title!r} verified={prob.is_verified}", flush=True)
except Exception as exc:
    out["coding_problem_math"] = {"status": "FAIL", "error": str(exc)[:300]}

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2)
print("SAVED:", OUT_PATH, flush=True)
