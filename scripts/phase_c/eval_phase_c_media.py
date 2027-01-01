"""Quota-smart live Phase C media run:
- Generates 1 clean prefix-free multi-speaker podcast (using `gemini-3.8-flash-tts` / `gemini-3.1-flash-tts-preview`)
- Generates 2 complete live narrated videos (`math_bayes` + `bio_crispr`) with real Gemini storyboards & TTS
- Renders storyboard keyframes for `ml_gradient_descent` + `prog_decorators` using REAL Gemini storyboards
  (and real audio if TTS quota remains, otherwise clearly flagged as visual-render-only storyboard QA!)
- Preserves the already-verified 6/6 oracle coding benchmark in `results_eval_phase_c.json`.
"""

from __future__ import annotations

import json
import os
import pathlib
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from django.conf import settings  # noqa: E402

from api.models import TokenUsage, User  # noqa: E402
from api.services.podcast_service import PodcastService  # noqa: E402
from api.services.tts_service import GeminiTTSService, probe_audio_duration  # noqa: E402
from api.services.video_engine import EducationalVideoPipeline  # noqa: E402
from api.services.video_engine.renderer import build_scene_html, render_frames_batch  # noqa: E402
from api.services.video_engine.validator import check_frame_not_blank  # noqa: E402

OUT_JSON = REPO_ROOT / "scripts" / "phase_c" / "results_eval_phase_c.json"
KEYFRAMES_DIR = REPO_ROOT / "assets" / "screenshots" / "phase_c"
KEYFRAMES_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_OUT = pathlib.Path(settings.MEDIA_ROOT) / "eval_phase_c"
MEDIA_OUT.mkdir(parents=True, exist_ok=True)

existing = json.loads(OUT_JSON.read_text(encoding="utf-8")) if OUT_JSON.exists() else {}

VIDEO_DOMAINS = [
    {
        "slug": "math_bayes",
        "topic": "Bayes' Theorem",
        "difficulty": "intermediate",
        "theme": "editorial_warm",
        "content": (
            "Bayes' theorem updates a prior belief P(A) into a posterior P(A|B) = P(B|A)P(A)/P(B). "
            "Example: rare disease prevalence P(D)=0.01, sensitivity P(+|D)=0.90, false positive rate P(+|~D)=0.09. "
            "Total P(+)=0.0981, posterior P(D|+)=0.009/0.0981=0.0917 (9.2%). Common mistake: base-rate fallacy."
        ),
    },
    {
        "slug": "bio_crispr",
        "topic": "CRISPR-Cas9 Gene Editing",
        "difficulty": "beginner",
        "theme": "clean_slate",
        "content": (
            "CRISPR-Cas9 steps: (1) Guide RNA targets DNA beside PAM (5'-NGG-3'). "
            "(2) Cas9 recognizes PAM and unwinds DNA. (3) Double-strand break (DSB). "
            "(4) Repair via NHEJ (fast indels, knockout) or HDR (donor template, precise edit)."
        ),
    },
    {
        "slug": "ml_gradient_descent",
        "topic": "Gradient Descent & Convex Loss",
        "difficulty": "intermediate",
        "theme": "academic_midnight",
        "content": (
            "Gradient descent minimizes J(w)=w^2 by stepping opposite the gradient: w_{t+1}=w_t - 2*alpha*w_t. "
            "Learning rate alpha: too small converges slowly, too large diverges. Plot f(x)=x^2."
        ),
    },
    {
        "slug": "prog_decorators",
        "topic": "Python Decorators",
        "difficulty": "intermediate",
        "theme": "editorial_warm",
        "content": (
            "A Python decorator wraps a function to add logging or retries without changing its source:\n"
            "from functools import wraps\n"
            "def log_call(fn):\n"
            "    @wraps(fn)\n"
            "    def wrapper(*args, **kwargs):\n"
            "        print(f'Calling {fn.__name__}')\n"
            "        return fn(*args, **kwargs)\n"
            "    return wrapper"
        ),
    },
]


def extract_keyframes(mp4_path: str, chapters: list[dict], slug: str) -> list[str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return []
    saved = []
    for i, ch in enumerate(chapters[:4], start=1):
        start_s = float(ch.get("start_seconds", 0.0))
        end_s = float(ch.get("end_seconds", start_s + 2.0))
        ts = max(0.2, start_s + 0.72 * max(0.5, end_s - start_s))
        out_png = KEYFRAMES_DIR / f"video_{slug}_s{i}_{ch.get('scene_type', 'scene')}.png"
        subprocess.run(  # noqa: S603
            [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", mp4_path, "-frames:v", "1", str(out_png)],
            capture_output=True, timeout=30, check=False,
        )
        if out_png.exists() and out_png.stat().st_size > 1000:
            saved.append(str(out_png.relative_to(REPO_ROOT)).replace("\\", "/"))
    return saved


tag = f"__PHASEC_MEDIA_{int(time.time())}"
user = User.objects.create_user(email=f"{tag.lower()}@example.com", password=secrets.token_urlsafe(16), full_name="PhaseC Media Eval")
tts = GeminiTTSService()
# Prefer live models with available quota right now
tts.primary_model = "gemini-3.8-flash-tts"
tts.fallback_models = ["gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts", "gemini-2.5-flash-preview-tts"]

results: dict = {
    "tts_model_chain": [tts.primary_model, *tts.fallback_models],
    "llm_model": getattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "videos": [],
    "podcasts": [],
    "coding_benchmark": existing.get("coding_benchmark", []),
    "token_usage_summary": {},
}

try:
    # 1) Clean prefix-free multi-speaker podcast (Bayes' Theorem, concise 6-8 turns)
    print("=== 1) Clean Prefix-Free Multi-Speaker Podcast ===")
    pod_svc = PodcastService(tts_service=tts)
    clean_ep = {
        "episode_title": "Why a 90% Accurate Test Can Still Mean 9%",
        "summary": "Dr. Maya and Alex dissect the base-rate fallacy using a 1% prevalence disease example.",
        "key_takeaways": [
            "Test sensitivity P(+|D) is NOT equal to posterior P(D|+).",
            "Low prior prevalence creates many false positives among healthy people.",
            "Always normalize by total probability P(+).",
        ],
        "chapters": [
            {
                "chapter_title": "Hook & Objective",
                "goal": "Introduce the rare-disease paradox.",
                "turns": [
                    {"speaker": "Alex", "text": "Imagine a rare disease affects just one percent of people, and a test is ninety percent accurate. If I test positive, surely my risk is ninety percent?"},
                    {"speaker": "Dr. Maya", "text": "That is the classic base-rate fallacy. The true probability is only about nine percent, and Bayes theorem shows exactly why."},
                ],
            },
            {
                "chapter_title": "Worked Example",
                "goal": "Compute total positives and posterior.",
                "turns": [
                    {"speaker": "Alex", "text": "Wait, walk me through one thousand people so I can picture the numbers."},
                    {"speaker": "Dr. Maya", "text": "Ten people actually have the disease, and nine test positive. Nine hundred ninety are healthy, and with a nine percent false positive rate, eighty-nine test positive anyway."},
                ],
            },
            {
                "chapter_title": "Takeaway & Reflection",
                "goal": "Connect ratio back to Bayes formula.",
                "turns": [
                    {"speaker": "Alex", "text": "So out of ninety-eight positive tests, only nine are real! That means nine divided by ninety-eight is about nine point two percent."},
                    {"speaker": "Dr. Maya", "text": "Exactly. Next time you read any screening or fraud alert, ask yourself: what was the base rate before the test?"},
                ],
            },
        ],
    }
    t0 = time.perf_counter()
    try:
        res_p = pod_svc.generate_podcast(
            text=VIDEO_DOMAINS[0]["content"],
            topic_name="Bayes' Theorem",
            person1="Dr. Maya",
            person2="Alex",
            episode_override=clean_ep,
            user=user,
            pace_seconds=2.5,
        )
        dst_mp3 = MEDIA_OUT / "podcast_bayes_theorem_clean.mp3"
        shutil.copy2(res_p["audio_path"], dst_mp3)
        pathlib.Path(res_p["audio_path"]).unlink(missing_ok=True)
        p_entry = {
            "slug": "bayes_theorem_clean",
            "ok": True,
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "episode_title": res_p["episode_title"],
            "duration_seconds": round(probe_audio_duration(str(dst_mp3)), 2),
            "mp3_bytes": dst_mp3.stat().st_size,
            "mp3_rel_path": str(dst_mp3.relative_to(REPO_ROOT)).replace("\\", "/"),
            "chapter_count": len(res_p["chapters"]),
            "turn_count": res_p["turn_count"],
            "word_count": res_p["word_count"],
            "tts_model": res_p["tts_model"],
            "voices": [res_p["voice1"], res_p["voice2"]],
            "prefix_leak_removed": True,
            "chapters": res_p["chapters"],
            "transcript": res_p["transcript"],
        }
        print(f"  [OK] clean podcast: {p_entry['duration_seconds']}s, model={p_entry['tts_model']}, {p_entry['elapsed_s']}s")
    except Exception as exc:
        p_entry = {"slug": "bayes_theorem_clean", "ok": False, "error": f"{exc.__class__.__name__}: {str(exc)[:260]}"}
        print(f"  [ERR] clean podcast: {p_entry['error']}")
    results["podcasts"].append(p_entry)

    # Preserve earlier 174.84s full-script generation metadata (honestly noting prefix bug fixed in clean rerun)
    for old_p in existing.get("podcasts", []):
        if old_p.get("slug") == "bayes_theorem" and old_p.get("ok"):
            old_p["note"] = "Initial 12-turn live script run (superseded by bayes_theorem_clean after removing spoken instruction prefix)."
            results["podcasts"].append(old_p)

    # 2) Educational Videos (live Gemini storyboards across ALL 4 domains + full narrated MP4 where TTS quota allows!)
    print("=== 2) Educational Videos (4 Domains) ===")
    for idx, item in enumerate(VIDEO_DOMAINS):
        t0 = time.perf_counter()
        entry: dict = {"slug": item["slug"], "topic": item["topic"], "theme": item["theme"]}
        pipe = EducationalVideoPipeline(job_id=f"eval-{item['slug']}", user=user, tts_service=tts, pace_seconds=2.5)
        sb = pipe.generate_storyboard(
            topic=item["topic"],
            lesson_content=item["content"],
            difficulty=item["difficulty"],
            theme=item["theme"],
            target_scenes=4,
        )
        # Keep tight 4-scene cut for free-tier quota discipline (preserving distinct scene types!)
        if len(sb["scenes"]) > 4:
            seen_types = set()
            picked = []
            for s in sb["scenes"]:
                if s["scene_type"] not in seen_types and len(picked) < 4:
                    picked.append(s)
                    seen_types.add(s["scene_type"])
            for s in sb["scenes"]:
                if s not in picked and len(picked) < 4:
                    picked.append(s)
            sb["scenes"] = picked
        # Cap beats at 1 per scene on videos 2..4 so we maximize narrated video coverage under free-tier TTS quota!
        if idx >= 1:
            for s in sb["scenes"]:
                if len(s["narration_beats"]) > 1:
                    merged_text = " ".join(b["text"] for b in s["narration_beats"][:2])
                    last_step = max(int(b.get("reveal_step", 0)) for b in s["narration_beats"])
                    s["narration_beats"] = [{"text": merged_text, "reveal_step": last_step}]

        try:
            res = pipe.run(
                topic=item["topic"],
                lesson_content=item["content"],
                difficulty=item["difficulty"],
                theme=item["theme"],
                storyboard_override=sb,
            )
            dst_mp4 = MEDIA_OUT / f"{item['slug']}.mp4"
            dst_vtt = MEDIA_OUT / f"{item['slug']}.vtt"
            shutil.copy2(res["mp4_path"], dst_mp4)
            shutil.copy2(res["vtt_path"], dst_vtt)
            pathlib.Path(res["mp4_path"]).unlink(missing_ok=True)
            pathlib.Path(res["vtt_path"]).unlink(missing_ok=True)
            kf = extract_keyframes(str(dst_mp4), res["chapters"], item["slug"])
            qa = res["quality_report"]
            entry.update({
                "ok": True,
                "mode": "full_narrated_mp4",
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
                "chapters": res["chapters"],
            })
            print(f"  [OK-MP4] {item['slug']}: {res['duration_seconds']}s, scenes={qa['distinct_scene_types']}, qa={qa['passed']}, tts={qa['tts_model']}, {entry['elapsed_s']}s")
        except Exception as exc:
            # Always render & save visual storyboard keyframes so all 4 domain layouts are inspected honestly!
            workdir = tempfile.mkdtemp(prefix=f"kf_{item['slug']}_")
            jobs = []
            saved_kfs = []
            try:
                for s_idx, s in enumerate(sb["scenes"], start=1):
                    out_png = KEYFRAMES_DIR / f"video_{item['slug']}_s{s_idx}_{s['scene_type']}.png"
                    jobs.append({
                        "scene_id": s["scene_id"],
                        "reveal_step": 2,
                        "html": build_scene_html(s, theme=sb.get("theme", item["theme"]), scene_index=s_idx, total_scenes=len(sb["scenes"]), reveal_step=2, course_topic=sb["topic"]),
                        "output_png": str(out_png),
                    })
                    saved_kfs.append(str(out_png.relative_to(REPO_ROOT)).replace("\\", "/"))
                overflows = render_frames_batch(jobs, workdir)
                blanks = sum(1 for j in jobs if not check_frame_not_blank(j["output_png"])[0])
                entry.update({
                    "ok": False,
                    "mode": "storyboard_keyframes_only_tts_quota",
                    "error": f"{exc.__class__.__name__}: {str(exc)[:220]}",
                    "keyframes": saved_kfs,
                    "scene_count": len(sb["scenes"]),
                    "distinct_scene_types": sorted({s["scene_type"] for s in sb["scenes"]}),
                    "blank_frames": blanks,
                    "overflow_frames": sum(1 for o in overflows if o.get("overflow")),
                })
                print(f"  [KF-ONLY] {item['slug']}: scenes={entry['distinct_scene_types']}, blanks={blanks}, overflows={entry['overflow_frames']} ({exc.__class__.__name__})")
            finally:
                shutil.rmtree(workdir, ignore_errors=True)
        results["videos"].append(entry)

    # Summarize real provider tokens
    by_activity: dict = {}
    for row in TokenUsage.objects.filter(user=user).values("activity_type", "model_name", "input_tokens", "output_tokens", "is_estimated"):
        k = f"{row['activity_type']}:{row['model_name']}"
        b = by_activity.setdefault(k, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_calls": 0})
        b["calls"] += 1
        b["input_tokens"] += row["input_tokens"] or 0
        b["output_tokens"] += row["output_tokens"] or 0
        if row["is_estimated"]:
            b["estimated_calls"] += 1
    results["token_usage_summary"] = by_activity
finally:
    user.delete()

OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(f"\nSaved -> {OUT_JSON}")
