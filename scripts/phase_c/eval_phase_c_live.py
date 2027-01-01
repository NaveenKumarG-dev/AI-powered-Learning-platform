"""Phase C Live Flagship Evaluation: Videos (4 domains), Podcasts (2 domains), Coding Lab (6 problems).

Creates real narrated MP4 + WebVTT videos using Gemini storyboard + gemini-3.8-flash-lite-tts
+ Chromium + local KaTeX + Pygments + Matplotlib 300-DPI + FFmpeg, extracts scene key frames
for direct visual inspection, generates chaptered multi-speaker MP3 podcasts, and runs a
6-problem coding generation + independent oracle verification benchmark.

Outputs:
- scripts/phase_c/results_eval_phase_c.json
- assets/screenshots/phase_c/video_<domain>_<scene>.png (key frames for visual audit)
- server/media/eval_phase_c/ (actual playable MP4/VTT/MP3 — git-ignored media dir)

Never prints credentials. Cleans up temporary DB rows on exit.
"""

from __future__ import annotations

import json
import os
import pathlib
import secrets
import shutil
import subprocess
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from django.conf import settings  # noqa: E402

from api.models import TokenUsage, User  # noqa: E402
from api.services.code_problem_service import CodeProblemService  # noqa: E402
from api.services.podcast_service import PodcastService  # noqa: E402
from api.services.tts_service import GeminiTTSService, probe_audio_duration  # noqa: E402
from api.services.video_engine import EducationalVideoPipeline  # noqa: E402

OUT_JSON = REPO_ROOT / "scripts" / "phase_c" / "results_eval_phase_c.json"
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
KEYFRAMES_DIR = REPO_ROOT / "assets" / "screenshots" / "phase_c"
KEYFRAMES_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_OUT = pathlib.Path(settings.MEDIA_ROOT) / "eval_phase_c"
MEDIA_OUT.mkdir(parents=True, exist_ok=True)

VIDEO_DOMAINS = [
    {
        "slug": "math_bayes",
        "topic": "Bayes' Theorem",
        "difficulty": "intermediate",
        "theme": "editorial_warm",
        "content": (
            "Bayes' theorem updates a prior belief P(A) into a posterior P(A|B) = P(B|A)P(A)/P(B). "
            "Example: rare disease prevalence P(D)=0.01, test sensitivity P(+|D)=0.90, false positive rate P(+|~D)=0.09. "
            "Total probability P(+) = 0.90*0.01 + 0.09*0.99 = 0.0981, so posterior P(D|+) = 0.009/0.0981 = 0.0917 (9.2%). "
            "Common mistake: ignoring the low base rate (base-rate fallacy) and assuming a 90% accurate test means 90% chance of disease."
        ),
    },
    {
        "slug": "ml_gradient_descent",
        "topic": "Gradient Descent & Convex Loss",
        "difficulty": "intermediate",
        "theme": "academic_midnight",
        "content": (
            "Gradient descent minimizes a differentiable loss function J(w) = w^2 by stepping opposite the gradient: "
            "w_{t+1} = w_t - alpha * dJ/dw = w_t - 2*alpha*w_t. "
            "The learning rate alpha controls step size: too small converges slowly, too large overshoots and diverges. "
            "Plot f(x)=x^2 to show the convex bowl with one global minimum at x=0."
        ),
    },
    {
        "slug": "bio_crispr",
        "topic": "CRISPR-Cas9 Gene Editing",
        "difficulty": "beginner",
        "theme": "clean_slate",
        "content": (
            "CRISPR-Cas9 is an RNA-guided molecular scissors system. Steps: "
            "(1) Guide RNA (~20 nt) binds complementary DNA target next to PAM (5'-NGG-3'). "
            "(2) Cas9 enzyme recognizes PAM and unwinds target DNA. "
            "(3) Cas9 cuts both strands causing a double-strand break (DSB). "
            "(4) Cell repairs via NHEJ (fast, error-prone indels -> gene knockout) or HDR (template-guided, precise editing in S/G2 phase)."
        ),
    },
    {
        "slug": "prog_decorators",
        "topic": "Python Decorators",
        "difficulty": "intermediate",
        "theme": "editorial_warm",
        "content": (
            "A Python decorator wraps a function to extend behavior (logging, timing, retries) without modifying its source. "
            "Example using functools.wraps:\n"
            "from functools import wraps\n"
            "def log_call(fn):\n"
            "    @wraps(fn)\n"
            "    def wrapper(*args, **kwargs):\n"
            "        print(f'Calling {fn.__name__}')\n"
            "        return fn(*args, **kwargs)\n"
            "    return wrapper\n"
            "@log_call adds logging while @wraps preserves __name__ and __doc__."
        ),
    },
]

PODCAST_DOMAINS = [
    {
        "slug": "bayes_theorem",
        "topic": "Bayes' Theorem & the Base-Rate Fallacy",
        "person1": "Dr. Maya",
        "person2": "Alex",
        "instruction": "Walk through the 1% disease prevalence diagnostic test example and debate why intuition fails.",
        "text": VIDEO_DOMAINS[0]["content"],
    },
    {
        "slug": "crispr_cas9",
        "topic": "CRISPR-Cas9: PAM Sites & NHEJ vs HDR",
        "person1": "Dr. Patel",
        "person2": "Sam",
        "instruction": "Explain how Cas9 finds the exact cut site and contrast knockout (NHEJ) vs precise repair (HDR).",
        "text": VIDEO_DOMAINS[2]["content"],
    },
]

CODING_TASKS = [
    ("Linear Algebra", "Euclidean L2 Norm", "Given space-separated floats, return Euclidean norm (sqrt of sum of squares). oracle_key=l2_norm."),
    ("Probability", "Bayes Posterior Probability", "Given 'prior sensitivity false_positive_rate', return posterior P(H|E). oracle_key=bayes_posterior."),
    ("Algorithms", "Balanced Brackets", "Given a string of brackets (){}[], return true if balanced else false. oracle_key=balanced_brackets."),
    ("Algorithms", "Nth Fibonacci Number", "Given integer n >= 0, return nth Fibonacci number F(0)=0, F(1)=1. oracle_key=fibonacci."),
    ("Number Theory", "Primality Test", "Given integer n, return true if prime else false. oracle_key=is_prime."),
    ("Machine Learning", "OLS Regression Slope", "Given two lines (x values, y values), return OLS slope beta_1. oracle_key=ols_slope."),
]


def extract_keyframes(mp4_path: str, chapters: list[dict], slug: str) -> list[str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return []
    saved = []
    # Extract middle/late frame of up to 4 chapters per video so reveal states are clearly visible
    for i, ch in enumerate(chapters[:4], start=1):
        start_s = float(ch.get("start_seconds", 0.0))
        end_s = float(ch.get("end_seconds", start_s + 2.0))
        ts = max(0.2, start_s + 0.7 * max(0.5, end_s - start_s))
        out_png = KEYFRAMES_DIR / f"video_{slug}_s{i}_{ch.get('scene_type', 'scene')}.png"
        subprocess.run(  # noqa: S603
            [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", mp4_path, "-frames:v", "1", str(out_png)],
            capture_output=True, timeout=30, check=False,
        )
        if out_png.exists() and out_png.stat().st_size > 1000:
            saved.append(str(out_png.relative_to(REPO_ROOT)).replace("\\", "/"))
    return saved


tag = f"__PHASEC_EVAL_{int(time.time())}"
user = None
results: dict = {
    "tts_model": getattr(settings, "GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts"),
    "llm_model": getattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "videos": [],
    "podcasts": [],
    "coding_benchmark": [],
    "token_usage_summary": {},
}

try:
    user = User.objects.create_user(
        email=f"{tag.lower()}@example.com",
        password=secrets.token_urlsafe(16),
        full_name="PhaseC Eval Learner",
    )
    tts = GeminiTTSService()

    # 1) Live Educational Videos (4 domains)
    print("=== 1) Live Educational Videos (4 Domains) ===")
    for item in VIDEO_DOMAINS:
        print(f"  -> Generating video: {item['slug']} ({item['theme']})...")
        t0 = time.perf_counter()
        entry: dict = {"slug": item["slug"], "topic": item["topic"], "theme": item["theme"]}
        try:
            pipe = EducationalVideoPipeline(job_id=f"eval-{item['slug']}", user=user, tts_service=tts, pace_seconds=3.2)
            res = pipe.run(
                topic=item["topic"],
                lesson_content=item["content"],
                difficulty=item["difficulty"],
                theme=item["theme"],
                target_scenes=4,
            )
            dst_mp4 = MEDIA_OUT / f"{item['slug']}.mp4"
            dst_vtt = MEDIA_OUT / f"{item['slug']}.vtt"
            shutil.copy2(res["mp4_path"], dst_mp4)
            shutil.copy2(res["vtt_path"], dst_vtt)
            # Clean source eval copies under media/videos so we don't duplicate
            pathlib.Path(res["mp4_path"]).unlink(missing_ok=True)
            pathlib.Path(res["vtt_path"]).unlink(missing_ok=True)

            kf = extract_keyframes(str(dst_mp4), res["chapters"], item["slug"])
            qa = res["quality_report"]
            entry.update({
                "ok": True,
                "elapsed_s": round(time.perf_counter() - t0, 2),
                "duration_seconds": res["duration_seconds"],
                "mp4_bytes": dst_mp4.stat().st_size,
                "mp4_rel_path": str(dst_mp4.relative_to(REPO_ROOT)).replace("\\", "/"),
                "vtt_rel_path": str(dst_vtt.relative_to(REPO_ROOT)).replace("\\", "/"),
                "keyframes": kf,
                "qa_passed": qa["passed"],
                "qa_issues": qa["issues"],
                "scene_count": qa["scene_count"],
                "distinct_scene_types": qa["distinct_scene_types"],
                "blank_frames": qa["blank_frame_count"],
                "overflow_frames": qa["overflow_frame_count"],
                "av_delta_s": qa["mp4"]["av_duration_delta_seconds"],
                "silence_ratio": qa["silence_ratio"],
                "caption_cues": qa["captions"]["cue_count"],
                "tts_model": qa["tts_model"],
                "tts_cache_hits": qa["tts_cache_hits"],
                "chapters": res["chapters"],
            })
            print(
                f"     [OK] {item['slug']}: {res['duration_seconds']}s, scenes={qa['scene_count']} "
                f"({qa['distinct_scene_types']}), qa={qa['passed']}, av_delta={qa['mp4']['av_duration_delta_seconds']}s, "
                f"{entry['elapsed_s']}s"
            )
        except Exception as exc:
            entry.update({"ok": False, "elapsed_s": round(time.perf_counter() - t0, 2), "error": f"{exc.__class__.__name__}: {str(exc)[:260]}"})
            print(f"     [ERR] {item['slug']}: {entry['error']}")
        results["videos"].append(entry)
        time.sleep(3.0)

    # 2) Live Chaptered Multi-Speaker Podcasts (2 domains)
    print("=== 2) Live Chaptered Multi-Speaker Podcasts (2 Domains) ===")
    pod_svc = PodcastService(tts_service=tts)
    for item in PODCAST_DOMAINS:
        print(f"  -> Generating podcast: {item['slug']}...")
        t0 = time.perf_counter()
        entry = {"slug": item["slug"], "topic": item["topic"]}
        try:
            res = pod_svc.generate_podcast(
                text=item["text"],
                topic_name=item["topic"],
                person1=item["person1"],
                person2=item["person2"],
                instruction=item["instruction"],
                length_mode="concise",
                user=user,
                pace_seconds=3.2,
            )
            dst_mp3 = MEDIA_OUT / f"podcast_{item['slug']}.mp3"
            shutil.copy2(res["audio_path"], dst_mp3)
            pathlib.Path(res["audio_path"]).unlink(missing_ok=True)
            entry.update({
                "ok": True,
                "elapsed_s": round(time.perf_counter() - t0, 2),
                "episode_title": res["episode_title"],
                "duration_seconds": round(probe_audio_duration(str(dst_mp3)), 2),
                "mp3_bytes": dst_mp3.stat().st_size,
                "mp3_rel_path": str(dst_mp3.relative_to(REPO_ROOT)).replace("\\", "/"),
                "chapter_count": len(res["chapters"]),
                "turn_count": res["turn_count"],
                "word_count": res["word_count"],
                "review_status": res["review_status"],
                "tts_model": res["tts_model"],
                "voices": [res["voice1"], res["voice2"]],
                "cache_hits": res["cache_hits"],
                "chapters": res["chapters"],
                "transcript_preview": res["transcript"][:3],
            })
            print(
                f"     [OK] {item['slug']}: {entry['duration_seconds']}s, {len(res['chapters'])} ch, "
                f"{res['turn_count']} turns, {res['word_count']}w, review={res['review_status']}, {entry['elapsed_s']}s"
            )
        except Exception as exc:
            entry.update({"ok": False, "elapsed_s": round(time.perf_counter() - t0, 2), "error": f"{exc.__class__.__name__}: {str(exc)[:260]}"})
            print(f"     [ERR] {item['slug']}: {entry['error']}")
        results["podcasts"].append(entry)
        time.sleep(3.0)

    # 3) Live Coding Problem Generation & Independent Oracle Verification (6 tasks)
    print("=== 3) Live Coding Problem Generation & Oracle Verification (6 Tasks) ===")
    code_svc = CodeProblemService()
    for course_name, topic_name, ctx in CODING_TASKS:
        t0 = time.perf_counter()
        entry = {"course": course_name, "topic": topic_name}
        try:
            gen = code_svc.generate_problem(course_name, topic_name, ctx, user=user, max_attempts=2)
            entry.update({
                "ok": True,
                "elapsed_s": round(time.perf_counter() - t0, 2),
                "title": gen.title,
                "difficulty": gen.difficulty,
                "oracle_key": gen.oracle_key,
                "verification_status": gen.verification_status,
                "is_verified": gen.is_verified,
                "attempts": gen.attempts,
                "visible_tests": len(gen.visible_tests),
                "hidden_tests": len(gen.hidden_tests),
                "hints_count": len(gen.hints),
                "examples_count": len(gen.examples),
                "notes": gen.verification_notes[:220],
            })
            print(
                f"     [OK] {topic_name}: status={gen.verification_status}, oracle={gen.oracle_key}, "
                f"attempts={gen.attempts}, tests={len(gen.visible_tests)}+{len(gen.hidden_tests)}, {entry['elapsed_s']}s"
            )
        except Exception as exc:
            entry.update({"ok": False, "elapsed_s": round(time.perf_counter() - t0, 2), "error": f"{exc.__class__.__name__}: {str(exc)[:260]}"})
            print(f"     [ERR] {topic_name}: {entry['error']}")
        results["coding_benchmark"].append(entry)
        time.sleep(3.0)

    # Summarize real provider token usage (no prompts/secrets)
    by_activity: dict = {}
    for row in TokenUsage.objects.filter(user=user).values("activity_type", "model_name", "input_tokens", "output_tokens", "latency_ms", "is_estimated"):
        k = f"{row['activity_type']}:{row['model_name']}"
        bucket = by_activity.setdefault(k, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_calls": 0})
        bucket["calls"] += 1
        bucket["input_tokens"] += row["input_tokens"] or 0
        bucket["output_tokens"] += row["output_tokens"] or 0
        if row["is_estimated"]:
            bucket["estimated_calls"] += 1
    results["token_usage_summary"] = by_activity
finally:
    if user is not None:
        user.delete()

OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(f"\nSaved Phase C live evaluation -> {OUT_JSON}")
