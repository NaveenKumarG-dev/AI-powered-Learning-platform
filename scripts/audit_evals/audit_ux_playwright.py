"""UX, Visual Design, Responsive Mobile (390px), Legacy Route & MindMap rAF Audit Script.

Does NOT modify application code. Launches headless Chromium against running local dev servers,
captures real screenshots for the Product Quality & Architecture Audit, and measures concrete UX metrics.
"""

import json
import os
import pathlib
import secrets
import sys
import time
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from api.models import User  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FRONT = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api"
SHOTS = REPO_ROOT / "assets" / "audit-screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)
OUT_JSON = REPO_ROOT / "scripts" / "audit_evals" / "results_ux_audit.json"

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

# Temporary learner for non-destructive UX screenshots
email = f"ux.audit.{int(time.time())}@example.com"
pw = f"UxAudit!{secrets.token_urlsafe(10)}"
tmp_user = User.objects.create_user(email=email, password=pw, full_name="UX Auditor")
ADA_EMAIL = os.environ.get("AUDIT_ADA_EMAIL", "ada.e2e.1798792792@example.com")
ADA_PW = os.environ.get("AUDIT_ADA_PW", "")
ada_exists = bool(ADA_PW) and User.objects.filter(email=ADA_EMAIL).exists()

report = {"desktop_checks": [], "mobile_checks": [], "console_warnings_and_errors": [], "mindmap_raf_probe": {}}

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ---- Desktop (1366x860) ----
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        page = ctx.new_page()
        page.on("console", lambda m: report["console_warnings_and_errors"].append({"type": m.type, "text": m.text[:220]}) if m.type in ("error", "warning") else None)

        page.goto(f"{FRONT}/login", wait_until="networkidle")
        page.fill("#email", email)
        page.fill("#password", pw)
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=15000)
        page.wait_for_load_state("networkidle")

        for route, fname, label in [
            ("/progress", "progress_empty_metrics.png", "ProgressPage (streak/hours/achievements)"),
            ("/course-entry", "legacy_course_entry.png", "Legacy fake /course-entry"),
            ("/assessment", "legacy_fake_assessment.png", "Legacy hardcoded DSA /assessment"),
            ("/final-quiz", "legacy_fake_final_quiz.png", "Legacy hardcoded DSA /final-quiz"),
            ("/podcast", "standalone_podcast_page.png", "Standalone /podcast duplicate page"),
            ("/courses/popular", "popular_courses_desktop.png", "PopularCoursesPage"),
            ("/courses/6", "course_details_page.png", "CourseDetailsPage"),
        ]:
            page.goto(f"{FRONT}{route}", wait_until="networkidle")
            page.wait_for_timeout(700)
            overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1")
            h1 = page.locator("h1").first.inner_text() if page.locator("h1").count() > 0 else ""
            report["desktop_checks"].append({"route": route, "label": label, "h1": h1[:80], "horizontal_overflow": overflow})
            page.screenshot(path=str(SHOTS / fname), full_page=False)

        # ---- Check Ada's existing enrolled course #2 for MindMap rAF & Course overview ----
        if ada_exists:
            ctx2 = browser.new_context(viewport={"width": 1366, "height": 860})
            p2 = ctx2.new_page()
            p2.goto(f"{FRONT}/login", wait_until="networkidle")
            p2.fill("#email", ADA_EMAIL)
            p2.fill("#password", ADA_PW)
            p2.click('button[type="submit"]')
            p2.wait_for_url("**/dashboard", timeout=15000)
            p2.wait_for_load_state("networkidle")
            p2.goto(f"{FRONT}/progress", wait_until="networkidle")
            p2.wait_for_timeout(900)
            p2.screenshot(path=str(SHOTS / "progress_enrolled_learner.png"), full_page=False)
            p2.goto(f"{FRONT}/course/2", wait_until="networkidle")
            p2.wait_for_timeout(1200)
            p2.screenshot(path=str(SHOTS / "course_overview_audit.png"), full_page=False)
            # Trigger Course Mind Map only if not generated yet, then measure Mutation/render pressure & screenshot
            if p2.locator('button:has-text("Generate Course Mind Map")').count() > 0:
                p2.click('button:has-text("Generate Course Mind Map")')
                p2.wait_for_timeout(7000)
                p2.screenshot(path=str(SHOTS / "mindmap_viewer_clash.png"), full_page=False)
            # Instrument SVG path attribute changes over 1.2s to verify continuous rAF tick loop!
            raf_info = p2.evaluate("""() => new Promise(resolve => {
                let muts = 0;
                let rafs = 0;
                const obs = new MutationObserver(() => { muts++; });
                obs.observe(document.body, { subtree: true, childList: true, attributes: true });
                const start = performance.now();
                function step() {
                    rafs++;
                    if (performance.now() - start >= 1200) {
                        obs.disconnect();
                        resolve({ mutations_in_1200ms: muts, raf_callbacks_in_1200ms: rafs });
                        return;
                    }
                    requestAnimationFrame(step);
                }
                requestAnimationFrame(step);
            })""")
            report["mindmap_raf_probe"] = raf_info
            ctx2.close()

        # ---- Mobile Viewport (390x844) responsiveness check ----
        mctx = browser.new_context(viewport={"width": 390, "height": 844})
        mp = mctx.new_page()
        mp.goto(f"{FRONT}/login", wait_until="networkidle")
        mp.fill("#email", email)
        mp.fill("#password", pw)
        mp.click('button[type="submit"]')
        mp.wait_for_url("**/dashboard", timeout=15000)
        mp.wait_for_load_state("networkidle")

        for route, fname in [
            ("/dashboard", "mobile_dashboard_390.png"),
            ("/courses/popular", "mobile_popular_390.png"),
            ("/settings", "mobile_settings_390.png"),
        ]:
            mp.goto(f"{FRONT}{route}", wait_until="networkidle")
            mp.wait_for_timeout(700)
            metrics = mp.evaluate("() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth, overflow: document.documentElement.scrollWidth > window.innerWidth + 1 })")
            report["mobile_checks"].append({"route": route, **metrics})
            mp.screenshot(path=str(SHOTS / fname), full_page=False)

        mctx.close()
        ctx.close()
        browser.close()
finally:
    tmp_user.delete()

# Deduplicate console warnings/errors count
seen = {}
for item in report["console_warnings_and_errors"]:
    k = f"{item['type']}: {item['text'][:90]}"
    seen[k] = seen.get(k, 0) + 1
report["console_summary"] = seen
report["console_warnings_and_errors"] = report["console_warnings_and_errors"][:25]

with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)
print("UX_AUDIT_SAVED:", OUT_JSON)
print("MOBILE_CHECKS:", json.dumps(report["mobile_checks"]))
print("MINDMAP_RAF_PROBE:", json.dumps(report["mindmap_raf_probe"]))
print("DESKTOP_OVERFLOWS:", [c["route"] for c in report["desktop_checks"] if c["horizontal_overflow"]])
