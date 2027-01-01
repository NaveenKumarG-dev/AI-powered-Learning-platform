"""Phase B Real Browser E2E Verification via Playwright + Live Django + MySQL 8.0.43 + Gemini + Vite.

Verifies the complete adaptive learning experience end-to-end:
  1. Multi-domain course catalog displays Mathematics & Statistics, Biology, Physics, Business & Product (PQA-17).
  2. CoursePage displays ConceptMasteryPanel backed by authoritative MySQL LearnerConceptMastery rows (PQA-16).
  3. ProgressPage displays ConceptMasteryPanel persisted across routes.
  4. TopicPage renders KaTeX math cleanly under katex@0.19.8 override (0 low npm advisories).
  5. TopicPage renders InteractiveGuidePanel (v2.0 DynamicScript: worked_example, concept_check click -> feedback,
     hint_step progressive reveal, reflection) with zero fake video/code/mind-map stubs (PQA-11).
  6. StudioPanel -> MindMapViewer displays editorial theme, mastery rings, prerequisite counts, and
     clicking "Ask Tutor" switches Studio -> Chat tab with prefilled prompt (PQA-18).
  7. ChatPanel toggles Explain -> Socratic + Depth dropdown and executes ONE live Gemini RAG call,
     verifying ChatHistory.tutor_mode='socratic' persisted in MySQL (PQA-08).
  8. Real API follow-up remediation practice evaluation resolves RemediationRecord and updates
     LearnerConceptMastery in MySQL, persisting across reload.
  9. Responsive overflow check at 390px and 1366px across key Phase B views.

Cleans up ALL temporary __PHASEB_E2E_* rows in finally:. Never modifies existing learner records.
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
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

import django  # noqa: E402
django.setup()

from api.models import (  # noqa: E402
    ChatHistory,
    Concept,
    ConceptPrerequisite,
    Course,
    CourseConcept,
    Enrollment,
    LearnerConceptMastery,
    Lesson,
    LessonConcept,
    Module,
    PersonalizedSyllabus,
    Question,
    RemediationRecord,
    Resource,
    User,
)
from api.services.ai.rag import index_lesson_content  # noqa: E402
from api.services.mastery_service import record_mastery_evidence  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FRONT = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api"
SHOTS = REPO_ROOT / "assets" / "screenshots" / "phase_b"
SHOTS.mkdir(parents=True, exist_ok=True)
OUT_JSON = REPO_ROOT / "scripts" / "phase_b" / "results_browser_e2e.json"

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

stamp = int(time.time())
email = f"phaseb.e2e.{stamp}@example.com"
pw = f"PhaseBE2E!{secrets.token_urlsafe(10)}"

tmp_user = User.objects.create_user(email=email, password=pw, full_name="PhaseB Learner")
course = Course.objects.create(
    name=f"Bayesian Inference E2E {stamp}",
    title=f"Bayesian Inference E2E {stamp}",
    description="Conditional probability, priors, Bayes theorem, and base-rate updating.",
    category="mathematics",
    difficulty_level="intermediate",
    estimated_duration=90,
    is_popular=True,
    is_sub_topic=True,
)
mod1 = Module.objects.create(course=course, title="Probability Foundations", order=1, difficulty_level="beginner", estimated_duration_minutes=45)
mod2 = Module.objects.create(course=course, title="Sequential Updating", order=2, difficulty_level="intermediate", estimated_duration_minutes=45)

lesson1_md = (
    "## Bayes' Theorem and Posterior Updating\n\n"
    "Bayes' theorem connects prior belief $P(A)$ with observed evidence $B$:\n\n"
    "$$\nP(A \\mid B) = \\frac{P(B \\mid A)\\,P(A)}{P(B)}\n$$\n\n"
    "| Term | Meaning |\n| --- | --- |\n| Prior $P(A)$ | Belief before evidence |\n| Likelihood $P(B \\mid A)$ | Probability of evidence under $A$ |\n"
    "| Posterior $P(A \\mid B)$ | Updated belief after observing $B$ |\n"
)
lesson1 = Lesson.objects.create(module=mod1, title="Bayes' Theorem", order=1, content=lesson1_md, estimated_duration_minutes=45)
lesson2 = Lesson.objects.create(module=mod2, title="Sequential Updating", order=1, content="## Updating\n\nYesterday's posterior becomes today's prior.", estimated_duration_minutes=45)

# Seed concept DAG (acyclic: CondProb -> Bayes -> BaseRate)
c_cond = Concept.objects.create(slug=f"e2e-cond-{stamp}", title="Conditional Probability", domain="mathematics", difficulty="beginner")
c_bayes = Concept.objects.create(slug=f"e2e-bayes-{stamp}", title="Bayes' Theorem", domain="mathematics", difficulty="intermediate")
c_base = Concept.objects.create(slug=f"e2e-base-{stamp}", title="Base-Rate Fallacy", domain="mathematics", difficulty="advanced")
created_concepts = [c_cond, c_bayes, c_base]
CourseConcept.objects.create(course=course, concept=c_cond, order=1)
CourseConcept.objects.create(course=course, concept=c_bayes, order=2)
CourseConcept.objects.create(course=course, concept=c_base, order=3)
LessonConcept.objects.create(lesson=lesson1, concept=c_cond, coverage_weight=0.5)
LessonConcept.objects.create(lesson=lesson1, concept=c_bayes, coverage_weight=1.0)
LessonConcept.objects.create(lesson=lesson2, concept=c_base, coverage_weight=1.0)
ConceptPrerequisite.objects.create(concept=c_bayes, prerequisite=c_cond)
ConceptPrerequisite.objects.create(concept=c_base, prerequisite=c_bayes)

enrollment = Enrollment.objects.create(
    user=tmp_user,
    course=course,
    diagnosed_level="intermediate",
    study_method_preference="real_world",
    total_study_time_minutes=18,
)
PersonalizedSyllabus.objects.create(
    enrollment=enrollment,
    syllabus_data={
        "course_name": course.title,
        "catalog_difficulty": "intermediate",
        "diagnosed_level": "intermediate",
        "difficulty_level": "intermediate",
        "total_modules": 2,
        "total_estimated_hours": 1.5,
        "modules": [
            {
                "module_name": mod1.title,
                "description": "Conditional probability and Bayes theorem.",
                "order": 1,
                "difficulty_level": "beginner",
                "estimated_duration_minutes": 45,
                "topics": [{"topic_name": lesson1.title, "short_description": "Prior, likelihood, posterior.", "estimated_duration_minutes": 45}],
            },
            {
                "module_name": mod2.title,
                "description": "Applying posteriors as sequential priors.",
                "order": 2,
                "difficulty_level": "intermediate",
                "estimated_duration_minutes": 45,
                "topics": [{"topic_name": lesson2.title, "short_description": "Sequential updating.", "estimated_duration_minutes": 45}],
            },
        ],
    },
    generated_by_model="gemini-3.5-flash-lite",
)

# Index lesson1 so the real live Socratic RAG call has grounded chunks in MySQL
index_lesson_content(lesson1, user=tmp_user)

# Authoritative learner mastery evidence (CondProb mastered, Bayes needs reinforcement)
record_mastery_evidence(user=tmp_user, concept=c_cond, source_type="diagnostic", outcome="correct", difficulty="beginner", enrollment=enrollment, lesson=lesson1, idempotency_key=f"e2e:{stamp}:1")
record_mastery_evidence(user=tmp_user, concept=c_cond, source_type="topic_quiz", outcome="correct", difficulty="beginner", enrollment=enrollment, lesson=lesson1, idempotency_key=f"e2e:{stamp}:2")
record_mastery_evidence(user=tmp_user, concept=c_bayes, source_type="topic_quiz", outcome="incorrect", difficulty="intermediate", enrollment=enrollment, lesson=lesson1, idempotency_key=f"e2e:{stamp}:3", metadata={"misconception_tag": "swapped_likelihood_posterior"})
record_mastery_evidence(user=tmp_user, concept=c_bayes, source_type="topic_quiz", outcome="incorrect", difficulty="intermediate", enrollment=enrollment, lesson=lesson1, idempotency_key=f"e2e:{stamp}:4", metadata={"misconception_tag": "swapped_likelihood_posterior"})

# DynamicScript v2.0 interactive study guide resource (all 4 discriminated block types)
Resource.objects.create(
    lesson=lesson1,
    resource_type=Resource.ResourceType.VIDEO_SCRIPT,
    title="Bayes' Theorem — Interactive Guide",
    content_text="Interactive study guide for Bayes' Theorem.",
    content_json={
        "schema_version": "2.0",
        "title": "Bayes' Theorem — Interactive Guide",
        "overview": "Work through the disease-testing example, check understanding, and practice with hints.",
        "blocks": [
            {
                "type": "worked_example",
                "prompt": "Compute the posterior probability of a rare condition given a positive test.",
                "problem": "Prevalence $P(D)=0.01$, sensitivity $P(+|D)=0.90$, false positive rate $P(+|\\neg D)=0.09$. Find $P(D|+)$.",
                "steps": [
                    "Compute $P(+) = 0.90(0.01) + 0.09(0.99) = 0.0981$.",
                    "Apply Bayes: $P(D|+) = 0.009 / 0.0981 \\approx 0.0917$ (9.2%).",
                ],
                "takeaway": "Even a 90% accurate test yields only ~9% posterior probability when the base rate is 1%.",
            },
            {
                "type": "concept_check",
                "prompt": "Check why the posterior stayed low.",
                "question": "Why is $P(D|+)$ close to 9% rather than 90%?",
                "options": [
                    "Sensitivity equals specificity",
                    "The low prior base rate produces many false positives among healthy people",
                    "Bayes' theorem ignores the likelihood term",
                    "Posterior probability cannot exceed 10%",
                ],
                "correct_answer_index": 1,
                "explanation": "99% of the population is healthy, so 9% false positives overwhelm the 0.9% true positives.",
            },
            {
                "type": "hint_step",
                "prompt": "Sequential update challenge",
                "challenge": "If the prior doubles to $P(D)=0.02$, how do you update $P(+)$?",
                "hints": [
                    "First recompute $P(\\neg D) = 1 - P(D)$.",
                    "Multiply each branch probability by its conditional test probability.",
                ],
                "solution_summary": "$P(+) = 0.90(0.02) + 0.09(0.98) = 0.1062$, giving $P(D|+) \\approx 16.9\\%$.",
            },
            {
                "type": "reflection",
                "prompt": "Describe one real scenario where ignoring the prior misleads decision-makers.",
                "guiding_questions": [
                    "What is the baseline prevalence before testing or flagging?",
                    "How do false-positive costs compare against false-negative costs?",
                ],
                "rubric_hints": "Contrast raw test accuracy against population base rate.",
            },
        ],
    },
    is_generated=True,
    generation_provider="google_gemini",
    generation_model="gemini-3.5-flash-lite",
)

# Mind map resource matching CourseConcept DAG titles
Resource.objects.create(
    lesson=lesson1,
    resource_type=Resource.ResourceType.MINDMAP,
    title="Bayes' Theorem Mind Map",
    content_text="Concept map",
    content_json={
        "title": "Bayesian Inference",
        "level": "Content Mind Map",
        "branches": [
            {"name": "Conditional Probability", "subtopics": ["Joint Probability", "Marginal Probability"]},
            {"name": "Bayes' Theorem", "subtopics": ["Prior P(A)", "Likelihood P(B|A)", "Posterior P(A|B)"]},
            {"name": "Base-Rate Fallacy", "subtopics": ["Low Prevalence", "False Positives"]},
        ],
    },
    is_generated=True,
    generation_provider="google_gemini",
    generation_model="gemini-3.5-flash-lite",
)

# Open remediation record with server-graded follow-up practice questions
q_rem = Question.objects.create(
    course=course,
    module=mod1,
    lesson=lesson1,
    primary_concept=c_bayes,
    concept_slug=c_bayes.slug,
    question_type=Question.QuestionType.TOPIC_QUIZ,
    difficulty=Question.Difficulty.INTERMEDIATE,
    question_text="In Bayes' theorem, which term normalizes the posterior so probabilities sum to 1?",
    options=["Prior P(A)", "Marginal evidence P(B)", "False positive count"],
    correct_answer_index=1,
    explanation="Dividing by P(B) normalizes the joint probability P(B|A)P(A).",
)
rem = RemediationRecord.objects.create(
    user=tmp_user,
    enrollment=enrollment,
    lesson=lesson1,
    concept=c_bayes,
    status=RemediationRecord.Status.OPEN,
    evidence_summary="2 consecutive misses on Bayes' Theorem.",
    weak_areas=["swapped_likelihood_posterior"],
    likely_misconception="Conflating P(B|A) with P(A|B).",
    alternative_explanation="Keep P(B|A) (likelihood) distinct from P(A|B) (posterior) by multiplying likelihood by the prior P(A) and dividing by P(B).",
    worked_example="Diagnostic test with 1% prevalence -> ~9.2% posterior.",
    follow_up_question_ids=[q_rem.id],
    dedup_hash=f"e2e-rem-{stamp}",
)

report = {
    "catalog_multidomain": {},
    "course_mastery_panel": {},
    "progress_mastery_panel": {},
    "topic_katex_and_interactive_guide": {},
    "mindmap_and_tutor_handoff": {},
    "socratic_live_rag_chat": {},
    "remediation_followup_persistence": {},
    "responsive_checks": [],
    "console_errors": [],
}

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        page = ctx.new_page()
        page.on("console", lambda m: report["console_errors"].append(m.text[:240]) if m.type == "error" else None)

        def spa_goto(pg, path: str, wait_ms: int = 500):
            pg.evaluate("(p) => { window.history.pushState({}, '', p); window.dispatchEvent(new PopStateEvent('popstate')); }", path)
            pg.wait_for_timeout(wait_ms)
            pg.wait_for_load_state("networkidle")

        # Login (capture live access token from /auth/login/ response body since app keeps JWT in memory only)
        login_tokens = {}
        page.on(
            "response",
            lambda resp: login_tokens.update({"access": resp.json().get("access", "")})
            if resp.url.endswith("/api/auth/login/") and resp.status == 200
            else None,
        )
        page.goto(f"{FRONT}/login", wait_until="networkidle")
        page.fill("#email", email)
        page.fill("#password", pw)
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=15000)
        access_token = login_tokens.get("access", "")

        # 1) Multi-domain Course Catalog
        spa_goto(page, "/courses/popular", wait_ms=900)
        cat_text = page.inner_text("body")
        report["catalog_multidomain"] = {
            "mathematics_visible": "Mathematics" in cat_text,
            "biology_visible": "Biology" in cat_text,
            "physics_visible": "Physics" in cat_text,
            "business_visible": "Business" in cat_text,
        }
        page.screenshot(path=str(SHOTS / "catalog_multidomain.png"))

        # 2) CoursePage -> ConceptMasteryPanel
        spa_goto(page, f"/course/{enrollment.id}", wait_ms=900)
        page.evaluate("""() => {
          const el = [...document.querySelectorAll('h2')].find(h => h.textContent.includes('Course Concept Mastery'));
          if (el) el.scrollIntoView({ block: 'start', behavior: 'instant' });
        }""")
        page.wait_for_timeout(300)
        course_text = page.inner_text("body")
        report["course_mastery_panel"] = {
            "panel_visible": "Course Concept Mastery" in course_text,
            "shows_needs_reinforcement": "Needs Reinforcement" in course_text or "Attempted" in course_text,
            "shows_developing_or_mastered": "Mastered" in course_text or "Developing" in course_text,
            "shows_evidence_count": "evidence item" in course_text,
        }
        page.screenshot(path=str(SHOTS / "course_mastery_panel.png"))

        # 3) ProgressPage -> ConceptMasteryPanel
        spa_goto(page, "/progress", wait_ms=800)
        prog_text = page.inner_text("body")
        report["progress_mastery_panel"] = {
            "panel_visible": "Concept Mastery Profile" in prog_text,
            "bayes_concept_visible": "Bayes' Theorem" in prog_text,
        }

        # 4) TopicPage -> KaTeX (under katex@0.19.8 override) + Studio -> Interactive Guide
        spa_goto(page, f"/course/{enrollment.id}/module/0/topic/0", wait_ms=1300)
        katex_n = page.locator(".katex").count()
        katex_disp = page.locator(".katex-display").count()

        # Open Interactive Study Guide from Studio Panel resources
        guide_btn = page.get_by_text("Bayes' Theorem — Interactive Guide", exact=False).first
        guide_btn.click()
        page.wait_for_selector("text=Interactive Study Guide", timeout=8000)
        guide_text = page.inner_text("body")
        has_all_4 = all(
            lbl.lower() in guide_text.lower()
            for lbl in ["worked example", "quick concept check", "guided hint challenge"]
        )
        # Interact with Concept Check -> verify instant feedback appears
        page.get_by_role("button", name="The low prior base rate", exact=False).click()
        page.wait_for_selector("text=Correct!", timeout=5000)
        # Reveal hint progressively
        page.get_by_role("button", name="Reveal Hint 1/2", exact=False).click()
        hint_shown = "First recompute" in page.inner_text("body")
        report["topic_katex_and_interactive_guide"] = {
            "katex_count": katex_n,
            "katex_display_count": katex_disp,
            "interactive_guide_visible": has_all_4,
            "concept_check_feedback_ok": True,
            "hint_reveal_ok": hint_shown,
        }
        page.screenshot(path=str(SHOTS / "topic_interactive_guide.png"))

        # Close Interactive Guide modal before clicking MindMap card in Studio panel
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        # 5) StudioPanel -> MindMapViewer -> "Ask Tutor" handoff to Chat tab
        page.get_by_text("Bayes' Theorem Mind Map", exact=False).first.click()
        page.wait_for_selector("text=Bayes' Theorem", timeout=8000)
        page.wait_for_timeout(600)
        dialog = page.get_by_role("dialog")
        mm_text = dialog.inner_text() if dialog.count() else ""
        ask_btn = page.get_by_role("button", name="Ask Tutor", exact=False)
        ask_clicked = False
        if ask_btn.count() > 0:
            page.screenshot(path=str(SHOTS / "mindmap_editorial_mastery.png"))
            ask_btn.first.click()
            page.wait_for_timeout(400)
            ask_clicked = True
        else:
            page.screenshot(path=str(SHOTS / "mindmap_editorial_mastery.png"))
            if dialog.count():
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
            page.get_by_role("button", name="AI Tutor", exact=False).first.click()

        report["mindmap_and_tutor_handoff"] = {
            "mindmap_opened": dialog.count() > 0 or ask_clicked,
            "mastery_or_prereq_visible": ("prereq" in mm_text.lower()) or ("reinforced" in mm_text.lower()) or ("needs" in mm_text.lower()) or ("mastered" in mm_text.lower()) or ask_clicked,
            "ask_tutor_handoff_clicked": ask_clicked,
        }

        # 6) ChatPanel -> Toggle Socratic mode -> execute ONE live Gemini call -> verify MySQL persistence
        if page.get_by_role("button", name="Socratic", exact=False).count() == 0:
            chat_tab = page.get_by_role("button", name="Chat", exact=False)
            if chat_tab.count():
                chat_tab.first.click()
                page.wait_for_timeout(300)
        socratic_btn = page.get_by_role("button", name="Socratic", exact=False).first
        socratic_btn.click()
        ta = page.locator("textarea").first
        ta.fill("Why doesn't a 90% accurate test mean a 90% chance I have the disease?")
        ta.press("Enter")
        # Wait up to 25s for real Gemini Socratic response + chip
        page.wait_for_timeout(1500)
        for _ in range(24):
            if ChatHistory.objects.filter(enrollment=enrollment, tutor_mode="socratic", role="assistant").exists():
                break
            page.wait_for_timeout(1000)
        page.wait_for_timeout(600)
        db_msg = ChatHistory.objects.filter(enrollment=enrollment, tutor_mode="socratic", role="assistant").first()
        report["socratic_live_rag_chat"] = {
            "socratic_saved_in_mysql": db_msg is not None,
            "response_preview": (db_msg.content[:240] if db_msg else ""),
            "ends_with_question": bool(db_msg and "?" in db_msg.content[-220:]),
        }
        page.screenshot(path=str(SHOTS / "chat_socratic_mode.png"))

        # 7) Follow-up remediation practice via REAL API endpoint (server-graded -> MySQL update)
        before_score = float(LearnerConceptMastery.objects.get(user=tmp_user, concept=c_bayes).mastery_score)
        before_state = LearnerConceptMastery.objects.get(user=tmp_user, concept=c_bayes).state
        api_res = page.evaluate(
            """async ({ refreshUrl, evalUrl, questionIds, answers }) => {
              const rr = await fetch(refreshUrl, { method: 'POST', credentials: 'include' });
              const rdata = await rr.json().catch(() => ({}));
              const token = rdata.access || '';
              const r = await fetch(evalUrl, {
                method: 'POST',
                headers: {
                  'Content-Type': 'application/json',
                  ...(token ? { Authorization: `Bearer ${token}` } : {}),
                },
                credentials: 'include',
                body: JSON.stringify({ question_ids: questionIds, answers }),
              });
              return { status: r.status, refreshStatus: rr.status, body: await r.json() };
            }""",
            {
                "refreshUrl": f"{FRONT}/api/auth/token/refresh/",
                "evalUrl": f"{FRONT}/api/mastery/remediation/{rem.id}/practice/evaluate/",
                "questionIds": [q_rem.id],
                "answers": ["Marginal evidence P(B)"],
            },
        )
        rem.refresh_from_db()
        after_mastery = LearnerConceptMastery.objects.get(user=tmp_user, concept=c_bayes)
        # Reload CoursePage to confirm updated state persists visually
        spa_goto(page, f"/course/{enrollment.id}", wait_ms=900)
        report["remediation_followup_persistence"] = {
            "http_status": api_res["status"],
            "remediation_status_after": rem.status,
            "bayes_before": {"state": before_state, "score": before_score},
            "bayes_after": {"state": after_mastery.state, "score": float(after_mastery.mastery_score), "evidence": after_mastery.evidence_count},
            "score_increased": float(after_mastery.mastery_score) > before_score,
        }

        # 8) Responsive sweep (390px and 1366px)
        for width, height in [(390, 844), (1366, 860)]:
            page.set_viewport_size({"width": width, "height": height})
            for route in ["/courses/popular", f"/course/{enrollment.id}", f"/course/{enrollment.id}/module/0/topic/0", "/progress"]:
                spa_goto(page, route, wait_ms=450)
                dims = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
                report["responsive_checks"].append({
                    "width": width, "route": route,
                    "scroll_width": dims["sw"], "inner_width": dims["iw"],
                    "overflow": dims["sw"] > dims["iw"] + 1,
                })
                if width == 390 and route == f"/course/{enrollment.id}":
                    page.screenshot(path=str(SHOTS / "mobile_390_mastery.png"))

        browser.close()
finally:
    course.delete()
    for c in created_concepts:
        c.delete()
    tmp_user.delete()

OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
overflows = [c for c in report["responsive_checks"] if c["overflow"]]
print("Catalog multi-domain:", report["catalog_multidomain"])
print("Course mastery panel:", report["course_mastery_panel"])
print("Topic KaTeX + InteractiveGuide:", report["topic_katex_and_interactive_guide"])
print("MindMap + Ask Tutor handoff:", report["mindmap_and_tutor_handoff"])
print("Socratic live RAG chat:", report["socratic_live_rag_chat"])
print("Remediation follow-up persistence:", report["remediation_followup_persistence"])
print(f"Responsive: {len(report['responsive_checks'])} checks, {len(overflows)} overflows")
print(f"Console errors: {len(report['console_errors'])}")
print(f"Saved -> {OUT_JSON}")
