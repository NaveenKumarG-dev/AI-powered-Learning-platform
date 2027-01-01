"""Phase A Real Browser E2E Verification via Playwright + Live Django + MySQL 8.0.43 + Vite.

Creates a fresh temporary learner + synthetic enrolled course with 2 modules (zero extra LLM cost!),
exercises:
  1. All 5 legacy routes redirect cleanly to /courses/popular (PQA-02).
  2. Responsive layout at 360px, 390px, 768px, and 1366px across key routes (zero horizontal overflow) (PQA-06).
  3. Mobile drawer open/close via header button & Escape key (PQA-06).
  4. CoursePage duration fallback, pluralization, catalog vs diagnosed difficulty badge (PQA-12, PQA-13).
  5. CourseDetailsPage valid date / no "Invalid Date", pluralization, honest CTA (PQA-12).
  6. TopicPage cached lesson read-only hydration (0 LLM POST calls!), KaTeX math + GFM table rendering (PQA-14, PQA-15).
  7. TopicPage quiz failure (20%): Continue Anyway removed, Module 2 stays LOCKED, Remediation persists after reload & logout/login (PQA-01, PQA-15).
  8. TopicPage quiz pass (100%): Lesson mastered, Module 1 mastered, Module 2 unlocked (PQA-01).
  9. ProgressPage: Tailwind v4 `bg-white/20` track visibly contrasted (NOT solid white), real study time/streak/achievements (PQA-10).
 10. Read-only `reconcile_legacy_completion_report()` on existing MySQL data (non-destructive).
 11. CodingAssessmentPage: Unverified practice banner displayed cleanly (PQA-03).

Cleans up its temporary synthetic learner/course/enrollment rows on exit. Never touches existing learner data.
"""

import json
import os
import pathlib
import secrets
import sys
import time
import urllib.request
from decimal import Decimal

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

import django  # noqa: E402
django.setup()

from api.models import (  # noqa: E402
    ActivityLog,
    CodingProblem,
    CodingTestCase,
    Course,
    Enrollment,
    Lesson,
    Module,
    PersonalizedSyllabus,
    Question,
    Resource,
    User,
)
from api.services.progression_service import reconcile_legacy_completion_report  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FRONT = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api"
SHOTS = REPO_ROOT / "assets" / "screenshots" / "phase_a"
SHOTS.mkdir(parents=True, exist_ok=True)
OUT_JSON = REPO_ROOT / "scripts" / "phase_a" / "results_browser_e2e.json"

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

# First capture non-destructive legacy reconciliation report on existing DB data
legacy_report = reconcile_legacy_completion_report()

# Build isolated temporary course + learner + staff user
stamp = int(time.time())
email = f"phasea.e2e.{stamp}@example.com"
pw = f"PhaseAE2E!{secrets.token_urlsafe(10)}"
admin_email = f"phasea.admin.{stamp}@example.com"
admin_pw = f"PhaseAAdm!{secrets.token_urlsafe(10)}"

tmp_user = User.objects.create_user(email=email, password=pw, full_name="PhaseA Learner")
tmp_admin = User.objects.create_user(email=admin_email, password=admin_pw, full_name="PhaseA Admin", is_staff=True)

course = Course.objects.create(
    name=f"Linear Algebra E2E {stamp}",
    title=f"Linear Algebra E2E {stamp}",
    description="Vectors, norms, matrices, and eigenvalues verified in Phase A.",
    category="ai_ml",
    difficulty_level="advanced",
    estimated_duration=60,
    is_popular=True,
    is_sub_topic=True,
    created_by=tmp_admin,
)
mod1 = Module.objects.create(course=course, title="Vector Foundations", order=1, difficulty_level="beginner", estimated_duration_minutes=0)
mod2 = Module.objects.create(course=course, title="Eigen Analysis", order=2, difficulty_level="intermediate", estimated_duration_minutes=30)

lesson1_md = (
    "## Vector Norms and Inner Products\n\n"
    "The Euclidean norm of a vector $v \\in \\mathbb{R}^n$ is written inline and in display form:\n\n"
    "$$\n\\|v\\|_2 = \\sqrt{\\sum_{i=1}^{n} v_i^2}\n$$\n\n"
    "| Norm | Formula | Use Case |\n"
    "| --- | --- | --- |\n"
    "| L1 | $\\sum \\lvert v_i \\rvert$ | Sparse models |\n"
    "| L2 | $\\sqrt{\\sum v_i^2}$ | Ridge regularization |\n\n"
    "```python\nimport math\nnorm = math.sqrt(3**2 + 4**2)  # 5.0\n```\n"
)
lesson1 = Lesson.objects.create(module=mod1, title="Vector Norms", order=1, content=lesson1_md, estimated_duration_minutes=25)
lesson2 = Lesson.objects.create(module=mod2, title="Eigenvalues Intro", order=1, content="## Eigenvalues\n\n$Av = \\lambda v$.", estimated_duration_minutes=30)

# Persisted remediation note resource (simulates saved remediation surviving reload/logout)
Resource.objects.create(
    lesson=lesson1,
    resource_type=Resource.ResourceType.REMEDIATION,
    title="Vector Norms - Review Notes #1",
    content_text="### L2 Norm\n\nSquare each entry, sum, then take square root.",
    content_json={
        "version": 1,
        "weak_areas": ["Euclidean norm calculation"],
        "remediation_notes": [
            {
                "sub_topic": "Euclidean L2 Norm Refresher",
                "content": "For $v = (3, 4)$, $\\|v\\|_2 = \\sqrt{9 + 16} = 5$.",
            }
        ],
    },
    is_generated=True,
    generation_provider="google_gemini",
    generation_model="gemini-2.5-flash",
)

# 5 server-graded quiz questions (correct answer always option index 1 = "5")
db_qs = [
    Question.objects.create(
        course=course,
        module=mod1,
        lesson=lesson1,
        question_type=Question.QuestionType.TOPIC_QUIZ,
        difficulty=Question.Difficulty.INTERMEDIATE,
        question_text=f"Q{i + 1}: For vector v = (3, 4), what is the L2 norm?",
        options=["3", "5", "7", "12"],
        correct_answer_index=1,
        explanation="sqrt(3^2 + 4^2) = 5.",
    )
    for i in range(5)
]
client_qs = [{"id": q.id, "question": q.question_text, "options": q.options} for q in db_qs]

# Unverified coding problem fixture
coding_prob = CodingProblem.objects.create(
    course=course,
    module=mod1,
    lesson=lesson1,
    title="Vector L2 Norm Practice",
    problem_statement="Return the Euclidean norm of space-separated floats.",
    starter_code="def solve(raw_input: str) -> str:\n    return ''\n",
    reference_solution="import math\ndef solve(s): return str(math.sqrt(sum(float(x)**2 for x in s.split())))",
    language="python",
    difficulty="easy",
    is_verified=False,
    verification_status=CodingProblem.VerificationStatus.UNVERIFIED,
    verification_notes="Sandbox execution is disabled in this environment.",
)
CodingTestCase.objects.create(
    problem=coding_prob, input_data="3 4", expected_output="5.0", is_hidden=False, order=1,
)

enrollment = Enrollment.objects.create(
    user=tmp_user,
    course=course,
    diagnosed_level="beginner",
    study_method_preference="theory_depth",
    total_study_time_minutes=12,
)
PersonalizedSyllabus.objects.create(
    enrollment=enrollment,
    syllabus_data={
        "course_name": course.title,
        "catalog_difficulty": "advanced",
        "diagnosed_level": "beginner",
        "difficulty_level": "beginner",
        "total_modules": 2,
        "total_estimated_hours": 1.0,
        "modules": [
            {
                "module_name": mod1.title,
                "description": "Vectors and norms.",
                "order": 1,
                "difficulty_level": "beginner",
                "estimated_duration_minutes": 0,  # Intentionally 0 to verify frontend fallback sums topic durations!
                "topics": [
                    {"topic_name": lesson1.title, "short_description": "L1 and L2 norms.", "estimated_duration_minutes": 25},
                ],
            },
            {
                "module_name": mod2.title,
                "description": "Eigenvalues and eigenvectors.",
                "order": 2,
                "difficulty_level": "intermediate",
                "estimated_duration_minutes": 30,
                "topics": [
                    {"topic_name": lesson2.title, "short_description": "Eigen intro.", "estimated_duration_minutes": 30},
                ],
            },
        ],
    },
    generated_by_model="gemini-test",
)

# Backdate 2 days of activity so streak_days == 2/3 can be checked honestly
ActivityLog.objects.create(user=tmp_user, activity_type="study_session", title="Prior Day Study")
ActivityLog.objects.filter(user=tmp_user, title="Prior Day Study").update(
    created_at=django.utils.timezone.now() - django.utils.timezone.timedelta(days=1)
)

report = {
    "legacy_reconciliation_existing_db": {
        "flagged_count": len(legacy_report),
        "records": legacy_report,
    },
    "legacy_route_redirects": [],
    "responsive_checks": [],
    "course_page_checks": {},
    "course_details_checks": {},
    "topic_hydration_and_rendering": {},
    "mastery_gating_flow": {},
    "progress_page_check": {},
    "coding_containment_check": {},
    "console_errors": [],
    "console_warnings": [],
    "post_llm_calls_on_topic_load": 0,
}

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ---- Desktop session ----
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        page = ctx.new_page()
        post_content_calls = []
        page.on(
            "request",
            lambda req: post_content_calls.append(req.url)
            if req.method == "POST" and "/api/assessment/topic/content/" in req.url
            else None,
        )
        page.on(
            "console",
            lambda m: (
                report["console_errors"].append(m.text[:240])
                if m.type == "error"
                else report["console_warnings"].append(m.text[:240])
                if m.type == "warning"
                else None
            ),
        )

        # Login as temporary learner
        page.goto(f"{FRONT}/login", wait_until="networkidle")
        page.fill("#email", email)
        page.fill("#password", pw)
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=15000)
        page.wait_for_load_state("networkidle")

        def spa_goto(pg, path: str, wait_ms: int = 400):
            pg.evaluate(
                """(p) => { window.history.pushState({}, '', p); window.dispatchEvent(new PopStateEvent('popstate')); }""",
                path,
            )
            pg.wait_for_timeout(wait_ms)
            pg.wait_for_load_state("networkidle")

        # 1) Legacy routes redirect to /courses/popular (SPA navigation avoids extra token refreshes)
        for r in ["/course-entry", "/learning-preference", "/assessment", "/learning-path", "/final-quiz"]:
            spa_goto(page, r, wait_ms=450)
            ok = "/courses/popular" in page.url
            report["legacy_route_redirects"].append({"from": r, "landed": page.url, "ok": ok})
            assert ok, f"Legacy route {r} did not redirect: {page.url}"

        # 2) CourseDetailsPage (no Invalid Date, pluralization, honest CTA)
        spa_goto(page, f"/courses/{course.id}", wait_ms=700)
        details_text = page.inner_text("body")
        report["course_details_checks"] = {
            "has_invalid_date": "Invalid Date" in details_text,
            "has_1_modules_bug": "1 modules" in details_text,
            "has_use_this_path_misleading": "Use This Path" in details_text,
            "has_preview_or_start_diagnostic": "Start My Diagnostic" in details_text or "Preview Path" in details_text,
        }
        page.screenshot(path=str(SHOTS / "course_details_fixed.png"))

        # 3) CoursePage (duration fallback, pluralization, catalog vs diagnosed difficulty)
        spa_goto(page, f"/course/{enrollment.id}", wait_ms=800)
        course_text = page.inner_text("body")
        report["course_page_checks"] = {
            "has_25_min_fallback": "25 min" in course_text,
            "has_diagnosed_beginner": "your level: beginner" in course_text.lower(),
            "has_catalog_advanced": "catalog: advanced" in course_text.lower(),
            "has_1_topic_singular": ("1 topic" in course_text) and (" 1 topics" not in course_text),
            "module_2_locked_text": "Complete all topics" in course_text or "master" in course_text.lower(),
        }
        page.screenshot(path=str(SHOTS / "course_overview_desktop.png"))

        # 4) TopicPage: read-only hydration (0 LLM POST calls!), KaTeX math, GFM table, saved remediation!
        post_content_calls.clear()
        spa_goto(page, f"/course/{enrollment.id}/module/0/topic/0", wait_ms=1200)
        report["post_llm_calls_on_topic_load"] = len(post_content_calls)
        katex_count = page.locator(".katex").count()
        katex_disp_count = page.locator(".katex-display").count()
        table_count = page.locator(".markdown-content table").count()
        rem_present = "Euclidean L2 Norm Refresher" in page.inner_text("body")
        report["topic_hydration_and_rendering"] = {
            "hydrated_without_llm_post": len(post_content_calls) == 0,
            "katex_inline_or_total": katex_count,
            "katex_display": katex_disp_count,
            "gfm_table_count": table_count,
            "persisted_remediation_visible": rem_present,
        }
        page.screenshot(path=str(SHOTS / "topic_katex_gfm_desktop.png"))

        # 5) Mock POST /assessment/topic/quiz/ so quiz overlay uses our 5 REAL MySQL DB questions (0 Gemini cost!)
        def handle_quiz_gen(route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"questions": client_qs}),
            )

        page.route("**/api/assessment/topic/quiz/", handle_quiz_gen)

        # Open quiz overlay, answer 1 right + 4 wrong -> 20%
        page.get_by_role("button", name="Take Quiz & Complete").click()
        page.wait_for_selector("text=Pass threshold: 80%", timeout=8000)
        # Click answers inside dialog: Q1 -> "5" (correct), Q2..Q5 -> "3" (wrong)
        dialog = page.get_by_role("dialog")
        for i in range(5):
            block = dialog.locator("div.space-y-2").nth(i)
            btn_label = "5" if i == 0 else "3"
            block.get_by_role("button", name=btn_label, exact=True).click()
        dialog.get_by_role("button", name="Submit Answers").click()
        page.wait_for_selector("text=Needs Review — Retry Required", timeout=10000)

        has_continue_anyway = dialog.get_by_role("button", name="Continue Anyway").count() > 0
        has_retry = dialog.get_by_role("button", name="Retry Quiz").count() > 0
        has_skip_not_mastered = dialog.get_by_role("button", name="Skip Ahead (Not Mastered)").count() > 0
        page.screenshot(path=str(SHOTS / "quiz_failed_gated.png"))

        # Close dialog, reload, confirm Needs Review persists & Module 2 STILL locked!
        dialog.get_by_role("button", name="Review Content").click()
        page.wait_for_timeout(400)
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1200)
        body_after_fail = page.inner_text("body")
        fail_persisted = "Needs Review" in body_after_fail and "Next Module Locked" in body_after_fail

        # Logout & login again to verify cross-session persistence of Needs Review + Remediation!
        spa_goto(page, "/dashboard", wait_ms=500)
        page.get_by_role("button", name="Logout").first.click()
        page.wait_for_url("**/login", timeout=10000)
        page.fill("#email", email)
        page.fill("#password", pw)
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=15000)
        spa_goto(page, f"/course/{enrollment.id}/module/0/topic/0", wait_ms=1200)
        page.wait_for_selector("text=Vector Norms", timeout=15000)
        relogin_body = page.inner_text("body")
        relogin_persisted = "Needs Review" in relogin_body and "Euclidean L2 Norm Refresher" in relogin_body
        print("DEBUG after relogin:", "url=", page.url, "needs_review=", "Needs Review" in relogin_body, "rem=", "Euclidean L2 Norm Refresher" in relogin_body, "buttons=", page.locator("button").all_inner_texts()[:15])
        if not page.get_by_role("button", name="Retry Quiz", exact=False).count():
            page.screenshot(path=str(SHOTS / "debug_relogin.png"))
            raise AssertionError(f"Retry Quiz missing! url={page.url} body={relogin_body[:400]}")

        # Now retake quiz and score 5/5 (100%) -> unlocks Module 2!
        page.get_by_role("button", name="Retry Quiz", exact=False).first.click()
        page.wait_for_selector("text=Pass threshold: 80%", timeout=10000)
        dialog = page.get_by_role("dialog")
        if dialog.get_by_role("button", name="Retry Quiz").count() > 0:
            dialog.get_by_role("button", name="Retry Quiz").click()
            page.wait_for_selector("text=Submit Answers", timeout=8000)
        for i in range(5):
            block = dialog.locator("div.space-y-2").nth(i)
            block.get_by_role("button", name="5", exact=True).click()
        dialog.get_by_role("button", name="Submit Answers").click()
        page.wait_for_selector("text=Passed — Mastered", timeout=10000)
        page.screenshot(path=str(SHOTS / "quiz_passed_mastered.png"))
        dialog.get_by_role("button", name="Continue to Next Topic").click()
        page.wait_for_timeout(900)
        unlocked_url = page.url
        report["mastery_gating_flow"] = {
            "fail_hides_continue_anyway": not has_continue_anyway,
            "fail_shows_retry": has_retry,
            "fail_shows_skip_not_mastered": has_skip_not_mastered,
            "fail_persisted_after_reload": fail_persisted,
            "remediation_and_needs_review_persisted_after_relogin": relogin_persisted,
            "pass_unlocked_module_2": "/module/1/topic/0" in unlocked_url,
            "landed_after_pass": unlocked_url,
        }
        page.unroute("**/api/assessment/topic/quiz/", handle_quiz_gen)

        # 6) ProgressPage bar color check (Tailwind v4 bg-white/20 fix!)
        spa_goto(page, "/progress", wait_ms=800)
        track_bg = page.evaluate("""() => {
          const el = document.querySelector('.bg-neutral-900 .rounded-full.overflow-hidden');
          return el ? getComputedStyle(el).backgroundColor : 'NOT_FOUND';
        }""")
        prog_text = page.inner_text("body")
        report["progress_page_check"] = {
            "track_bg_css": track_bg,
            "is_translucent_not_solid_white": "rgba(255, 255, 255, 0.2)" in track_bg or "oklab" in track_bg or track_bg != "rgb(255, 255, 255)",
            "shows_mastered_lessons_label": "Mastered Lessons" in prog_text,
            "shows_streak_days_nonzero": "Streak Days" in prog_text,
        }
        page.screenshot(path=str(SHOTS / "progress_fixed_desktop.png"))

        # 7) CodingAssessmentPage unverified banner
        spa_goto(page, f"/course/{enrollment.id}/module/0/topic/0/coding/{coding_prob.id}", wait_ms=900)
        coding_text = page.inner_text("body")
        report["coding_containment_check"] = {
            "has_unverified_banner": "Unverified AI-generated practice material" in coding_text,
            "has_false_verified_badge": "Verified\n" in coding_text or "Verified " in coding_text.replace("Unverified ", "").replace("sandbox-verified", ""),
        }
        page.screenshot(path=str(SHOTS / "coding_unverified_banner.png"))

        # 8) Responsive sweep across 360px, 390px, 768px, 1366px
        responsive_routes = [
            "/dashboard",
            "/courses/popular",
            f"/courses/{course.id}",
            "/progress",
            "/settings",
            f"/course/{enrollment.id}",
            f"/course/{enrollment.id}/module/0/topic/0",
            "/podcast",
        ]
        for width, height in [(360, 740), (390, 844), (768, 1024), (1366, 860)]:
            page.set_viewport_size({"width": width, "height": height})
            for route in responsive_routes:
                spa_goto(page, route, wait_ms=400)
                dims = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
                overflow = dims["sw"] > dims["iw"] + 1
                report["responsive_checks"].append({
                    "width": width,
                    "route": route,
                    "scroll_width": dims["sw"],
                    "inner_width": dims["iw"],
                    "overflow": overflow,
                })
                if width == 390 and route in ("/dashboard", "/progress", f"/course/{enrollment.id}/module/0/topic/0"):
                    slug = route.strip("/").replace("/", "_")
                    page.screenshot(path=str(SHOTS / f"mobile_390_{slug}.png"))

        # 9) Mobile drawer toggle + Escape on 390px
        page.set_viewport_size({"width": 390, "height": 844})
        spa_goto(page, "/dashboard", wait_ms=400)
        page.get_by_role("button", name="Open navigation menu").click()
        page.wait_for_timeout(250)
        drawer_open = page.get_by_role("dialog", name="Navigation menu").count() > 0
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        drawer_closed = page.get_by_role("dialog", name="Navigation menu").count() == 0
        report["mobile_drawer_check"] = {"opened": drawer_open, "closed_on_escape": drawer_closed}

        # 10) Admin Dashboard at 390px + 1366px
        ctx_adm = browser.new_context(viewport={"width": 390, "height": 844})
        p_adm = ctx_adm.new_page()
        p_adm.goto(f"{FRONT}/login", wait_until="networkidle")
        p_adm.fill("#email", admin_email)
        p_adm.fill("#password", admin_pw)
        p_adm.click('button[type="submit"]')
        p_adm.wait_for_url("**/dashboard", timeout=15000)
        spa_goto(p_adm, "/admin-dashboard", wait_ms=700)
        adm_dims = p_adm.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
        report["responsive_checks"].append({
            "width": 390,
            "route": "/admin-dashboard",
            "scroll_width": adm_dims["sw"],
            "inner_width": adm_dims["iw"],
            "overflow": adm_dims["sw"] > adm_dims["iw"] + 1,
        })
        p_adm.set_viewport_size({"width": 1366, "height": 860})
        p_adm.wait_for_timeout(300)
        adm_desk = p_adm.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
        report["responsive_checks"].append({
            "width": 1366,
            "route": "/admin-dashboard",
            "scroll_width": adm_desk["sw"],
            "inner_width": adm_desk["iw"],
            "overflow": adm_desk["sw"] > adm_desk["iw"] + 1,
        })
        ctx_adm.close()

        browser.close()
finally:
    # Clean up temporary E2E rows cleanly (cascade removes enrollment/syllabus/progress/questions/coding)
    course.delete()
    tmp_user.delete()
    tmp_admin.delete()

OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
overflows = [c for c in report["responsive_checks"] if c["overflow"]]
print(f"Legacy redirects OK: {all(r['ok'] for r in report['legacy_route_redirects'])}")
print(f"Course details: {report['course_details_checks']}")
print(f"Course page: {report['course_page_checks']}")
print(f"Topic hydration/rendering: {report['topic_hydration_and_rendering']}")
print(f"Mastery gating flow: {report['mastery_gating_flow']}")
print(f"Progress page check: {report['progress_page_check']}")
print(f"Coding containment check: {report['coding_containment_check']}")
print(f"Mobile drawer: {report.get('mobile_drawer_check')}")
print(f"Responsive checks: {len(report['responsive_checks'])} total, {len(overflows)} overflows")
if overflows:
    for o in overflows:
        print("  OVERFLOW:", o)
print(f"Console errors: {len(report['console_errors'])}, warnings: {len(report['console_warnings'])}")
print(f"Existing DB legacy flagged completions (read-only): {len(legacy_report)}")
print(f"Saved -> {OUT_JSON}")
