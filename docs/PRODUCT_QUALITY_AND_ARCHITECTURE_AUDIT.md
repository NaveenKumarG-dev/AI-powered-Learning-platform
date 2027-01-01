# LearnPath — Comprehensive Product Quality, AI Performance, Feature Evaluation, and Architectural Audit

**Audit Date:** 2027-01-01  
**Branch:** `audit/product-quality-evaluation` (branched from `refactor/platform-modernization` @ `e1e8bd8`, **local only — no application code modified**)  
**Scope:** Strictly **audit and recommendation only** — core application functionality, database records, deployment, and `docs/REMEDIATION_REPORT.md` are preserved untouched.  
**Historical Technical Remediation Score:** **80 / 100** *(see [REMEDIATION_REPORT.md](REMEDIATION_REPORT.md))*  
**Independent Product-Quality Score:** **54 / 100** *(weighted exact: `54.10` across 18 modules; distinct from technical readiness — see Section 11)*  

> **Core Thesis:** Technical modernization successfully turned LearnPath into a secure, modular, real-MySQL, live-Gemini engineering codebase (**80 / 100** technical readiness). However, *running cleanly and passing schema checks does not equal high educational or product quality*. Deep empirical testing across 5 subject domains, a 28-query expanded RAG benchmark, real 1920×1080 rendered video slides, live desktop + mobile (`390px`) browser inspection, and source-level pedagogical analysis show that **product quality currently sits at 54 / 100** (with 3 open P0 product/educational defects blocking beta readiness), held back by concrete educational bugs, broken media/coding pipelines, truncated AI workflows, unusable mobile layouts, and five live hardcoded prototype routes.

---

## 1. Executive Summary

### Principal Strengths (What Actually Works Well)
1. **Grounded RAG Retrieval Core:** Real `gemini-embedding-001` (3072-dim) embeddings stored in MySQL `DocumentChunk` achieved **`Recall@1 = 1.0`, `Recall@3 = 1.0`, `MRR = 1.0`** across 16 single-fact and confusingly similar distractor queries (L1 vs L2, `list` vs `tuple`, mitosis vs meiosis, GD vs SGD), with verified out-of-scope abstention (2/2), cross-course isolation (2/2), and clickable citation chips (`[1] 70%`).
2. **Real Observability & Security Foundations:** `UsageTrackingCallbackHandler` captures real provider-reported `usage_metadata` tokens, latency, and model attribution into MySQL `TokenUsage`, visualized cleanly on the staff **Admin Dashboard** (real donut breakdown, activity counts, search, pagination). Auth/RBAC, server-authoritative grading storage, and `HttpOnly` single-flight refresh are solid.
3. **Editorial Desktop Visual Language (Core Pages):** Login, Dashboard, Popular Courses, Course Overview, Topic Notes, RAG Chat, and Admin Dashboard share a calm, coherent, high-craft warm-neutral editorial aesthetic (`#f7f5f1` / `#18181b`) that feels markedly better than typical purple-gradient AI templates.
4. **Honest Fault Containment:** Unsafe code execution stays disabled (`503` amber banner) and unverified coding problems do not display a `Verified` badge.

### Principal Weaknesses (Why Product Quality Is 54 / 100)
1. **Quiz Mastery Gate Is Completely Broken (`PQA-01`, P0):** Scoring **20% (1/5)**—or even **0%**—unconditionally marks both `LessonProgress.is_completed=True` and `ModuleProgress.status='completed'`, immediately unlocking Module 2.
2. **Five Live Hardcoded Prototype Routes Remain Exposed (`PQA-02`, P0):** `/course-entry`, `/learning-preference`, `/assessment`, `/learning-path`, and `/final-quiz` serve static Data Structures MCQs, grey wireframe placeholders, blank course titles, and dead buttons with zero backend integration.
3. **Coding Problem Test Cases Are Mathematically Wrong (`PQA-03`, P0):** **2 of 2** live Gemini-generated coding problems produced **wrong `expected_output`** (`"FAILED"` instead of `"SUCCESS"` on Python retry decorator, which also crashed with `OutputParserException > 400 chars`; and `"0.1478"` instead of `"0.1466"` for `0.0085 / 0.058` on Bayes' Theorem!). With execution disabled (`503`), the Coding Lab cannot teach or verify code today.
4. **Educational Video Pipeline Renders Identical Bullet Slides With Empty Grey Circles (`PQA-04`, P1):** All 4 rendered 1920×1080 slides use the exact same `title_bullets` layout; the right 40% is a **clipped empty grey circle** (no diagrams, formulas, charts, code, captions, transitions, or progressive reveal), totaling only **1.16–1.27 minutes**.
5. **Podcast Feature Is Short, Blocked, and Throws Away Transcripts (`PQA-05`, P1):** Generated scripts average **4 turns / 206 words (~1.37 min)**; `edge-tts==7.2.8` returns HTTP **`403`** from Microsoft ReadAloud; and `views/media.py` **discards `res['script']`** instead of storing/returning transcripts or chapters.
6. **Mobile Layout (`390px`) Is Completely Broken (`PQA-06`, P1):** Every tested mobile route overflows horizontally (`500px`, `641px`, `745px` inside a `390px` viewport) because `Sidebar.tsx` uses a fixed `288px` rail leaving `102px` for page content.
7. **Live Gemini Truncation & Latency Issues (`PQA-07`, P1):** **4 of 5** multi-domain syllabi truncated on attempt 1 at `max_output_tokens=4096` (ML & Biology ended `needs_review`; avg syllabus latency **`32.9s`**, range `18.4s–58.6s`, hitting Gemini Free Tier **15 RPM**). **3 of 3** generated lessons (`9,606–9,898` chars) silently exceeded the reviewer's **`6,000`-char** truncation cap (**36%–39% unreviewed**).
8. **RAG Tutor Loses 52.8% of Cross-Lesson Context (`PQA-08`, P1):** `ChatPanel.tsx` always passes `lesson_id`, restricting retrieval to a single lesson (`0.472` coverage vs `1.000` course-wide on 6 synthesis queries) and lacks follow-up query rewriting (`Tuple` pronoun query dropped to rank 2).
9. **Diagnostic Assessment Math Flaw (`PQA-09`, P1):** Answering `"I don't know"` to **50% (3/6)** of questions with 2 lucky guesses diagnoses **`Intermediate (66.67%)`**, and `difficulty_hint` is completely ignored.
10. **Fake/Dead Engagement & Broken Progress Visual (`PQA-10`, P1):** Tailwind v4 removed `bg-opacity-20`, so a **`17%`** learner sees a **100% solid white progress bar** on `/progress`. `streak_days` is hardcoded `0`, `total_study_time_minutes` is never incremented, and zero code creates `UserAchievement` rows.

### Top 5 Decisions Needed Before Next Implementation Phase
1. **Delete or redirect the 5 legacy static prototype routes** and consolidate duplicate `/podcast` into Studio.
2. **Fix mastery gating, diagnostic scoring, `max_output_tokens=8192`, full-text review, and `lesson=None` course-wide RAG** (high-impact quick wins before big rebuilds).
3. **Approve native Gemini TTS (`gemini-3.8-flash-lite-tts` / `gemini-3.8-flash-tts`)** to replace blocked `edge-tts==7.2.8` with zero new vendor.
4. **Approve a scene-based video architecture** (recommended: **Motion Canvas [MIT]** or **Remotion** React scene components + KaTeX + SVG/Mermaid diagrams + Whisper/word-timestamped captions) instead of patching the single-circle Playwright template.
5. **Approve isolated sandbox runner hosting** (e.g., gVisor/Docker worker container or Pyodide WASM in-browser for pure-Python exercises!) before re-enabling the Coding Lab.

---

## 2. Complete Feature Inventory

Discovered from full inspection of `server/api/` (63 files) and `frontend/src/` (77 files).

| # | Module / Feature | Status | Intended User | Entry Point / Key Files | AI / DB Dependencies | Hidden Deps, Duplicates, or Discrepancies |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Auth, Sessions, Settings & Password Reset | Fully implemented | All | `/login`, `/signup`, `/forgot-password`, `/reset-password`, `/settings`; `views/auth.py`, `auth_cookies.py`, `http.ts` | None / `User`, `LearningProfile`, `PasswordResetToken`, `OutstandingToken` | SMTP not configured (console email backend in dev); Settings requires reload click-save for profile sync after memory token clear |
| 2 | Course Catalog & Discovery | Fully implemented | Learner / Visitor | `/courses/popular`, `/courses/:courseId`; `views/courses.py`, `seed_courses.py` | None / `Course`, `Module`, `Enrollment` | **100% CS/tech catalog** (5 categories, 0 Math/Bio/Humanities); cards show **`"0 modules"`**; `/courses/6` shows **`"Enrolled Invalid Date"`**, **`"1 modules"`**, and misleading **`"Use This Path"`** copy |
| 3 | Adaptive Course Planning | Partially verified | Learner | `PopularCoursesPage` create modal; `POST /api/courses/plan/`, `course_planning_service.py`, `tasks.py` | Gemini (`COURSE_PLAN_PROMPT`) / `CoursePlanningTask`, `Course` | Celery requires live Redis broker (unavailable locally — eager only) |
| 4 | Initial Diagnostic Pre-Assessment | Fully implemented (flawed scoring) | Learner | `AssessmentDialog.tsx`, `pre_assessment_service.py`, `views/assessments.py` | Gemini (`QUESTION_COUNT_PROMPT`, `PRE_ASSESSMENT_PROMPT`) / `DiagnosticSession` | Burns extra LLM call just to pick count `5–15`; ignores `difficulty_hint` |
| 5 | Personalized Syllabus & Roadmap | Fully implemented (flawed truncation) | Learner | `CoursePage.tsx`, `syllabus_service.py`, `views/assessments.py` | Gemini (`SYLLABUS_PROMPT`, `CONTENT_REVIEW_PROMPT`) / `PersonalizedSyllabus`, `LearningRoadmap` | `LearningRoadmap` is a **redundant copy** of `PersonalizedSyllabus`; `difficulty_level` overwritten by catalog value; **`refine_roadmap()` is dead unused backend code** |
| 6 | AI Lesson Notes & QA Reviewer | Fully implemented | Learner | `TopicPage.tsx`, `assessment_service.py`, `workflows.py`, `MarkdownRenderer.tsx` | Gemini (`TOPIC_CONTENT_PROMPT`, `CONTENT_REVIEW_PROMPT`) / `Lesson`, `Resource` | No auto-hydrate of cached lesson on fresh revisit; `review_candidate()` clips at `6,000` chars; `learning_style_override` (`videos`/`summary`) passed into `study_method` arg; no GFM tables or KaTeX |
| 7 | Grounded RAG AI Tutor | Fully implemented | Learner | `ChatPanel.tsx`, `rag.py`, `views/chat.py` | Gemini (`gemini-embedding-001`, `RAG_TUTOR_PROMPT`) / `DocumentChunk`, `ChatHistory` | Always sends `lesson_id` (kills cross-lesson synthesis); `GenerateTopicContentView` swallows indexing errors via `except Exception: pass` |
| 8 | Topic Quizzes & Server Grading | Fully implemented (broken gate) | Learner | `TopicQuizOverlay.tsx`, `GenerateTopicQuizView`, `EvaluateTopicQuizView` | Gemini (`TOPIC_QUIZ_PROMPT`) / `Question`, `QuizAttempt`, `QuizAnswer`, `ModuleProgress`, `LessonProgress` | Unconditionally completes module on `0%–20%`; hardcodes `difficulty=INTERMEDIATE`; no QA review step |
| 9 | Targeted Remediation Notes | Partially implemented | Learner | Inside `TopicQuizOverlay.tsx`; `GenerateRemediationContentView` | Gemini (`REMEDIATION_PROMPT`, `CONTENT_REVIEW_PROMPT`) / reads `Lesson` | **Not persisted to MySQL** (`Resource` never created — lost on reload!); manual button click only |
| 10 | Coding Problem Generator & Lab | **Partially disabled** | Learner | `CodingAssessmentPage.tsx`, `StudioPanel.tsx`, `code_problem_service.py`, `code_execution_service.py` | Gemini (`CODING_PROBLEM_PROMPT`, `SAMPLE_CODE_PROMPT`) / `CodingProblem`, `CodingTestCase`, `CodeSubmission`, `CodeExecutionTask` | **Execution returns `503`** (`CODE_RUNNER_ENABLED=false`); interactive terminal endpoints always `503`; Python only |
| 11 | Educational Video Generation | **Blocked (TTS) / Poor visual** | Learner | `StudioPanel.tsx`, `video_generator.py`, `tasks.py` | Gemini (`VIDEO_BLUEPRINT_PROMPT`) + Edge-TTS + Playwright + FFmpeg / `VideoTask`, `Resource` | Single layout w/ empty grey circle; `edge-tts` HTTP `403`; live Redis needed; zero captions/transcripts |
| 12 | Podcast & Audio Learning | **Blocked (TTS) / Duplicate UI** | Learner | `PodcastDialog` (Studio) & `/podcast` (`PodcastPage.tsx`); `podcast_service.py` | Gemini (personas/scenarios/script) + Edge-TTS + FFmpeg / `Resource` | Duplicate routes (`/podcast` has **no sidebar**); `edge-tts` HTTP `403`; **`res['script']` discarded by backend** |
| 13 | Interactive Mind Maps | Fully implemented | Learner | `CoursePage` / `StudioPanel`, `MindMapViewer.tsx`, `mindmap_service.py` | Gemini (`COURSE_MINDMAP_PROMPT`, `TOPIC_MINDMAP_PROMPT`) / `Resource` | Theme clash (`#444746` dark grey), global DOM IDs, zero node-to-chat action |
| 14 | Dynamic Interactive Learning Script | **Broken block contracts** | Learner | `StudioPanel.tsx`, `TopicPage.tsx`, `dynamic_script_service.py` | Gemini (`DYNAMIC_SCRIPT_PROMPT`) / `Resource` | `payload: dict[str, Any]` broke live quiz block; `video` & `mind_map` blocks render plain text; `code` block calls always-`503` interactive API |
| 15 | Progress, Streaks & Achievements | **Simulated / Incomplete** | Learner | `/progress`, `/modules`, `/dashboard`; `views/progress.py` | None / `Enrollment`, `ModuleProgress`, `LessonProgress`, `Achievement`, `UserAchievement`, `ActivityLog` | `streak_days: 0` hardcoded; `total_study_time_minutes` never updated; zero `UserAchievement` awarding; Tailwind v4 `bg-opacity-20` bug |
| 16 | Admin Analytics Dashboard | Fully implemented | Staff | `/admin-dashboard`; `AdminDashboardPage.tsx`, `views/admin.py` | None / `TokenUsage`, `ActivityLog`, `User`, `Enrollment` | 846-LOC file with inline styles; lacks latency p95, error rate, cost $, or RAG quality metrics |
| 17 | Legacy Prototype Routes (5 pages) | **Placeholder / Fake** | Accidentally reachable | `/course-entry`, `/learning-preference`, `/assessment`, `/learning-path`, `/final-quiz` | **NONE** (hardcoded arrays & wireframe boxes) | Complete duplicate of real onboarding/assessment flow; dead buttons |
| 18 | Backend-Only / Inaccessible Features | **Dead / Unused** | None | `AssessmentService.refine_roadmap()`, `CourseViewSet.learnable_topics`, `CourseViewSet.check_learnable`, `CourseViewSet.sub_topics`, `LearningRoadmapViewSet` | `REFINE_ROADMAP_PROMPT` / `LearningRoadmap` | Built in backend, zero active frontend flow invokes `refine_roadmap()` |

---

## 3. Individual Feature Scorecards

### Scoring Rubric (0–10 per dimension; normalized 0–100 over applicable dimensions)
Dimensions: **FC** Functional Correctness · **AI** AI Output Quality · **ED** Educational Usefulness · **RL** Reliability & Consistency · **UX** User Experience (incl. mobile) · **PF** Performance & Latency · **SC** Security & Privacy · **MT** Maintainability & Architecture · **CT** Cost & Resource Efficiency · **CD** Competitive Differentiation. *(N/A omitted from denominator.)*

### Summary Scorecard Table (All 18 Modules)

| # | Module | FC | AI | ED | RL | UX | PF | SC | MT | CT | CD | **Score / 100** | Verdict |
| --- | --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | --- |
| 1 | Auth, Sessions & Settings | 8 | N/A | N/A | 8 | 6 | 8 | 9 | 8 | 8 | 4 | **73.8** | **Retain** (fix mobile) |
| 2 | Course Catalog & Discovery | 6 | N/A | 5 | 7 | 5 | 7 | 8 | 7 | 8 | 4 | **63.3** | **Improve** |
| 3 | Adaptive Course Planning | 7 | 7 | 6 | 6 | 6 | 5 | 8 | 7 | 6 | 6 | **64.0** | **Improve** |
| 4 | Initial Diagnostic Pre-Assessment | 6 | 6 | 4 | 5 | 6 | 5 | 8 | 6 | 4 | 5 | **55.0** | **Redesign** |
| 5 | Personalized Syllabus & Roadmap | 5 | 6 | 5 | 3 | 6 | 2 | 8 | 5 | 4 | 6 | **50.0** | **Redesign** |
| 6 | AI Lesson Notes & QA Reviewer | 7 | 7 | 7 | 5 | 6 | 5 | 8 | 7 | 5 | 6 | **63.0** | **Improve** |
| 7 | Grounded RAG AI Tutor | 8 | 7 | 7 | 8 | 7 | 6 | 9 | 8 | 7 | 8 | **75.0** | **Improve** |
| 8 | Topic Quizzes & Server Grading | 4 | 6 | 4 | 6 | 6 | 7 | 9 | 6 | 7 | 4 | **59.0** | **Redesign gate** |
| 9 | Targeted Remediation Notes | 5 | 7 | 7 | 5 | 5 | 5 | 8 | 6 | 5 | 6 | **59.0** | **Improve** |
| 10 | Coding Laboratory & Sample Code | 2 | 2 | 2 | 2 | 5 | 6 | 8 | 5 | 5 | 2 | **39.0** | **Redesign** |
| 11 | Educational Video Generation | 2 | 4 | 2 | 2 | 2 | 3 | 8 | 4 | 4 | 2 | **33.0** | **Complete Redesign** |
| 12 | Podcast & Audio Learning | 2 | 4 | 3 | 1 | 3 | 3 | 8 | 5 | 4 | 3 | **36.0** | **Redesign** |
| 13 | Interactive Mind Maps | 7 | 7 | 6 | 6 | 5 | 6 | 8 | 5 | 7 | 5 | **62.0** | **Improve** |
| 14 | Dynamic Learning Script | 2 | 4 | 3 | 2 | 3 | 6 | 7 | 3 | 5 | 2 | **37.0** | **Combine / Remove** |
| 15 | Progress, Streaks & Achievements | 2 | N/A | 2 | 3 | 3 | 7 | 8 | 5 | 8 | 2 | **44.4** | **Fix & Redesign** |
| 16 | Admin Analytics Dashboard | 8 | N/A | 7 | 8 | 7 | 7 | 9 | 6 | 8 | 7 | **74.4** | **Retain & Refine** |
| 17 | Legacy Prototype Routes (5 pages) | 1 | N/A | 0 | 1 | 2 | 8 | 6 | 1 | N/A | 0 | **23.8** | **Remove** |
| 18 | UI/UX, Mobile & Accessibility | 4 | N/A | N/A | 6 | 3 | 5 | 7 | 5 | N/A | 4 | **48.6** | **Partial Redesign** |

*(Note: Score = `mean(applicable dims) × 10`. Technical readiness `80/100` remains higher because security/infra dimensions score 8–9/10 while educational/media/UX dimensions score 1–4/10.)*

### Detailed Module Findings (Concise Scorecards)

1. **Auth, Sessions & Settings (`73.8` — Retain):**
   - *Verified:* HttpOnly rotating refresh cookie + single-flight mutex + CSRF origin checks + real password reset + MySQL persistence all verified live.
   - *Weaknesses:* Mobile overflow (`641px` at `390px`); console backend email (SMTP needed for prod); Settings doesn't fetch fresh profile on mount when memory token clears.
2. **Course Catalog & Discovery (`63.3` — Improve):**
   - *Verified:* 26 popular courses render cleanly on desktop after `page_size: 100`.
   - *Weaknesses:* **100% tech/CS catalog** (zero Math, Biology, Business, Humanities); cards show `"0 modules"` before enrollment; `CourseDetailsPage` shows **`"Enrolled Invalid Date"`**, **`"1 modules"`**, React `key` warning, and **misleading copy** (*"You can adopt any curriculum that fits your goals"* + `"Use This Path"` ignores the shown curriculum and launches a fresh diagnostic!).
3. **Adaptive Course Planning (`64.0` — Improve):**
   - *Verified:* Correctly distinguishes broad vs narrow topics live (`is_broad=False`, `4.2s`).
   - *Weaknesses:* No prerequisite DAG edges persisted across sub-courses; Celery broker requires live Redis; no duplicate-course semantic detection before creating near-identical courses.
4. **Initial Diagnostic Pre-Assessment (`55.0` — Redesign):**
   - *Verified:* Server-authoritative `DiagnosticSession` prevents answer leaks/tampering; Math (`8/8`) & Bio (`6/6`) generated cleanly (`5.1–5.2s`).
   - *Weaknesses:* **Scoring math bug** (`3/6` `"I don't know"` + 2 lucky guesses = **`66.67% → Intermediate`**); `difficulty_hint` is ignored (`2` Beginner right == `2` Advanced right = `33.33% Basic`); `determine_question_count()` wastes an entire LLM call; fixed index-3 `"I don't know about this course"` is awkward phrasing and easy to game.
5. **Personalized Syllabus & Roadmap (`50.0` — Redesign):**
   - *Verified:* Generated 4–5 structured modules across 5 diverse domains (ML, Python, Math, Bio, SaaS Negotiation).
   - *Weaknesses:* **4 / 5 domains truncated on attempt 1** at `max_output_tokens=4096` (ML & Bio finished `needs_review`!), avg latency **`32.9s`** (`18.4–58.6s`, triggering Gemini Free Tier `15 RPM` `429`s!). `syllabus_service.py:93` **clobbers `difficulty_level` with catalog difficulty** (header says `Beginner`, every module says `intermediate`). `LearningRoadmap` is a redundant copy; `refine_roadmap()` is dead code; module card renders blank `"min"` duration.
6. **AI Lesson Notes & QA Reviewer (`63.0` — Improve):**
   - *Verified:* Rich multi-domain lessons (`Math` 1,476w / `9,667` chars, `Bio` 1,551w / `9,898` chars, `Business` 1,412w / `9,606` chars) with clear pedagogy; reviewer caught **3/3 fault injections** (factual error `5` issues, difficulty mismatch `3` issues).
   - *Weaknesses:* **3/3 lessons silently truncated at `6,000` chars** in `review_candidate()` (36%–39% unreviewed!); `MarkdownRenderer` lacks `remark-gfm` (tables) & KaTeX (renders literal `$Y$`/`$X$`); revisiting a lesson after fresh login doesn't auto-hydrate cached notes; `GenerateTopicContentView` passes `learning_style_override` (`videos`/`summary`) as `study_method`!
7. **Grounded RAG AI Tutor (`75.0` — Improve):**
   - *Verified:* `16/16` single-fact + distractor `R@1=1.0`, `MRR=1.0`, `1,080ms` avg latency, abstention 2/2, isolation 2/2, clean citation chips.
   - *Weaknesses:* `lesson_id` scoping cuts **cross-lesson synthesis coverage to `0.472`** (vs `1.000` course-wide); no query rewriting (pronoun follow-up dropped to rank 2); zero learner-level adaptation in `RAG_TUTOR_PROMPT`; silent `except Exception: pass` on RAG indexing failure; no streaming tokens.
8. **Topic Quizzes & Server Grading (`59.0` — Redesign gate):**
   - *Verified:* Unambiguous MCQs generated quickly (`2.8–3.2s`); answer keys never exposed; deterministic DB grading works live.
   - *Weaknesses:* **P0 mastery bug (`EvaluateTopicQuizView:606-617`):** scoring `0%–20%` unconditionally marks module & lesson **completed** and unlocks Module 2! Hardcodes `difficulty=INTERMEDIATE`; skips QA review; no Bloom's taxonomy or concept-level mastery tracking.
9. **Targeted Remediation Notes (`59.0` — Improve):**
   - *Verified:* Generates fresh-angle analogies via `run_validated_workflow()` (`6.6s`).
   - *Weaknesses:* **Not persisted to MySQL** (lost on page reload); manual button only (doesn't auto-queue when failing a quiz); does not update remaining syllabus or schedule spaced repetition.
10. **Coding Laboratory & Sample Code (`39.0` — Redesign):**
    - *Verified:* Honest `503` amber UX when disabled; Monaco editor clean; no misleading `Verified` badge.
    - *Weaknesses:* **P0 accuracy failure:** **2/2** live generated problems had wrong `expected_output` (Python retry decorator `"FAILED"` vs `"SUCCESS"` + `OutputParserException > 400 chars`; Bayes `"0.1478"` vs `"0.1466"`). Execution disabled; no Python-in-browser (Pyodide) fallback; no stepped hint reveal or diff view; hardcoded Python only.
11. **Educational Video Generation (`33.0` — Complete Redesign):**
    - *Verified:* Blueprints fast (`3.7–7.1s`), Playwright CSP/escaping secure.
    - *Weaknesses:* **Visually devastating:** 4/4 rendered slides identical `title_bullets` layout with **clipped empty grey circle** on right 40% (`video_slide_*.png`), zero diagrams/math/code/animations/captions, `1.16–1.27 min` total (`163–178` words), Gemini chose `modern_dark` for both Math and Bio, `edge-tts` `403` blocked, and missing TTS silently skips slides!
12. **Podcast & Audio Learning (`36.0` — Redesign):**
    - *Verified:* Creative persona/scenario pairs (`2.4s` script gen).
    - *Weaknesses:* **4 turns / 206 words (~1.37 min!)** — too shallow to be a real educational podcast; `edge-tts==7.2.8` HTTP `403` completely blocks audio synthesis; **`views/media.py` discards `res['script']`** (zero transcript, chapters, or playback speed!); standalone `/podcast` lacks sidebar navigation.
13. **Interactive Mind Maps (`62.0` — Improve):**
    - *Verified:* Clean structured extraction (`2.6s`, 4 accurate branches for CRISPR); expand/collapse works.
    - *Weaknesses:* `#444746` dark-grey Material palette clashes with editorial `#f7f5f1` theme; hardcoded global DOM IDs (`port-root-out`); zero click-node-to-ask-tutor integration (unlike NotebookLM); `tick` dependency in `useEffect` risks unnecessary rAF loops during animations (observed `74` rAF ticks in `1.2s`, `0` mutations when closed).
14. **Dynamic Learning Script (`37.0` — Combine / Remove):**
    - *Verified:* Fast (`2.6s`), 2 blocks generated.
    - *Weaknesses:* **Runtime schema bug:** `payload: dict[str, Any]` emitted `{options, answer: "HDR"}` while `TopicPage.tsx:920` checks `block.payload.questions` → **renders empty quiz block!** `video` block renders static bullets; `mind_map` renders raw `• Node` bullets; `code` block calls always-`503` interactive endpoint! Huge redundancy with Notes + Mind Map + Quiz + Video.
15. **Progress, Streaks & Achievements (`44.4` — Fix & Redesign):**
    - *Verified:* Course enrollment progress recalculates on completion.
    - *Weaknesses:* **Tailwind v4 bug (`bg-white bg-opacity-20`)** renders `17%` bar **100% solid white**; `streak_days: 0` hardcoded; `total_study_time_minutes` never updated (`0h` forever); **zero code creates `UserAchievement` records**; shows `Modules Completed: 1` after a `20%` quiz failure.
16. **Admin Analytics Dashboard (`74.4` — Retain & Refine):**
    - *Verified:* Impressive real Gemini telemetry (`34.6K` tokens, `23` calls, 8-activity donut, event counts, search, pagination).
    - *Weaknesses:* 846-LOC monolith with inline styles; lacks latency p50/p95, error/retry rate, estimated USD cost, QA rejection rate, and RAG abstention/citation metrics.
17. **Legacy Static Prototype Routes (`23.8` — Remove):**
    - *Verified live screenshots:* `/assessment` and `/final-quiz` serve hardcoded Data Structures MCQs (`"Final assessment for "` blank title!), `/learning-path` shows wireframe boxes, dead buttons with no `onClick`. Immediate removal recommended.
18. **UI/UX, Mobile & Accessibility (`48.6` — Partial Redesign):**
    - *Verified:* Crisp desktop editorial design on core screens; 0 desktop horizontal overflow.
    - *Weaknesses:* **100% mobile overflow (`390px`)**: `/dashboard` (`500px`), `/courses/popular` (`745px`), `/settings` (`641px`). Missing `DialogTitle` in `AssessmentDialog`, React `forwardRef` warnings on Radix wrappers, `key` warning on `CourseDetailsPage`, `1.27 MB` single JS chunk.

---

## 4. AI Performance Evaluation (Live Empirical Data)

All live runs used **`gemini-3.5-flash-lite`** and **`gemini-embedding-001` (3072-dim)** via LangChain (`langchain==1.7.1`, `langchain-google-genai==4.2.1`). Scripts saved in `scripts/audit_evals/`.

### 4.1 Latency, Truncation & Rate-Limit Findings
- **Syllabus generation + QA review (5 domains):**
  - ML (`theory_depth`, Advanced): `18,370ms`, **2/2 truncated** → `needs_review`
  - Python (`project_based`, Basic): `20,807ms`, attempt 1 truncated → `approved`
  - Math (`theory_depth`, Intermediate): `27,613ms`, hit `503` retry → `approved`
  - Biology (`real_world`, None): **`58,567ms`**, 2/2 truncated + `503` + **Free Tier `429` (15 RPM limit)** → `needs_review`
  - SaaS Negotiation (`custom`, Intermediate): `39,039ms`, attempt 1 truncated + **5× `503` retries** → `approved`
  - **Root cause:** `max_output_tokens=4096` is too tight for 4–8 modules × rich `detailed_description`s, and synchronous generate→review→retry loops burn 4+ RPM per user on Free Tier (hitting `15 RPM` quickly).
- **Lessons (3 domains):** Math `20,202ms` (`1,476`w / `9,667` chars), Biology `10,718ms` (`1,551`w / `9,898` chars), Business `10,096ms` (`1,412`w / `9,606` chars). **3/3 exceeded `review_candidate()`'s `6,000`-char cap (36%–39% unreviewed).**
- **Reviewer fault-injection probes (3/3 rejected):**
  - Blatant factual error (mutable tuples, cubed OLS residuals, LR=100): `approved=False, issues=5` ✅
  - Severe difficulty mismatch (ring localization for 10-year-olds): `approved=False, issues=3` ✅
  - Error buried past char 6,000: `approved=False, issues=2` ⚠️ *(Experimental confound: rejected due to repetitive filler sentence `* 95`, NOT because the reviewer saw the buried error past char 6,000!)*

### 4.2 Coding Generation Factual-Accuracy Failure (2/2 Wrong Expected Outputs!)
1. **Python Retry Decorator (`task-1142`):** Crashed with `OutputParserException` (`hidden_tests[1].explanation > 400 chars`) — inside that explanation, Gemini emitted `"expected_output": "FAILED"` and literally debated itself: *"wait: 3 retries means initial try + 3 retries = 4 attempts total... With max_retries=3, it should succeed... Returns SUCCESS."*
2. **Bayes' Theorem Posterior (`results_media_and_probes.json`):** Returned `"input_data": "0.01, 0.85, 0.05"`, `"expected_output": "0.1478"`, explaining `0.0085 / 0.058 = 0.14655... rounded to 0.1478` (**actual answer is `0.1466`!**).
*Implication:* Unverified LLM-generated coding test suites are actively harmful to learners. Execution-based verification is mandatory, not optional.

### 4.3 Expanded 28-Query, 12-Lesson, 3-Domain RAG Benchmark (`results_rag_expanded.json`)
Corpus: 12 lessons across ML (OLS, GD/SGD, L1 Lasso, L2 Ridge), Python (lists, tuples, decorators, generators), and Biology (mitosis, meiosis, CRISPR PAM, NHEJ/HDR) + isolated Course B secret sentinel (`AURORA-9942-OMEGA`, port `54991`).

| Metric | Value | Assessment |
| --- | --- | --- |
| Single-fact easy (`n=6`) | `R@1=1.0, R@3=1.0, MRR=1.0` | Strong |
| Confusing distractors (`n=10`) | `R@1=1.0, R@3=1.0, MRR=1.0` | Strong (L1 vs L2 margin `0.0351`, tuple vs list `0.0505`) |
| Avg top-1 − top-2 cosine margin | `0.1016` | Healthy separation |
| Avg live retrieval latency | `1,080.3ms` | Dominated by `gemini-embedding-001` HTTP call |
| **Cross-lesson synthesis (`n=6`) — current `lesson`-scoped** | **`0.472` coverage** | **Critical UX flaw** (told user *"sources do not contain L2 Ridge"*) |
| **Cross-lesson synthesis (`n=6`) — course-wide (`lesson=None`)** | **`1.000` coverage** | **Zero-infra fix** (cited both L1 & L2 accurately!) |
| Follow-up pronoun queries (no query rewrite) | Ranks `[1, 2]` (Lasso margin **`0.0020`**; Tuple fell to **rank 2** behind Lists!) | Needs lightweight query rewriting |
| Out-of-scope abstention (`n=2`) | `2/2` (`grounded=False, citations=0`) | Strong |
| Course B secret isolation (`n=2`) | `2/2` isolated *(automated string check matched echoed user query `"AURORA-9942-OMEGA"`; port `54991` never leaked)* | Strong |

*Verdict on RAG storage:* **Keep MySQL `DocumentChunk` + NumPy cosine ranking** for now — replacing it with Qdrant/Chroma/Pinecone would add infra without fixing the real bugs (`lesson_id` scoping and missing query rewriting). Add a dedicated vector index only when chunks exceed ~50k–100k per course/catalog or hybrid BM25+vector search is required.

---

## 5. Educational-Quality & Instructional Design Assessment

- **Genuine Personalization Is Weak (Prompt Insertion, Not Learner Modeling):** The platform computes one scalar `diagnosed_level` (`None`/`Basic`/`Intermediate`/`Advanced`), drops it into `ai_system_prompt`, and stops modeling the learner. It never tracks **concept-level mastery** (e.g., *OLS: Proficient, Regularization: Attempted, Multicollinearity: Weak*), never updates mastery after quiz/coding attempts, and never feeds `weak_topics` into subsequent lesson notes or RAG tutor explanations.
- **Diagnostic Flaws (`results_media_and_probes.json`):**
  - `half_idk_two_lucky_guesses` (`[0, 0, 1, 3, 3, 3]`) → **`66.67% → Intermediate`**.
  - `all_advanced_wrong_beginner_right` (`[0, 0, 1, 1, 1, 1]`) == `beginner_wrong_advanced_right` (`[1, 1, 1, 1, 0, 0]`) → **both `33.33% → Basic`**.
  - Recommended fix: difficulty-weighted scoring (e.g., B=1, I=2, A=3), count `"I'm not sure"` in denominator *or* apply guessing-penalty confidence intervals, require ≥2 items per concept or 2-stage adaptive branching (no extra LLM call needed for question count!).
- **Mastery Enforcement Violated:** `EvaluateTopicQuizView` completes modules even on `0%–20%`. Adopt an explicit 4-state mastery model inspired by **Khanmigo / Khan Academy** (*Not Started → Attempted → Familiar [<80%] → Mastered [≥80%]*), requiring remediation + retry or explicit `"Skip ahead (review later)"` override rather than silently awarding completion.
- **Bloom's Taxonomy & Explanations:** `TOPIC_QUIZ_PROMPT` tests mostly factual recall; add explicit distribution (2 recall, 2 application/calculation, 1 misconception/analysis), require distractor rationale internally, and verify math via deterministic Python helpers where applicable.
- **Catalog Narrow-Mindedness:** `seed_courses.py` only seeds 5 software/CS categories; adding Math, Biology, Business, and Humanities starter topics improves broad appeal immediately.

---

## 6. Multimedia-Generation Assessment (Video & Podcast Deep Dive)

### 6.1 Actual Rendered Video Slides (`assets/audit-screenshots/video_slide_*.png`)
Inspected **4 real 1920×1080 PNGs** generated from live Gemini blueprints using `VideoGeneratorService` (default `ENABLE_DDGS_IMAGE_SEARCH=False`):
- **Bayes' Theorem Slide 1 & Slide 3 (`modern_dark`)** and **CRISPR-Cas9 Slide 1 & Slide 3 (`modern_dark`)**:
  - **Every single slide** uses the exact same 2-column split (`60% left bullets / 40% right box`).
  - With DDGS disabled, the right 40% is literally an **empty grey circle** (`rgba(128,128,128,0.18)`), **clipped flush against the right viewport edge** (`padding` box overflow).
  - Zero LaTeX math (even on Bayes' Theorem!), zero probability trees, zero DNA/PAM diagrams, zero code blocks, zero charts, zero progressive reveal, zero transitions, zero burned-in or WebVTT captions, and total length is **1.16–1.27 min (`163–178` words across 7 slides)**.
  - Verdict: **Slides with a blank placeholder circle and short voiceover — NOT an educational video.**

### 6.2 Video Architecture Alternatives Comparison

| Approach | Visual Quality | Educational Fit | Complexity | Render Speed | Cost / License | Maintenance | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Current Playwright single-template | Very Low (`2/10`) | Poor (bullets + grey circle) | Low | Fast | Free | Low | **Retire** |
| Multi-template Playwright + Mermaid/KaTeX/SVG | Medium-High (`7/10`) | Good (static scenes, math, code) | Medium | Fast (`15–30s`) | Free (MIT) | Low | **Best quick upgrade** |
| **Motion Canvas (TS)** + FFmpeg | **High (`9/10`)** | **Excellent** (procedural step-by-step diagrams, code highlight, audio `waitUntil` sync) | Medium-High | Moderate (`30–90s`) | **MIT (Free)** | Medium | **Recommended long-term core** |
| **Remotion (React)** + FFmpeg | **High (`9/10`)** | Excellent (reuses React/Tailwind/KaTeX/Recharts + huge ecosystem) | Medium | Fast (parallel frames) | Free small teams; paid enterprise license | Low-Med (shares React stack!) | **Strong alternative if license fits** |
| **Manim CE (Python)** | **Very High (`10/10` math)** | Best for calculus/linear algebra/physics proofs | High | Slow | **MIT (Free)** | High | **Optional plugin for Math/ML scenes only** |

### 6.3 Recommended Future Video Pipeline Architecture
```mermaid
flowchart LR
  Lesson["Lesson Content + Concept Graph"] --> SB["Stage 1: Storyboard Architect (Gemini)\nScene types: intro | equation | diagram | code_walk | compare | recap"]
  SB --> QA["Stage 2: Storyboard Validator\n(Math/fact check + visual-density cap + duration target 3-5 min)"]
  QA --> TTS["Stage 3: Native Gemini TTS\n(gemini-3.8-flash-lite-tts) -> Per-scene WAV + exact durations"]
  TTS --> Align["Stage 4: Timeline & WebVTT Captions\n(Exact scene timing + transcript export)"]
  Align --> Render["Stage 5: Scene Renderer\n(Motion Canvas [MIT] or React/Remotion + KaTeX + SVG/Mermaid + Shiki)"]
  Render --> Mux["Stage 6: FFmpeg Mux + Loudnorm (-16 LUFS)\n-> MP4 (1080p) + .vtt + storyboard.json"]
```
*Key upgrade:* **Audio-first timeline synchronization** (generate narration first → measure exact sentence durations → drive progressive bullet/code/diagram reveals to match spoken cues!).

### 6.4 Podcast & Audio Learning Assessment + TTS Alternatives
- **Current failure:** `edge-tts==7.2.8` returns **`WSServerHandshakeError: 403`** from Microsoft ReadAloud; generated CRISPR script was only **4 turns / 206 words (~1.37 min)**; `views/media.py` **throws away `res['script']`**; zero chaptering, speaker badges, playback speed selector, or synced transcript.
- **Verified TTS Alternatives Comparison:**
  1. **`gemini-3.8-flash-lite-tts` / `gemini-3.8-flash-tts` (Google Gemini API — Recommended):** Already inside the configured Google Gemini ecosystem (zero new vendor!), officially documented native **multi-speaker dialogue** (`speaker_voice_configs`, `speech_metadata`, inline `<short pause>`/`<laugh>` tags; note requires checking `google-genai` SDK compatibility — docs cite `>=2.25.0`, current pin `1.66.0`!).
  2. **Kokoro-82M / Piper (self-hosted local open-source):** Free, offline, zero 403 risk, fast CPU/GPU synthesis; weaker multi-speaker expressiveness than Gemini 3.8 TTS and adds model-weight packaging.
  3. **Cloud commercial TTS (ElevenLabs / OpenAI):** Great quality, introduces new vendor, secret, and recurring billing — unnecessary while Gemini TTS is available.
- **Recommended Podcast Redesign:** Target **600–1,000 words (~4–6 min)** structured into *Hook → Mental Model → Concrete Example → Common Misconception → Quick Recap*; persist & return full `script` with timestamps as synchronized transcript + chapters; add `1x / 1.25x / 1.5x / 2x` speed selector; remove duplicate sidebar-less `/podcast` route (or embed inside Studio/Sidebar).

---

## 7. UI/UX & Visual-Design Audit (With Real Screenshot Evidence)

All screenshots stored in `assets/audit-screenshots/` and `assets/screenshots/`.

- **Mobile Responsiveness Is Broken (`results_ux_audit.json`):**
  - `/dashboard` at `390×844`: `scrollWidth = 500px` (`mobile_dashboard_390.png` — fixed `288px` sidebar leaves `102px`!)
  - `/courses/popular` at `390×844`: `scrollWidth = 745px` (`mobile_popular_390.png` — nearly **2× screen width**!)
  - `/settings` at `390×844`: `scrollWidth = 641px` (`mobile_settings_390.png`)
  - *Fix:* Collapse `Sidebar.tsx` below `lg:` into a slide-over mobile drawer with top hamburger bar.
- **Concrete Visual/Copy Bugs Caught Visually:**
  - `progress_enrolled_learner.png`: Tailwind v4 `bg-white bg-opacity-20` renders `17%` bar **100% solid white** (use `bg-white/20`); shows `Modules Completed: 1` after `20%` quiz failure, `0h` Study Time, `0` Streak Days.
  - `course_details_page.png`: **`"Enrolled Invalid Date"`**, **`"1 modules"`**, misleading **`"You can adopt any curriculum... Use This Path"`** button, React `key` warning.
  - `mindmap_viewer_clash.png`: **`"1 topics | 🕒 min"`** blank duration badge; `Beginner` header contradicting `intermediate` module badges; `MindMapViewer.tsx` `#444746` dark-grey palette clashes with warm editorial theme.
  - `standalone_podcast_page.png`: Zero sidebar/navigation chrome (user trapped on `/podcast`).
  - `legacy_fake_assessment.png` & `legacy_fake_final_quiz.png`: Live hardcoded DSA MCQs (`"Final assessment for "` blank title).
  - `topic_notes.png`: Raw `$Y$` / `$X$` inline LaTeX delimiters (needs `remark-math` + `rehype-katex` + `remark-gfm`).
  - `popular_courses.png`: `"0 modules"` on catalog cards; duplicate container-ship thumbnail shared by Kubernetes & Docker.
- **Partial vs Complete Frontend Redesign Verdict:** **Do NOT do a complete visual overhaul** — the core warm-editorial design (`#f7f5f1` / `#18181b`) is already tasteful and distinctive! Perform a **targeted partial redesign**: (1) responsive mobile drawer shell, (2) split `TopicPage.tsx` (1,237 LOC) & `StudioPanel.tsx` (1,319 LOC) into clean feature sub-modules, (3) restyle `MindMapViewer` & remove `DynamicScript` clutter, (4) upgrade `MarkdownRenderer` (`remark-gfm` + KaTeX), (5) delete the 5 legacy prototype routes, (6) add route-level lazy code-splitting (`React.lazy`) to shrink the `1.27 MB` single bundle, and (7) fix Radix `DialogTitle` / `forwardRef` console warnings.

---

## 8. Full Architecture Reassessment

### Decisions to Retain, Adjust, or Replace

| Layer | Current | Assessment | Recommendation |
| --- | --- | --- | --- |
| **Backend** | Django 5.2.20 + DRF 3.18.3 (11 view modules) | Strong, clean, conventional, secure | **Retain** (add `drf-spectacular` OpenAPI + TS codegen) |
| **Database** | MySQL 8.0.43 (39 tables, 35 constraints) | Solid relational core | **Retain**; drop redundant `LearningRoadmap` (or turn into concept prerequisite graph) + add `ConceptMastery` & `StudySession` tables + persist `RemediationNote` & `PodcastTranscript` |
| **AI Orchestration** | LangChain 1.7 + Google Gemini (`gemini-3.5-flash-lite`) | Good foundation; **under-tuned limits & missing workflows** | **Retain**; raise `max_output_tokens` to `8192` for syllabi, remove 6k reviewer clip (chunk/summarize review), use Gemini Flash (full) for hard QA/coding/syllabus review & Flash-Lite for fast chat/titles, add **query rewriting** & **concept mastery updater** LCEL chains |
| **RAG Storage** | MySQL `DocumentChunk` + NumPy cosine | **Empirically sufficient (`R@1=1.0` on 16 distractor queries!)** | **Retain**; switch default chat scope to **course-wide + current-lesson boost** (`+0.05`) + add query rewriting. Defer external vector DB until >50k chunks! |
| **Frontend** | React 18 + TS + Vite + Redux Toolkit | Good stack; **2 monolith files + 0 mobile drawer + stale routes** | **Retain**; add mobile drawer, lazy-split routes, decompose `TopicPage`/`StudioPanel`/`syllabusSlice` (919 LOC), replace 5 legacy routes |
| **Background Jobs** | Celery + Redis (unverified live locally) | Right prod model; heavy for tiny local dev | **Retain** for prod; add clean DB-backed progress streaming (SSE) + Windows-friendly local dev note / Docker Compose profile |
| **Code Sandbox** | Disabled Docker CLI skeleton (`503`) | Safe, but **unusable for learners today** | **Upgrade:** Option A: **Pyodide (WebAssembly) in Web Worker** for instant zero-server safe client-side Python (huge portfolio win, zero RCE on backend!) + Option B: isolated Docker/gVisor backend runner strictly for graded hidden tests & reference-solution verification! |
| **Video Pipeline** | Single Playwright HTML template + Edge-TTS + FFmpeg | **Fundamentally inadequate** | **Replace** with audio-first scene-based pipeline (**Gemini 3.8 TTS + Motion Canvas [MIT] or Remotion + KaTeX/SVG + WebVTT**) |
| **Podcast TTS** | `edge-tts==7.2.8` (HTTP `403` blocked) | **Broken external dependency** | **Replace** with native **Gemini 3.8 multi-speaker TTS** (`google-genai >= 2.25.0`, upgrade carefully & test!) |

### Recommended Future Target Architecture
```mermaid
flowchart TB
  SPA["React 18 + TS SPA (Responsive Mobile Drawer,\nLazy Routes, KaTeX + GFM, Pyodide Worker Lab)"]
  Proxy["Vite /api (dev) | Nginx (prod)"]
  API["Django 5.2 + DRF + OpenAPI\n(RBAC, SSE Streaming, Mastery Engine)"]
  DB[("MySQL 8.x\n+ ConceptMastery, StudySession,\nRemediationNote, PodcastTranscript,\nDocumentChunk (Course-Wide + Boost)")]
  Queue[("Redis 7 + Celery Workers")]
  AI["LangChain + Google Gemini Layer\n(Query Rewrite -> Course RAG -> Level-Adapted Tutor;\n8k Syllabus + Full QA; Flash/Lite Model Tiering)"]
  Media["Media Worker\n(Gemini 3.8 TTS -> Timeline/VTT ->\nMotion Canvas / Remotion -> FFmpeg)"]
  Sandbox["Hardened Docker/gVisor Runner\n(Reference-Solution Verification & Hidden Tests)"]

  SPA -->|Same-Origin /api + SSE| Proxy --> API
  API --> DB
  API --> Queue
  API --> AI
  Queue --> Media --> DB
  Queue --> Sandbox --> DB
```

---

## 9. Competitive & Portfolio Differentiation

Documented competitor benchmarks (from official documentation/announcements):

| Competitor | Documented Strengths | Where LearnPath Stands Today | Real Opportunity to Differentiate |
| --- | --- | --- | --- |
| **Google NotebookLM** | Source-grounded clickable citations, interactive Audio Overviews (**Join** mode), expandable **Mind Maps with node-to-chat** | Good citations (`[1] 70%`) — weaker mind map (no node-to-chat), blocked/short audio | Tie **Mind Map nodes → RAG tutor** AND link **concept nodes → mastery badges** (NotebookLM doesn't do mastery-gated adaptive curricula!) |
| **Khanmigo (Khan Academy)** | Strict Socratic "no direct answers" tutoring, **4-level mastery model** (*Attempted → Familiar → Proficient → Mastered*), teacher dashboards | Gives direct answers; `20%` unlocks Module 2; zero mastery state | Add **Socratic Tutor toggle** + real **4-state concept mastery** + prerequisite DAG |
| **Coursera Coach** | Grounded in course videos/transcripts/readings; custom practice quizzes; jargon translation; measured pass-rate/velocity lift | Good lesson grounding; missing video transcripts & podcast transcripts | Generate **unified video/podcast transcripts + synced WebVTT + RAG indexing over audio/video transcripts!** |

**Strongest Portfolio Achievements Today:** Live MySQL-backed LangChain RAG w/ real cosine eval (`R@1=1.0`, `MRR=1.0`, citations, abstention, isolation), real `usage_metadata` Admin telemetry, fail-closed QA workflow, hardened security posture (`80/100`).  
**What Still Reads as Superficial:** Grey-circle videos, 4-turn blocked podcasts, unverified broken coding tests, fake `0h`/`0` streak dashboard, and the 5 dead prototype routes. Fixing those elevates this from "good technical refactor" to **genuinely flagship AI-engineering portfolio**.

---

## 10. Prioritized Issue Tracker & Implementation Roadmap

*(Unique IDs `PQA-01` through `PQA-20` — all **confirmed** via code/live test unless marked `[Hypothesis]`.)*

| ID | Pri. | Finding | Evidence | Recommended Fix | Effort | Risk | Expected Impact |
| --- | :-: | --- | --- | --- | :-: | :-: | --- |
| **PQA-01** | **P0** | Quiz unconditionally completes module on `0%–20%` | `views/assessments.py:606-617`; `quiz_result.png` vs `coding_lab_disabled.png` | Enforce mastery threshold (e.g., `≥80%` = Mastered, `<80%` = Attempted/Needs Review + remediation prompt) | S | Low | **Huge educational integrity fix** |
| **PQA-02** | **P0** | 5 live hardcoded prototype routes + dead buttons | `legacy_fake_assessment.png`, `legacy_fake_final_quiz.png` | Remove routes/pages or redirect cleanly to `/courses/popular` | XS | Low | Eliminates fake-app impression |
| **PQA-03** | **P0** | 2/2 live coding problems have wrong `expected_output` + disabled runner | `task-1142` (`FAILED` vs `SUCCESS` + 400-char crash); `results_media_and_probes.json` (`0.1478` vs `0.1466`) | Loosen Pydantic post-decode explanation limit + require sandbox/Pyodide verification before exposing problems + add Pyodide client-side runner for pure Python | M–L | Med | Makes Coding Lab genuinely trustworthy |
| **PQA-04** | **P1** | Video renders single layout + clipped empty grey circle | `video_slide_1..2_*.png` | Phase A: multi-layout HTML + KaTeX + SVG/Mermaid; Phase B: **Motion Canvas [MIT]** audio-first scene pipeline + VTT captions | L | Med | **10× visual & educational leap** |
| **PQA-05** | **P1** | Podcast blocked (`edge-tts` `403`), 4 turns / 206w, transcript discarded | `results_media_and_probes.json`; `views/media.py` | Upgrade `google-genai` & switch to **Gemini 3.8 multi-speaker TTS**; target 600–1000w; persist/display synced transcript, chapters & speed; merge `/podcast` into Studio | M | Med | Restores working, accessible audio learning |
| **PQA-06** | **P1** | Mobile `390px` layout completely broken (`500–745px` overflow) | `mobile_dashboard_390.png`, `mobile_popular_390.png`, `results_ux_audit.json` | Responsive slide-over mobile drawer in `Sidebar.tsx` + table/card wrap rules | S–M | Low | Full mobile usability |
| **PQA-07** | **P1** | 4/5 syllabi truncated at `4096` tokens (`33s` avg); 3/3 lessons clipped at `6000` chars in reviewer | `task-1142` log (ML/Bio `needs_review`; 36–39% unreviewed) | Raise syllabus `max_output_tokens=8192`; review full text (or chunked map-reduce review); tier Flash vs Flash-Lite; async SSE streaming | S | Low | Huge reliability & latency improvement |
| **PQA-08** | **P1** | RAG `lesson_id` lock cuts cross-lesson synthesis to `0.472`; missing query rewrite | `results_rag_expanded.json` (`0.472` vs `1.000`; Tuple rank 2) | Default to course-wide retrieval with `+0.05` current-lesson boost + lightweight history-aware query rewriter + Socratic mode toggle | S–M | Low | Major AI tutor intelligence gain |
| **PQA-09** | **P1** | Diagnostic math flaw (`50%` IDK + 2 guesses → `Intermediate`); ignored `difficulty_hint` | `DIAG_MATH_PROBE` (`66.67% Intermediate`, `33.33%` tie) | Difficulty-weighted scoring (`1/2/3`), confidence penalty for IDKs, drop wasted count LLM call, clearer `"I'm not sure"` phrasing | S | Low | Accurate learner placement |
| **PQA-10** | **P1** | Progress bar Tailwind v4 bug (`17%` looks `100%` white) + fake `0h`/streak/achievements | `progress_enrolled_learner.png`; `views/progress.py:302` | Fix `bg-white/20`; build real `StudySession` timer, streak query from `ActivityLog`, and `UserAchievement` awarding rules | S–M | Low | Honest, motivating analytics |
| **PQA-11** | **P2** | `DynamicScript` schema mismatch renders empty quiz + static `video`/`mind_map` blocks | `results_media_and_probes.json` (`{answer}` vs `{questions}`); `TopicPage.tsx:920` | Either type every block strictly with real viewers OR fold useful quiz/code blocks directly into `TopicPage` and retire redundant `DynamicScript` | S–M | Low | Eliminates broken UI surface |
| **PQA-12** | **P2** | `CourseDetailsPage` shows `"Invalid Date"`, `"1 modules"`, misleading `"Use This Path"` | `course_details_page.png` | Pass formatted safe month/year or remove date; fix pluralization; clarify or actually implement syllabus cloning; fix React `key` | XS | Low | Cleaner trust & polish |
| **PQA-13** | **P2** | `syllabus.difficulty_level` clobbered + `learning_style_override` domain bug + blank `"min"` | `syllabus_service.py:93`; `views/assessments.py:326`; `mindmap_viewer_clash.png` | Preserve diagnosed level separately from catalog difficulty; pass real `study_method_preference`; sum topic mins for module badge | XS | Low | Consistent personalization UX |
| **PQA-14** | **P2** | `MarkdownRenderer` lacks `remark-gfm` and KaTeX (`$Y$` rendered literally) | `topic_notes.png`; `MarkdownRenderer.tsx` | Add `remark-gfm`, `remark-math`, `rehype-katex` + CSS | XS | Low | Huge STEM readability gain |
| **PQA-15** | **P2** | Remediation notes lost on reload; cached lesson not auto-hydrated on revisit | `views/assessments.py:668`; `TopicPage.tsx` | Persist `RemediationNote` in `Resource`; add read-only `GET` lesson hydration on mount (zero LLM call!) | S | Low | Seamless session continuity |
| **PQA-16** | **P2** | Redundant `LearningRoadmap`, dead `refine_roadmap()`, silent RAG index error swallow | `views/assessments.py:207,354`; `assessment_service.py:157` | Replace `LearningRoadmap` with `ConceptMastery` graph; log/retry RAG indexing failures explicitly in Celery | M | Low | Cleaner domain model |
| **PQA-17** | **P2** | Catalog is 100% tech/CS + `"0 modules"` label + duplicate thumbnails | `seed_courses.py`; `popular_courses.png` | Seed Math/Bio/Business/Humanities tracks; replace `"0 modules"` with `"Personalized AI Syllabus"`; distinct images | S | Low | Broader product credibility |
| **PQA-18** | **P3** | `MindMapViewer` style clash, global DOM IDs, no node-to-chat | `MindMapViewer.tsx`; `mindmap_viewer_clash.png` | Restyle to editorial theme, scope IDs with `useId()`, add click-node-to-ask-tutor, remove `tick` dep anti-pattern | S | Low | Cohesive NotebookLM-grade UX |
| **PQA-19** | **P3** | Monolithic `TopicPage` (1.2k LOC), `StudioPanel` (1.3k LOC), `syllabusSlice` (919 LOC), `1.27 MB` JS chunk | File inventory; Vite build warning | Split into feature modules + `React.lazy` routes; fix Radix `DialogTitle`/`forwardRef` warnings; refactor `AdminDashboard` inline styles | M | Med | Maintainability & faster loads |
| **PQA-20** | **P3** | Missing Admin quality/cost KPIs & OpenAPI codegen `[Hypothesis: minor effort once schema stabilized]` | `AdminDashboardPage.tsx` | Add latency p50/p95, retry/error rate, QA rejection rate, RAG abstention %, estimated USD cost + `drf-spectacular` | S–M | Low | Executive observability |

### Proposed Dependency-Aware Implementation Phases
- **Phase A — Trust & Quick Wins (1–2 weeks, Low Risk):** `PQA-01`, `PQA-02`, `PQA-06`, `PQA-07`, `PQA-09`, `PQA-10` (CSS bar + real streaks/time), `PQA-12`, `PQA-13`, `PQA-14`, `PQA-15`. *(Alone lifts estimated product quality from **54 → ~74 / 100**!)*
- **Phase B — AI Intelligence & RAG Mastery (2–3 weeks):** `PQA-08` (course-wide RAG + query rewriting + Socratic mode), `PQA-16` (`ConceptMastery` model + persistent remediation), `PQA-11` (retire/fix `DynamicScript`), `PQA-17` (multi-domain catalog), `PQA-18` (node-to-chat Mind Maps).
- **Phase C — Flagship Multimedia & Coding Lab Redesign (3–5 weeks):** `PQA-05` (Gemini 3.8 multi-speaker TTS + transcripts/chapters), `PQA-04` (audio-first Motion Canvas/Remotion + KaTeX + VTT videos), `PQA-03` (Pyodide Web Worker + verified Docker/gVisor backend grader).
- **Phase D — Polish, Scale & Verification (1–2 weeks):** `PQA-19`, `PQA-20`, live Redis/Celery + Docker Compose E2E, expanded 100+ query RAG benchmark, and `SEC-01` owner credential rotation/history cleanup.

---

## 11. Final Product-Quality Score: **54 / 100** *(Technical Readiness Remains 80 / 100)*

*Weighted by product importance across core learner value (computed programmatically from Section 3):*

| Category | Modules Included | Weight | Avg Score | Weighted |
| --- | --- | ---: | ---: | ---: |
| Core Learning Loop (Notes, Syllabus, Diagnostic, Quiz, Remediation) | #4, #5, #6, #8, #9 | 35% | 57.2 | 20.02 |
| Grounded RAG AI Tutor | #7 | 15% | 75.0 | 11.25 |
| Multimedia (Video & Podcast) | #11, #12 | 15% | 34.5 | 5.17 |
| Coding Laboratory | #10 | 10% | 39.0 | 3.90 |
| Platform UX, Mobile, Catalog & Progress | #1, #2, #3, #15, #18 | 15% | 58.8 | 8.82 |
| Secondary Tools & Legacy Clutter | #13, #14, #16, #17 | 10% | 49.3 | 4.93 |
| **Exact Weighted Total** | **All 18 Modules** | **100%** | — | **54.10 → 54 / 100** |

> **Honest Readiness Distinction:** Technical codebase readiness remains **80 / 100** (`READY FOR LOCAL DEMONSTRATION`), while Product Quality is **54 / 100** (**NOT YET READY FOR BETA** until the 3 open P0 product/educational defects — **`PQA-01`** `20%` unlocks Module 2, **`PQA-02`** 5 live hardcoded prototype routes, and **`PQA-03`** 2/2 wrong coding test outputs — are resolved).

---

## 12. Unverified Areas and Limitations

1. **Audio Listening Quality:** Because `edge-tts==7.2.8` returned HTTP `403`, actual synthesized speech naturalness, pronunciation of technical terms (`PAM`, `Bayes`, `OLS`), and audio-visual sync timing could not be listened to directly.
2. **Real MP4 Playback Review:** Only rendered **1920×1080 slide PNGs** (default `ENABLE_DDGS_IMAGE_SEARCH=False`) were inspected; full FFmpeg MP4 muxing with real TTS narration was blocked by `edge-tts` `403`.
3. **Interactive Coding Execution:** Kept strictly disabled (`CODE_RUNNER_ENABLED=false`, HTTP `503`). Neither `reference_solution` nor `visible_tests` was ever executed on the host OS — arithmetic errors were proven analytically by hand (`0.0085 / 0.058 = 0.14655...`) and from Gemini's own JSON explanation.
4. **Live Gemini Free Tier Quota:** Gemini `15 RPM` Free Tier limits triggered `429` and multiple `503` retries during multi-domain batch tests, inflating measured latencies (`58.6s` on Biology syllabus). Paid-tier latency will be lower and should be re-benchmarked before SLA claims.
5. **RAG Corpus Scale:** Expanded benchmark (`12` lessons, `3` domains, `28` queries) is substantially stronger than the earlier 4-lesson check, yet still synthetic and clean. Real noisy PDF/long-lesson corpora (50k+ chunks) were not benchmarked.
6. **Live Redis / Celery / Docker / Cloud Deployment:** Unavailable locally or intentionally on hold.
7. **Statistical Reliability:** Multi-domain AI evaluations used `n=1` generation per domain/prompt (no multi-seed variance benchmark yet).

---

## 13. Final Recommendation

**Do NOT invest in new peripheral features or cloud deployment yet.** Review and approve **Phase A (Trust & Quick Wins)** first — deleting the 5 fake prototype routes, fixing the `20%` mastery bug, fixing `390px` mobile navigation, raising syllabus `max_output_tokens=8192` + full-text review, enabling course-wide RAG + query rewriting, fixing diagnostic scoring math, fixing the Tailwind v4 progress bar + real streaks/study-time, adding KaTeX/GFM, and persisting remediation/cached lessons.

Once Phase A lands, prioritize the **two flagship differentiators**:
1. **Native Gemini 3.8 multi-speaker TTS + Transcripts/Chapters + Motion Canvas/Remotion audio-first videos** (turning the weakest screens into showcase portfolio artifacts).
2. **Pyodide WebAssembly in-browser Python + verified hidden-test sandbox runner** (restoring a safe, accurate Coding Lab with zero RCE risk).

**No application redesigns have been implemented. Ready for owner review and approval of the roadmap above.**
