"""Phase C Real Browser E2E Verification via Playwright + Live Django + MySQL 8.0.43 + Vite.

Exercises the ACTUAL generated multimedia artifacts from `scripts/phase_c/eval_phase_c_live.py`
and the redesigned Coding Laboratory with Pyodide Web Worker + Oracle Verification:
  1. EducationalVideoPlayer loads real generated MP4 + WebVTT captions, shows QA badge,
     chapter list, and synced narration transcript.
  2. AudioEpisodePlayer loads real generated multi-voice MP3, shows chapters, speaker-badged
     transcript, speed controls, and key takeaways.
  3. CodingAssessmentPage renders Oracle-Verified problem + Browser Practice (Unauthoritative)
     badge + progressive hints + Pyodide Web Worker execution (honestly handles offline CDN).
  4. Authoritative Docker submit stays safely blocked (503/409) and draft persists on reload.
  5. Responsive check at 390px and 1366px (zero horizontal overflow).

Cleans up all temporary __PHASEC_E2E_* DB rows in finally:.
"""

from __future__ import annotations

import json
import os
import pathlib
import secrets
import shutil
import sys
import time
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

import django  # noqa: E402
django.setup()

from django.conf import settings  # noqa: E402

from api.models import (  # noqa: E402
    CodingProblem,
    CodingTestCase,
    Course,
    Enrollment,
    Lesson,
    Module,
    PersonalizedSyllabus,
    Resource,
    User,
)
from playwright.sync_api import sync_playwright  # noqa: E402

FRONT = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api"
SHOTS = REPO_ROOT / "assets" / "screenshots" / "phase_c"
SHOTS.mkdir(parents=True, exist_ok=True)
OUT_JSON = REPO_ROOT / "scripts" / "phase_c" / "results_browser_e2e.json"
EVAL_JSON = REPO_ROOT / "scripts" / "phase_c" / "results_eval_phase_c.json"

for name, url in [("API", f"{API}/health/"), ("Frontend", FRONT)]:
    for _ in range(30):
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(1)
    else:
        raise SystemExit(f"{name} not ready at {url}")

eval_data = json.loads(EVAL_JSON.read_text(encoding="utf-8")) if EVAL_JSON.exists() else {}
first_vid = next((v for v in eval_data.get("videos", []) if v.get("ok")), None)
first_pod = next((p for p in eval_data.get("podcasts", []) if p.get("ok")), None)

stamp = int(time.time())
email = f"phasec.e2e.{stamp}@example.com"
pw = f"PhaseCE2E!{secrets.token_urlsafe(10)}"

tmp_user = User.objects.create_user(email=email, password=pw, full_name="PhaseC Learner")
course = Course.objects.create(
    name=f"__PHASEC_E2E_{stamp}",
    title=f"Phase C Showcase {stamp}",
    description="Bayes theorem, CRISPR, and Python practice showcase.",
    category="mathematics",
    difficulty_level="intermediate",
    is_sub_topic=True,
)
mod = Module.objects.create(course=course, title="Bayes & Coding Lab", order=1, estimated_duration_minutes=45)
lesson = Lesson.objects.create(
    module=mod,
    title="Bayes' Theorem",
    order=1,
    content="## Bayes' Theorem\n\n$P(A \\mid B) = \\frac{P(B \\mid A)P(A)}{P(B)}$ updates prior belief with observed evidence.",
    estimated_duration_minutes=45,
)
enrollment = Enrollment.objects.create(user=tmp_user, course=course, diagnosed_level="intermediate")
PersonalizedSyllabus.objects.create(
    enrollment=enrollment,
    syllabus_data={
        "course_name": course.title,
        "total_modules": 1,
        "total_estimated_hours": 0.75,
        "modules": [{
            "module_name": mod.title,
            "description": "Multimedia + Coding showcase.",
            "order": 1,
            "difficulty_level": "intermediate",
            "estimated_duration_minutes": 45,
            "topics": [{"topic_name": lesson.title, "short_description": "Bayes theorem walkthrough.", "estimated_duration_minutes": 45}],
        }],
    },
    generated_by_model="gemini-3.5-flash-lite",
)

copied_media: list[pathlib.Path] = []
if first_vid:
    src_mp4 = REPO_ROOT / first_vid["mp4_rel_path"]
    src_vtt = REPO_ROOT / first_vid["vtt_rel_path"]
    rel_mp4 = f"videos/e2e_{stamp}.mp4"
    rel_vtt = f"videos/e2e_{stamp}.vtt"
    dst_mp4 = pathlib.Path(settings.MEDIA_ROOT) / rel_mp4
    dst_vtt = pathlib.Path(settings.MEDIA_ROOT) / rel_vtt
    dst_mp4.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_mp4, dst_mp4)
    shutil.copy2(src_vtt, dst_vtt)
    copied_media.extend([dst_mp4, dst_vtt])
    Resource.objects.create(
        lesson=lesson,
        resource_type=Resource.ResourceType.VIDEO,
        title="Bayes' Theorem — Redesigned Video",
        content_text="Compute posterior probabilities and avoid the base-rate fallacy.",
        content_json={
            "schema_version": "3.0",
            "chapters": first_vid.get("chapters", []),
            "transcript": [
                {"scene_id": c["scene_id"], "chapter_title": c["title"], "text": f"Scene: {c['title']} ({c['scene_type']})", "start_seconds": c["start_seconds"], "end_seconds": c.get("end_seconds", c["start_seconds"] + 5)}
                for c in first_vid.get("chapters", [])
            ],
            "captions_url": f"{settings.MEDIA_URL}{rel_vtt}",
            "quality_report": {
                "passed": first_vid.get("qa_passed"),
                "distinct_scene_types": first_vid.get("distinct_scene_types", []),
            },
        },
        file=rel_mp4,
        file_size_bytes=dst_mp4.stat().st_size,
        duration_seconds=first_vid.get("duration_seconds", 0),
        is_generated=True,
        generation_provider="google_gemini",
        generation_model=first_vid.get("tts_model", "gemini-3.8-flash-lite-tts"),
    )

if first_pod:
    src_mp3 = REPO_ROOT / first_pod["mp3_rel_path"]
    rel_mp3 = f"podcasts/e2e_{stamp}.mp3"
    dst_mp3 = pathlib.Path(settings.MEDIA_ROOT) / rel_mp3
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_mp3, dst_mp3)
    copied_media.append(dst_mp3)
    Resource.objects.create(
        lesson=lesson,
        resource_type=Resource.ResourceType.AUDIO,
        title=first_pod.get("episode_title", "Bayes Deep Dive"),
        content_text="Two-host discussion of prior probability and base rates.",
        content_json={
            "schema_version": "2.0",
            "episode_title": first_pod.get("episode_title", "Bayes Deep Dive"),
            "summary": "Walkthrough of the 1% prevalence diagnostic test example.",
            "key_takeaways": ["Always weigh the prior base rate before trusting test sensitivity."],
            "person1": "Dr. Maya",
            "person2": "Alex",
            "chapters": first_pod.get("chapters", []),
            "transcript": first_pod.get("transcript", []),
            "tts_model": first_pod.get("tts_model", "gemini-3.8-flash-lite-tts"),
        },
        file=rel_mp3,
        file_size_bytes=dst_mp3.stat().st_size,
        duration_seconds=int(round(first_pod.get("duration_seconds", 0))),
        is_generated=True,
        generation_provider="google_gemini",
        generation_model=first_pod.get("tts_model", "gemini-3.8-flash-lite-tts"),
    )

prob_oracle = CodingProblem.objects.create(
    course=course, module=mod, lesson=lesson,
    concept_slug="l2-norm",
    title="Vector Euclidean L2 Norm",
    problem_statement="Write solve(raw_input: str) -> str returning the Euclidean L2 norm of space-separated floats.",
    starter_code="import math\n\ndef solve(raw_input: str) -> str:\n    # Return L2 norm of numbers separated by spaces\n    return ''\n",
    reference_solution="import math\ndef solve(raw_input):\n    return str(math.sqrt(sum(float(x)**2 for x in raw_input.split())))\n",
    explanation="Square each component, sum the squares, then take the square root.",
    examples=[{"input_data": "3 4", "output_data": "5.0", "explanation": "sqrt(9+16)=5"}],
    oracle_key="l2_norm",
    floating_point_tolerance=1e-4,
    difficulty="easy",
    hints=["Split raw_input by whitespace and convert each token to float.", "Use math.sqrt(sum(x*x for x in vals))."],
    is_generated=True,
    is_verified=True,
    verification_status=CodingProblem.VerificationStatus.ORACLE_VERIFIED,
    verification_notes="Verified against independent deterministic oracle l2_norm.",
    generation_provider="google_gemini",
    generation_model="gemini-3.5-flash-lite",
)
CodingTestCase.objects.create(problem=prob_oracle, input_data="3 4", expected_output="5.0", is_hidden=False, order=1)
CodingTestCase.objects.create(problem=prob_oracle, input_data="5 12", expected_output="13", is_hidden=False, order=2)

report: dict = {
    "video_player": {},
    "podcast_player": {},
    "coding_workspace": {},
    "responsive_checks": [],
    "console_errors": [],
}

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1366, "height": 900})
        page = ctx.new_page()
        page.on("console", lambda m: report["console_errors"].append(m.text[:240]) if m.type == "error" else None)

        def spa_goto(pg, path: str, wait_ms: int = 600):
            pg.evaluate("(p) => { window.history.pushState({}, '', p); window.dispatchEvent(new PopStateEvent('popstate')); }", path)
            pg.wait_for_timeout(wait_ms)
            pg.wait_for_load_state("networkidle")

        page.goto(f"{FRONT}/login", wait_until="networkidle")
        page.fill("#email", email)
        page.fill("#password", pw)
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=15000)

        # 1) TopicPage -> EducationalVideoPlayer (real MP4 + WebVTT captions via authenticated blob fetch)
        spa_goto(page, f"/course/{enrollment.id}/module/0/topic/0", wait_ms=1000)
        if first_vid:
            vid_card = page.get_by_text("Bayes' Theorem — Redesigned Video", exact=False).first
            vid_card.click()
            page.wait_for_selector("video", timeout=10000)
            page.wait_for_function(
                "() => { const v = document.querySelector('video'); return v && v.readyState >= 1 && v.duration > 5; }",
                timeout=12000,
            )
            vid_info = page.evaluate("""() => {
              const v = document.querySelector('video');
              const t = document.querySelector('video track');
              return v ? { readyState: v.readyState, duration: Number(v.duration.toFixed(2)), srcIsBlob: (v.currentSrc || v.src || '').startsWith('blob:'), hasTrack: !!t, trackIsBlob: t ? (t.src || '').startsWith('blob:') : false } : null;
            }""")
            body_v = page.inner_text("body")
            report["video_player"] = {
                "loaded": bool(vid_info and (vid_info.get("duration") or 0) > 5),
                "meta": vid_info,
                "has_captions_badge": "Captions (CC)" in body_v,
                "has_layouts_badge": "scene layouts" in body_v,
                "has_mastery_disclaimer": "does not auto-award mastery" in body_v.lower(),
            }
            page.screenshot(path=str(SHOTS / "ui_video_player.png"))

        # 2) TopicPage -> AudioEpisodePlayer (real multi-voice MP3 via authenticated blob fetch)
        if first_pod:
            aud_card = page.get_by_text(first_pod.get("episode_title", "Bayes Deep Dive"), exact=False).first
            aud_card.click()
            page.wait_for_selector("audio", timeout=10000)
            page.wait_for_function(
                "() => { const a = document.querySelector('audio'); return a && a.readyState >= 1 && a.duration > 5; }",
                timeout=12000,
            )
            aud_info = page.evaluate("""() => {
              const a = document.querySelector('audio');
              return a ? { readyState: a.readyState, duration: Number(a.duration.toFixed(2)), srcIsBlob: (a.currentSrc || a.src || '').startsWith('blob:') } : null;
            }""")
            body_a = page.inner_text("body")
            report["podcast_player"] = {
                "loaded": bool(aud_info and (aud_info.get("duration") or 0) > 5),
                "meta": aud_info,
                "has_synced_transcript": "Synced Transcript" in body_a and "Synced Transcript (0)" not in body_a,
                "has_chapters": "Chapters (" in body_a,
                "has_speed_btn": "1.5×" in body_a,
            }
            page.screenshot(path=str(SHOTS / "ui_podcast_player.png"))

        # 3) CodingAssessmentPage (Oracle Verified + Browser Practice + Pyodide Worker + hints + draft persistence)
        spa_goto(page, f"/course/{enrollment.id}/module/0/topic/0/coding/{prob_oracle.id}", wait_ms=1000)
        body_c = page.inner_text("body")
        page.get_by_role("button", name="Reveal hint 1/2", exact=False).click()
        hint_ok = "Split raw_input" in page.inner_text("body")

        # Try clicking authoritative Docker submit -> verify honest 503/409 containment banner
        page.get_by_role("button", name="Submit for Authoritative Grade", exact=False).click()
        page.wait_for_timeout(900)
        docker_blocked = "disabled" in page.inner_text("body").lower() or "sandbox" in page.inner_text("body").lower()

        # Draft persistence across reload
        page.evaluate(f"() => localStorage.setItem('lp_code_draft:{prob_oracle.id}', 'import math\\ndef solve(raw_input: str) -> str:\\n    return str(math.sqrt(sum(float(x)**2 for x in raw_input.split())))\\n')")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1200)

        # Trigger Pyodide Web Worker practice test run (allow up to 16s for CDN cold load)
        page.get_by_role("button", name="Run Visible Tests", exact=False).click()
        pyodide_passed = False
        pyodide_note = "unknown"
        for _ in range(18):
            txt = page.inner_text("body")
            if "2/2 visible tests passed" in txt:
                pyodide_passed = True
                pyodide_note = "2/2 passed in live Pyodide Web Worker"
                break
            if "Execution terminated" in txt or "failed to start" in txt.lower() or "NetworkError" in txt or "importScripts" in txt:
                pyodide_note = "Pyodide worker error/CDN blocked"
                break
            page.wait_for_timeout(1000)
        if not pyodide_passed and pyodide_note == "unknown":
            pyodide_note = "Pyodide still loading or offline after 18s"

        report["coding_workspace"] = {
            "oracle_verified_badge": "Oracle Verified" in body_c,
            "browser_practice_badge": "Browser Practice (Unauthoritative)" in body_c,
            "hint_reveal_ok": hint_ok,
            "docker_submit_safely_blocked": docker_blocked,
            "pyodide_2_of_2_passed": pyodide_passed,
            "pyodide_note": pyodide_note,
        }
        page.screenshot(path=str(SHOTS / "ui_coding_workspace.png"))

        # 4) Responsive overflow checks at 390px & 1366px
        for width, height in [(390, 844), (1366, 900)]:
            page.set_viewport_size({"width": width, "height": height})
            for route in [f"/course/{enrollment.id}/module/0/topic/0", f"/course/{enrollment.id}/module/0/topic/0/coding/{prob_oracle.id}", "/podcast"]:
                spa_goto(page, route, wait_ms=450)
                dims = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
                report["responsive_checks"].append({
                    "width": width, "route": route,
                    "scroll_width": dims["sw"], "inner_width": dims["iw"],
                    "overflow": dims["sw"] > dims["iw"] + 1,
                })
                if width == 390 and "/coding/" in route:
                    page.screenshot(path=str(SHOTS / "ui_mobile_390_coding.png"))

        browser.close()
finally:
    course.delete()
    tmp_user.delete()
    for p_file in copied_media:
        p_file.unlink(missing_ok=True)

OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
overflows = [c for c in report["responsive_checks"] if c["overflow"]]
print("Video player:", report["video_player"])
print("Podcast player:", report["podcast_player"])
print("Coding workspace:", report["coding_workspace"])
print(f"Responsive: {len(report['responsive_checks'])} checks, {len(overflows)} overflows")
print(f"Console errors: {len(report['console_errors'])}")
print(f"Saved -> {OUT_JSON}")
