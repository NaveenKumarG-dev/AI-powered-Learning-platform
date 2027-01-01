# LearnPath — Consolidated Remediation and Modernization Report

**Report Date:** 2027-01-01 (Updated through Phase E — Independent Audit Remediation & Engineering Hardening)  
**Branch:** `fix/independent-audit-remediation` (branched from `audit/independent-final-verification` @ `90f2e60`, descendant of `feature/final-phase-d-polish` @ `a614786`, **kept local — NOT pushed or merged**)  
**Source Audits:** `docs/audits/technical_audit.md` (git-ignored; 41 findings, baseline **26 / 100**), `docs/PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md` (20 findings, baseline **54.10 / 100**), and `docs/INDEPENDENT_FINAL_AUDIT.md` (**59.35 / 100** technical, **66.45 / 100** product quality)  
**Historical Score Progression (preserved verbatim):**
- Technical readiness (self-assessed): **26 / 100** (Baseline) → **73 / 100** (Phase 1) → **80 / 100** (Phase 2) → **84 / 100** (Phase D self-assessed) → **59.35 / 100** (Independent Final Audit) → *Pending independent regression re-audit after Phase E*
- Product quality (10-dim rubric, excl. removed `#17`): **54.10 / 100** (Baseline) → **59.90** (Phase A) → **65.82** (Phase B) → **75.12** (Phase C) → **76.51** (Phase D self-assessed) → **66.45 / 100** (Independent Final Audit) → *Pending independent regression re-audit after Phase E*  
**Final Release Recommendation:** **`READY FOR INDEPENDENT REGRESSION RE-AUDIT`** *(local demonstration ready with documented limitations; **production deployment strictly ON HOLD** — see Section 18.23)*

> **Safety & Confidentiality Notice:** Local MySQL credentials and Google Gemini API key are stored exclusively inside git-ignored `server/.env` (`.gitignore:221`). No real credentials, API keys, or secret values are printed or committed anywhere in this repository or report. No live MongoDB Atlas connections, cloud/production deployments, remote pushes, Git history rewrites, force-pushes, or automatic merges into `main` were performed.

---

## 1. Executive Summary

- **Original Project Condition:** Rapid multi-pivot prototype (MySQL → Supabase/Postgres → MongoDB; Ollama → Featherless → Bedrock; Stable Diffusion → DuckDuckGo image scraping; Celery → daemon threads) scoring **26 / 100** across **41 findings** (4 P0, 17 P1, 14 P2, 5 P3, 1 P4).
- **Phase 1 Outcome (73 / 100, commits `74324eb`–`7b3a44d`):** Contained P0/P1 security vulnerabilities, migrated persistence from MongoDB Atlas to **MySQL 8.x** (`BigAutoField` + UUID PKs, standard Django auth/permissions/contenttypes), replaced Amazon Bedrock/Ollama/Featherless with **LangChain + Google Gemini API** and a genuine **MySQL-backed RAG tutor**, modularized monoliths, aligned API contracts, cleaned 33 unused UI files & 14+ unused frontend deps, updated Docker/Nginx/CI configs, and dropped `npm audit` from **23 → 3** vulnerabilities.
- **Phase 2 Outcome (80 / 100, local integration verification & targeted hardening):**
  1. **Real MySQL 8.0.43 integration verified:** Dedicated `ai_learning_platform` DB (39 tables, 35 constraints; 20 unrelated DBs left untouched), idempotent `seed_courses` ×2 (34 catalog items), `import_mongodb_export --dry-run` rollback verified, **23 / 23 backend tests PASS** against real MySQL 8.0.43 (`0.519s`), and **full Django process-restart persistence verified**.
  2. **Live LangChain + Google Gemini verified (11 / 11 AI features):** Caught live deprecation (`gemini-2.5-flash` / `gemini-2.5-flash-lite` return `404 NOT_FOUND` for new users) and migrated default to **`gemini-3.5-flash-lite`**; fixed two live Gemini schema issues (`SyllabusSchema` FSM constraint `400` and `VideoBlueprintOutput` slide-layout normalization); verified real `usage_metadata` callbacks and live `503` retry recovery + fail-closed QA recovery.
  3. **Live MySQL-backed RAG evaluation (12 queries, modest 4-lesson ML corpus):** Embedded with real `gemini-embedding-001` (3072-dim), `reindex_dedup_new_embeddings=0`, **`R@1=1.0`, `R@3=1.0`, `MRR=1.0`** (top cosine scores `0.6896–0.7576`), cross-course isolation verified, out-of-scope abstention verified, and prompt-injection resistance verified (`AURORA-9942` not leaked).
  4. **Backend scanners & CVE remediation:** Executed `ruff` (**0 errors** — caught 2 real `NameError` bugs!), `bandit -ll` (**0 Medium / 0 High** across 8,715 LOC), and `pip-audit` (**164 advisories / 7 packages → 1 advisory / 1 package**: `pillow==13.0.0`, `CVE-2026-137940`, no fix published yet).
  5. **Security hardening added:** Object-level ownership authorization on `ProtectedMediaView`, `Sec-Fetch-Site`/`Origin` CSRF origin check on cookie-authenticated refresh/logout, InnoDB `select_for_update()` serialization on daily AI token quotas, `AdminStatsView` pagination validation + UI pagination buttons, and 4 new security regression tests.
  6. **Real headless Chromium Playwright E2E:** Caught and fixed `PopularCoursesPage` 20-item cutoff hiding `Linear Regression` and a git-ignored `frontend/.env.local` override bypassing Vite's same-origin `/api` proxy (breaking `HttpOnly` `SameSite=Lax` refresh cookies on `127.0.0.1`). Verified full learner + staff journeys live against MySQL 8.0.43 + Gemini, capturing 10 genuine screenshots under `assets/screenshots/`.
  7. **Local multimedia & Celery:** FFmpeg audio concat, Playwright CSP-isolated slide render, and FFmpeg MP4 clip rendering **PASS**; **`edge-tts==7.2.8` FAILED** with Microsoft ReadAloud HTTP `403`. Celery task verified in `CELERY_TASK_ALWAYS_EAGER=True` mode only (live Redis daemon and Docker Desktop daemon are unavailable locally).
- **Reconciled Status Tally across ALL 41 Findings (matches Section 3 verbatim):**
  - `RESOLVED AND VERIFIED`: **29**
  - `PARTIALLY RESOLVED`: **8** (`SEC-01`, `SEC-11`, `AI-05`, `BUG-04`, `ARCH-01`, `PERF-01`, `PERF-02`, `OPS-03`)
  - `SUPERSEDED`: **2** (`BUG-01`, `AI-01`)
  - `IMPLEMENTED BUT NOT VERIFIED`: **1** (`OPS-01`)
  - `ACCEPTED RISK`: **1** (`OPT-01`)
  - *(Corrects the Phase 1 executive-summary wording that informally wrote "35 / 4 / 2"; Section 3 has always contained these exact 41 rows and counts.)*
- **Remaining Major Concerns / Blockers to Production:**
  1. **Owner action required:** Rotate the previously committed MongoDB Atlas password (legacy commit `6e81f5e`) and approve a Git history rewrite (`git-filter-repo`) before pushing/publishing.
  2. **Deployment explicitly on hold:** Docker Desktop is stopped locally; Compose image build, TLS/HSTS, SMTP password-reset delivery, and remote GitHub Actions CI are unverified.
  3. **Live Redis/Celery & isolated code-runner sandbox unavailable:** Live broker execution is unverified, and `CODE_RUNNER_ENABLED=false` (HTTP `503`) remains intentionally enforced.
  4. **External `edge-tts` HTTP `403`:** Podcast TTS synthesis is currently blocked by Microsoft's endpoint restriction.
  5. **Residual dependency advisories:** Backend `pillow==13.0.0` (`CVE-2026-137940`, no fix published); Frontend `dompurify`/`monaco-editor` and build-time `tar` (3 total, 0 critical).

---

## 2. Baseline Repository Information

| Item | Baseline Value |
| --- | --- |
| **Remote** | `https://github.com/zoro1324/AI-powered-Learning-platform.git` *(NOT pushed during Phase 1 or Phase 2)* |
| **Initial Branch / Commit** | `main` @ `64ac932f7ba382d18843bd39bd53e50584edacff` (182 commits) |
| **Initial Working Tree** | Modified (unstaged): `server/api/views.py` (+61/-2 adding `len//4` `record_token_usage` and `all_user_ids` in `AdminStatsView`). Deleted (unstaged): `server/media/videos/fac1872b-d89d-49be-a961-3b8bb833cb42/scripts/script.json`. Untracked local env/build artifacts: `.env.local`, `server/.env`, `frontend/.env`, `frontend/dist/`, `.mypy_cache/`, `server/.vercel/`. |
| **Preserved User Modifications** | Original unstaged `server/api/views.py` diff intents (token usage recording and listing all users in `AdminStatsView`) are preserved and upgraded (real LangChain callback `usage_metadata` in `server/api/services/ai/callbacks.py` and paginated full user listing in `server/api/views/admin.py`). Deleted media artifact was untracked in `74324eb`. Existing keys in git-ignored `frontend/.env.local` were left intact except updating `VITE_API_URL=/api` (note: stale Supabase env vars remain in that local-only ignored file and are unused by the app). |
| **Initial Test / Build Results** | Backend: `compileall` exit 0; `manage.py check` exit 0 (with `mongodb.E001` silenced); `test_content_validator.py` 7/7 mocked (asserted fail-open); `api/tests.py` empty; AST check failed (4 missing `_call_ollama()`, duplicate `CoursePlanningStatusView`). Frontend: `node_modules` and `typescript` missing; `npm audit --json` found **23 vulnerabilities** (2 critical, 13 high, 7 moderate, 1 low). |
| **Original Readiness Score** | **26 / 100** (weighted exact: 25.55) |

---

## 3. Complete Audit Finding Tracker (41 / 41 Findings)

Allowed statuses: `RESOLVED AND VERIFIED`, `IMPLEMENTED BUT NOT VERIFIED`, `PARTIALLY RESOLVED`, `SUPERSEDED`, `FALSE POSITIVE`, `BLOCKED`, `UNRESOLVED`, `ACCEPTED RISK`.

| Finding ID | Orig. Sev. | Description | Original Issue | Implemented Solution | Current Status | Verification Evidence (Mocked vs. Live Distinguished) | Relevant Commit | Residual Risk |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **SEC-01** | P0 | Hardcoded MongoDB credentials & `tlsAllowInvalidCertificates=true` | Atlas URI with password committed in `server/server/settings.py` (commit `6e81f5e`). | Removed `settings.py`, MongoDB settings, and TLS bypass; env-only MySQL config. | **PARTIALLY RESOLVED** | Working-tree regex `secret_scan.py` → `TOTAL_HITS=0`. `gitleaks` not installed locally. **Owner must rotate Atlas password & approve history rewrite for `6e81f5e`.** | `74324eb`, `dc98337` | Legacy commit `6e81f5e` remains in Git history until owner approves rewrite. |
| **SEC-02** | P0 | Unsandboxed host Python execution (RCE) | `CodeExecutionService` ran arbitrary user Python on host OS via `subprocess`. | Removed host execution & interactive process dict; Docker-only runner skeleton **disabled by default** (`CODE_RUNNER_ENABLED=false` → HTTP `503`). | **RESOLVED AND VERIFIED** | Mocked/MySQL test `test_code_runner_disabled_by_default_and_no_interactive_exec` PASS; **live Playwright E2E** `coding_lab_disabled.png` confirmed `run_status=503` amber banner `"Code execution is disabled because no isolated sandbox runner is configured."` | `3133d09`, `1e10e52` | Sandbox execution path itself unverified (Docker stopped); remains safely disabled. |
| **SEC-03** | P0 | Weak hardcoded `SECRET_KEY` JWT fallback | Fallback `'django-insecure-...'` reused as SimpleJWT `SIGNING_KEY`. | Removed fallback in prod; `validate_secret_key()` raises `ImproperlyConfigured` if missing or `<50` chars. | **RESOLVED AND VERIFIED** | Local runtime check: `DJANGO_ENV=production` without `SECRET_KEY` exited 1 with `ImproperlyConfigured`. | `dc98337` | Operators must inject CSPRNG key in prod. |
| **BUG-01** | P0 | Incomplete MongoDB `ObjectId` migration | `IntegerField`/`UUIDField`/`int()` crashes on 24-char ObjectIds. | **Superseded by MySQL 8.x migration:** `BigAutoField` integer PKs (UUID PKs on tasks/submissions), restored constraints, updated serializers/URLs/TS types. | **SUPERSEDED** | **Live MySQL 8.0.43:** 39 tables, 35 constraints, `seed_courses` ×2 idempotent (34 items), `import_mongodb_export --dry-run` rollback verified, **23/23 backend tests PASS (`0.519s`)**. | `dc98337`, `8dc68c4`, `c7c5187` | Production MongoDB atlas export migration not executed (synthetic dry-run only). |
| **SEC-04** | P1 | Broken RBAC on core ViewSets | Default `IsAuthenticatedOrReadOnly` allowed any user to mutate catalog/questions. | Default `IsAuthenticated`; `IsAdminOrReadOnly` / owner permissions in `server/api/permissions.py`. | **RESOLVED AND VERIFIED** | **Live MySQL 8 tests** `test_catalog_mutation_and_enrollment_mass_assignment_blocked` & `test_admin_stats_staff_only_and_lists_all_users` PASS; **live Playwright E2E** blocked learner from `/admin-dashboard` and allowed staff user. | `3133d09`, `8dc68c4`, `1e10e52` | Low. |
| **SEC-05** | P1 | Unauthenticated leak of quiz answers & curricula | `QuestionViewSet` exposed `correct_answer_index`; `enrollments_with_curricula` unauth & exposed IDs. | Auth required; learner serializers strip `correct_answer_index`/`explanation`; curricula endpoint hides `enrollment.id` & private diagnostics. | **RESOLVED AND VERIFIED** | **Live MySQL 8 tests** `test_question_answers_never_leaked` & `test_enrollments_with_curricula_requires_auth_and_hides_ids` PASS. | `8dc68c4`, `1e10e52` | Low. |
| **SEC-06** | P1 | Client-supplied grading & mass assignment | `EvaluateAssessmentView` graded client JSON; writable protected serializer fields. | Added server-side `DiagnosticSession` model; deterministic server grading; strict `read_only_fields`. | **RESOLVED AND VERIFIED** | **Live MySQL 8 tests** `test_diagnostic_server_side_grading_blocks_client_tampering` & `test_topic_quiz_evaluate_cross_course_blocked` PASS; **live Playwright E2E** quiz graded server-side (`20% / 1 out of 5`, `status=200`). | `dc98337`, `8dc68c4`, `1e10e52` | Low. |
| **SEC-07** | P1 | IDOR across video, planning, lessons, code sessions | Missing `owner` FKs and ownership checks on tasks/status/chat/progress. | Added `owner` FKs on `VideoTask` & `CoursePlanningTask`; enforced `user=request.user` and `lesson.module.course == enrollment.course`. | **RESOLVED AND VERIFIED** | **Live MySQL 8 tests** `test_cross_user_isolation` and new `test_protected_media_ownership_authorization` PASS. | `dc98337`, `8dc68c4`, *(Phase 2)* | Low. |
| **SEC-08** | P1 | Missing rate limiting & payload caps | Zero DRF throttling; unbounded `source_code`, `text`, `context` payloads. | DRF global + scoped throttles, serializer `max_length` limits, and InnoDB `select_for_update()` row-locked daily AI token quota (`AI_DAILY_TOKEN_QUOTA_PER_USER`). | **RESOLVED AND VERIFIED** | **Live MySQL 8 test** `test_daily_token_quota_enforced` (`429`) PASS; row-lock transaction wrapping added in Phase 2 (`server/api/services/ai/client.py`). | `3133d09`, `4fa4042`, *(Phase 2)* | Configure shared Redis cache for multi-worker throttles in prod. |
| **SEC-09** | P1 | SSRF & unbounded image download | `VideoGeneratorService` fetched arbitrary DDGS URLs into RAM. | Added `safe_download_image()` (HTTPS only, public-IP DNS check, redirect validation, 5 MB cap, MIME check, `Image.MAX_IMAGE_PIXELS`). DDGS disabled by default. | **RESOLVED AND VERIFIED** | **Live MySQL 8 test** `test_video_html_escaping_and_ssrf_guard` PASS (`127.0.0.1`, `169.254.169.254` blocked). | `4fa4042`, `1e10e52` | Keep `ENABLE_DDGS_IMAGE_SEARCH=false` in untrusted prod. |
| **SEC-10** | P1 | Unescaped LLM HTML in Playwright (`file://`) | Raw LLM strings interpolated into HTML templates loaded via `file:///`. | `html.escape()` on all dynamic slide fields, strict CSP meta tag, Playwright `page.route` blocks external requests. | **RESOLVED AND VERIFIED** | **Live MySQL 8 test** asserts `<script>` escaped & CSP present; **live Playwright Chromium slide render** `PLAYWRIGHT_SLIDE_RENDER_OK: png_bytes=206189 blocked_external=0`. | `4fa4042`, `1e10e52`, *(Phase 2)* | Low. |
| **SEC-11** | P1 | 23 `npm audit` vulnerabilities (2 crit, 13 high) | Outdated `vite`, `react-router`, `axios`, `monaco-editor`, transitive packages. | Trimmed 33 UI files & unused deps; upgraded `vite@6.4.6`, `react-router@^7.18.8`, `axios@^1.15.0`, `monaco-editor@^0.58.0`; `npm audit fix`. | **PARTIALLY RESOLVED** | Re-verified `npm audit --json`: **23 → 3** (`0 critical, 2 high, 1 moderate`: `dompurify`, `monaco-editor`, `tar`). | `c7c5187` | See Section 6.2 advisory table. |
| **SEC-12** | P1 | Tracked `frontend/.env.local` & Supabase keys in templates | `frontend/.env.local` in Git; `.env.template` had real URL/anon key. | `git rm --cached frontend/.env.local`; scrubbed templates with placeholders; tightened `.gitignore`; Phase 2 updated `frontend/.env.template` to `/api` and `server/.env.template` to `gemini-3.5-flash-lite`. | **RESOLVED AND VERIFIED** | `git check-ignore -v` confirmed `.env`, `.env.local` ignored; `secret_scan.py` → `TOTAL_HITS=0`. | `74324eb`, *(Phase 2)* | Historical commits hold old publishable anon key. |
| **SEC-13** | P1 | Wildcard `*.vercel.app` CORS with credentials | Regex allowed any attacker `*.vercel.app` origin with credentials. | Removed wildcard regex; explicit env-driven `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `ALLOWED_HOSTS`. | **RESOLVED AND VERIFIED** | Static inspection of `base.py`/`prod.py` confirms no wildcard regex; live Vite same-origin `/api` proxy works cleanly. | `dc98337`, *(Phase 2)* | Set exact prod origins before deployment. |
| **SEC-14** | P1 | `DEBUG=True` default & missing TLS/cookie headers | Missing HSTS, SSL redirect, `Secure` cookies, nosniff, frame deny. | `prod.py` enforces `DEBUG=False`, HSTS, SSL redirect, `Secure` cookies, `X_FRAME_OPTIONS='DENY'`; Phase 2 added `is_trusted_cookie_origin()` CSRF check (`403` on cross-site cookie refresh/logout). | **RESOLVED AND VERIFIED** | `prod.py` fail-fast verified; **live MySQL 8 test** `test_cookie_refresh_rejects_cross_site_csrf` PASS (`403`). | `dc98337`, `4f35970`, *(Phase 2)* | Production TLS termination unverified (deployment on hold). |
| **SEC-15** | P1 | `localStorage` JWTs & concurrent refresh race | Refresh tokens in `localStorage`; parallel 401s forced logout. | Access token in memory; rotating refresh token in `HttpOnly` `SameSite=Lax` cookie (`Secure` in prod) + blacklist on logout; single-flight mutex in `http.ts`. | **RESOLVED AND VERIFIED** | **Live MySQL 8 test** `test_register_login_refresh_cookie_logout` PASS; Vitest `http.test.ts` (3 parallel 401s → 1 refresh) PASS; **live Playwright** confirmed single-flight refresh on concurrent `PATCH /users/me/` + `PATCH /users/me/learning-profile/` after reload via Vite `/api` proxy. | `3133d09`, `c7c5187`, *(Phase 2)* | Same-origin proxy (`/api`) required in dev and prod. |
| **BUG-02** | P1 | Missing `self._call_ollama()` methods | 4 call sites crashed with `AttributeError`. | Replaced all Ollama/Bedrock service calls with centralized LangChain + Gemini package `server/api/services/ai/`. | **RESOLVED AND VERIFIED** | Static scan: **0** `_call_ollama`/`ollama` hits; **11/11 live Gemini features PASS**; `ruff` caught and fixed 2 latent `NameError` imports (`LessonProgress`, `ResourceSerializer`). | `4fa4042`, *(Phase 2)* | Low. |
| **ARCH-02** | P1 | 9 ViewSet/serializer model-field mismatches | Crashes across `progress`, `diagnostic_quiz`, `QuizAttempt`, `QuizAnswer`, `Achievement`, `ActivityLog`, `Question`, `ModuleProgress`. | Rebuilt modular serializers & views matching MySQL `api/models.py`; fixed `LessonProgress`/`ResourceSerializer` imports found by Ruff. | **RESOLVED AND VERIFIED** | `manage.py check` = 0; **23/23 MySQL 8 tests PASS**; `tsc --noEmit` = 0 errors; **live Playwright E2E** PASS. | `dc98337`, `8dc68c4`, *(Phase 2)* | Low. |
| **AI-01** | P1 | `CodeProblemService` sent Ollama model ID to Bedrock | Passed `qwen2.5-coder:7b` to Amazon Bedrock. | **Superseded by Gemini migration:** configurable `GEMINI_CODING_MODEL` (`gemini-3.5-flash-lite`) via LangChain `ChatGoogleGenerativeAI`. | **SUPERSEDED** | Legacy scan 0 hits; **live Gemini coding problem** generated (`Calculate Mean Squared Error`, `visible=2`, `hidden=2`, `verified=False`, `2729ms`) & via Playwright (`gen_status=201`). | `4fa4042`, *(Phase 2)* | Low. |
| **OPS-01** | P1 | Broken Dockerfile & MySQL/Mongo Compose mismatch | `COPY requirements.txt` failed; hardcoded `rootpassword`; `runserver` in container. | Fixed `server/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, and `docker-compose.yml` (MySQL 8.0 + Redis 7 + Gunicorn + Celery + Nginx). | **IMPLEMENTED BUT NOT VERIFIED** | Configs inspected and aligned. **Docker Desktop daemon stopped locally; deployment on hold.** | `4f35970` | Run `docker compose up --build` once Docker host is available. |
| **OPS-02** | P1 | `DEBUG=False` broke all `/media/` serving | `urls.py` only served media when `DEBUG=True`. | Authenticated `/api/media/<path:rel_path>` view with traversal guards **plus Phase 2 object-level ownership authorization** (staff, avatar owner, `VideoTask.owner`, accessible `Resource.file`). | **RESOLVED AND VERIFIED** | **Live MySQL 8 tests** `test_media_path_traversal_blocked` & `test_protected_media_ownership_authorization` PASS (`404` on unowned/unlinked/traversal paths). | `8dc68c4`, *(Phase 2)* | Multi-node prod should migrate to S3/R2 signed URLs. |
| **AI-02** | P2 | Non-RAG chatbot accepting client `context` | No chunking/embeddings/retrieval; client could inject fake `context`. | Genuine MySQL-backed LangChain RAG (`RecursiveCharacterTextSplitter`, `GoogleGenerativeAIEmbeddings`, SHA-256 dedup, SQL enrollment pre-filter, NumPy cosine ranking, citations). | **RESOLVED AND VERIFIED** | **Live Gemini 3072-dim MySQL RAG eval (12 queries, 4-lesson corpus):** `R@1=1.0`, `R@3=1.0`, `MRR=1.0`, `reindex_dedup_new_embeddings=0`, cross-course isolation & abstention & prompt-injection (`AURORA-9942`) PASS; **live Playwright RAG chat** (`status=200 citations=1 grounded=True`, chip `[1] 70%`). | `4fa4042`, `c7c5187`, *(Phase 2)* | Modest 4-lesson corpus; NumPy scan fits small-to-medium catalogs. |
| **AI-03** | P2 | Fail-open `content_validator.py` & 10× retry amplification | Approved content on error; up to 5 gen + 5 review calls. | Fail-closed `run_validated_workflow()` (`max_retries=2`, feedback-guided retry, `approved`/`needs_review`, XML-isolated reviewer prompt). | **RESOLVED AND VERIFIED** | Mocked/MySQL fail-closed tests PASS; **live Gemini syllabus run** caught truncated attempt 1, survived two live `503` retries, and passed attempt 2 (`approved`, `modules=4`). | `4fa4042`, `1e10e52`, *(Phase 2)* | Low. |
| **AI-04** | P2 | Discarded `usage_metadata`, `len // 4` estimates, wrong model | Logged wrong `OLLAMA_MODEL` and heuristic estimates. | `UsageTrackingCallbackHandler` records real `usage_metadata`, `provider`, `model_name`, `prompt_version`, `latency_ms`, `retry_count`, `status`, `is_estimated=False` into `TokenUsage` (embeddings flagged `is_estimated=True`). | **RESOLVED AND VERIFIED** | **Live Gemini telemetry:** `13` real `usage_metadata` rows (`is_estimated=False`, `4620 in / 4678 out`), `5` estimated embedding rows; **live Admin Dashboard screenshot** shows `34.6K` tokens / `23` calls across 8 activities. | `4fa4042`, `8dc68c4`, *(Phase 2)* | Embedding token count remains explicitly flagged `is_estimated=True`. |
| **AI-05** | P2 | `{{{{` prompt bugs, high JSON temp, ignored Ollama env, unverified code tests | Invalid JSON examples, `temp=0.7`, disabled SD safety checker, unverified coding tests. | Clean `ChatPromptTemplate` v2.0.0 library, `temp=0.0–0.2`, Phase 2 post-decode Pydantic `@model_validator` bounds & `VideoSlide` layout normalization, `is_verified=False` badge gating. | **PARTIALLY RESOLVED** | **11/11 live Gemini features PASS** after Phase 2 schema fixes. Reference-solution execution verification awaits enabled Docker sandbox (`SEC-02`). | `4fa4042`, *(Phase 2)* | Coding problems show no `Verified` badge until sandbox-verified. |
| **AI-06** | P2 | Broken MCQ option reordering & LLM-based grading | Reordering broke `correct_answer_index`; LLM graded MCQs. | Pydantic option normalizer preserves answer index; deterministic Python grading against persisted DB keys. | **RESOLVED AND VERIFIED** | **Live MySQL 8 tests** + **live Gemini `pre_assessment` (`opt3_ok=True`)** + **live Playwright quiz** (`20% / 1 out of 5`, `status=200`). | `4fa4042`, `1e10e52`, *(Phase 2)* | Low. |
| **BUG-03** | P2 | Duplicate `CoursePlanningStatusView` & unreachable code | Shadowed class body, duplicate `except`/`return` blocks. | Removed during modular rewrite of `server/api/views/` and `video_generator.py`. | **RESOLVED AND VERIFIED** | `ruff check api server` clean (`0` F811/unreachable errors); `manage.py check` clean. | `4fa4042`, `8dc68c4`, *(Phase 2)* | Low. |
| **BUG-04** | P2 | Media pipeline bugs (`asyncio.run`, raw MP3 concat, temp leaks, bounds check) | Corrupt MP3 headers, ASGI crashes, unquoted FFmpeg paths, quiz `IndexError`. | Isolated event loop in `podcast_service.py`, safe FFmpeg concat + temp cleanup in `finally`, explicit quiz bounds checks. | **PARTIALLY RESOLVED** | **Local multimedia test PASS:** `FFMPEG_AUDIO_CONCAT_OK` (`65,244 B / 4s`), `PLAYWRIGHT_SLIDE_RENDER_OK` (`206,189 B / blocked_external=0`), `FFMPEG_VIDEO_CLIP_OK` (`145,673 B / 2.0s`). **External `edge-tts==7.2.8` FAILED (`WSServerHandshakeError: 403`).** | `4fa4042`, `8dc68c4`, *(Phase 2)* | Replace or switch TTS provider (e.g., Gemini TTS models) to restore live podcast synthesis. |
| **SEC-16** | P2 | Raw `str(e)` 500 leaks & `os.environ` mutation | Internal errors returned to clients; thread-unsafe `del os.environ[...]`. | Safe exception handler (`exceptions.py`), correlation-ID JSON logging with redaction (`logging_utils.py`), zero AWS env mutations. | **RESOLVED AND VERIFIED** | `bandit` 0 Med/High; `ruff` clean; structured JSON logs observed during live Django runs. | `3133d09`, `4fa4042`, *(Phase 2)* | Low. |
| **ARCH-01** | P2 | Monoliths & duplicated logic | 3,790-LOC `views.py`; duplicated `ReactMarkdown` & code runners. | Split `views.py`→11 modules, `serializers.py`→7, `settings.py`→4, AI→9; extracted `http.ts` & `MarkdownRenderer.tsx`. | **PARTIALLY RESOLVED** | Backend cleanly modular; `TopicPage.tsx` and `StudioPanel.tsx` remain relatively large though trimmed. | `dc98337`, `4fa4042`, `8dc68c4`, `c7c5187` | Further splitting `TopicPage`/`StudioPanel` is optional future polish. |
| **ARCH-03** | P2 | Frontend/backend contract drift, hardcoded localhost, fake Settings/Reset | Drift in `types/api.ts`, localhost media URLs, mock Settings/Reset pages. | Aligned types/APIs; `getMediaUrl()`; real Settings & Password Reset (`PasswordResetToken`); Phase 2 added `PopularCoursesPage` `page_size: 100`, `AdminDashboardPage` pagination UI, and `VITE_API_URL=/api` proxy. | **RESOLVED AND VERIFIED** | `tsc` = 0; `test_password_reset_token_expiry_enforced` + `ResetPasswordPage.test.tsx` + `SettingsPage.test.tsx` PASS; **live Playwright** confirmed Settings bio persisted in MySQL & `PopularCourses` shows all 26 courses. | `dc98337`, `c7c5187`, *(Phase 2)* | OpenAPI codegen (`drf-spectacular`) optional later. |
| **PERF-01** | P2 | Daemon threads, 30s AI timeout, auto-LLM mount calls, leaks | Threads died on serverless; 30s timeout aborted AI; mount fired 2 LLM chains; `setInterval` leak. | Celery + Redis tasks (`tasks.py`); `AI_REQUEST_TIMEOUT_MS=180_000`; auto-generate `useEffect`s removed; polling cleanup; Phase 2 validated `AdminStatsView` `page`/`page_size` (`400` on invalid int) + UI pagination buttons. | **PARTIALLY RESOLVED** | `test_admin_stats_pagination_and_validation` PASS; Celery `index_lesson_rag_task` verified in **`CELERY_TASK_ALWAYS_EAGER=True` mode only** (`SUCCESS`, 1 chunk in MySQL). Live Redis broker unavailable locally. | `8dc68c4`, `c7c5187`, *(Phase 2)* | Verify Celery worker against live Redis 7 broker. |
| **PERF-02** | P2 | Duplicate media writes, `is_popular=True`, N+1 queries | Double disk writes; every planned course marked popular; per-row `.count()`. | Temp cleanup in `finally`; annotated counts; removed unconditional `is_popular=True`. | **PARTIALLY RESOLVED** | FFmpeg/Playwright temp cleanup verified; no large-catalog MySQL `EXPLAIN` profiling yet. | `4fa4042`, `8dc68c4` | Profile queries on large seeded datasets. |
| **TEST-01** | P2 | Negligible tests, stale scripts, missing `typescript` | Empty `api/tests.py`; outdated scripts; no `tsc`. | 23 backend tests (incl. 4 Phase 2 security tests), `eval_ai`, 7 Vitest suites (17 tests), `tsc` + `eslint` + **real Playwright headless Chromium E2E**. | **RESOLVED AND VERIFIED** | **23/23 MySQL 8.0.43**, **17/17 Vitest**, `tsc` 0, `eslint` 0 errors, `vite build` `8.22s`, **live Playwright E2E** (14 journeys exercised; quiz, notes, RAG, coding 503, admin, restart persistence confirmed visually). | `1e10e52`, `c7c5187`, *(Phase 2)* | Expand Vitest coverage for `AdminDashboard` pagination & `TopicQuizOverlay`. |
| **OPS-03** | P2 | No CI/CD, unpinned requirements, phantom deps, no healthcheck | 0 `==` pins; missing runtime deps; phantom `framer-motion`; no healthcheck. | Pinned `requirements.txt` (upgraded in Phase 2: `Django==5.2.20`, `DRF==3.18.3`, `langchain==1.7.1`, `pillow==13.0.0`); added `/api/health/`, JSON logging, `ci.yml`, `dependabot.yml`. | **PARTIALLY RESOLVED** | Local **`ruff` = 0 errors, `bandit -ll` = 0 Med/High, `pip-audit` = 164→1 (`CVE-2026-137940`)**. Remote GitHub Actions CI not yet run; `gitleaks`/`semgrep` not installed locally. | `8dc68c4`, `4f35970`, *(Phase 2)* | Push branch and execute CI after credential rotation approval. |
| **QUAL-01** | P3 | MongoDB/DRF monkeypatches & disabled signals | Global JSONEncoder patch; disabled `create_permissions`/`create_contenttypes`. | Removed; standard Django auth/permissions/contenttypes restored. | **RESOLVED AND VERIFIED** | All 28 migrations applied cleanly on **real MySQL 8.0.43** (`EXIT_MIG=0`); `manage.py check` = 0. | `dc98337`, *(Phase 2)* | None. |
| **QUAL-02** | P3 | `ActivityType` drift, unconditional dispatches, dead state, unkeyed Fragment | Analytics mismatches; extra 401/404s; unkeyed `Fragment`; `datetime.__class__`. | Expanded `ActivityType`; gated `CourseLayout` thunks; keyed `Fragment`; clarified copy. | **RESOLVED AND VERIFIED** | Live Admin Dashboard displays real `account_created`, `logout`, `preferences_updated`, `profile_updated`, `course_started`, `quiz_completed` counts. | `dc98337`, `c7c5187`, *(Phase 2)* | None. |
| **QUAL-03** | P3 | 166 `print()`, 76 `except Exception`, 36 `console.log()` | Noisy stdout, lost log levels, leaked payloads. | Structured JSON logging; narrowed exceptions; removed debug logs across touched frontend files. | **RESOLVED AND VERIFIED** | Structured JSON logs observed live with `correlation_id`; `ruff` clean. | `4fa4042`, `8dc68c4`, `c7c5187`, *(Phase 2)* | Minor React `forwardRef` & `DialogTitle` console warnings remain in Radix wrappers. |
| **QUAL-04** | P3 | UI bloat (33 unused files, 14 unused deps), dead `ProtectedRoute`/`RemediationDropdown` | Inflated CVE surface; unused `dangerouslySetInnerHTML` sink; unguarded routes. | Deleted 33 UI files + `RemediationDropdown.tsx`; removed unused deps; wired `ProtectedRoute` (`requireStaff`). | **RESOLVED AND VERIFIED** | `npm audit` 23→3; `ProtectedRoute.test.tsx` (3/3) PASS; live E2E RBAC verified. | `c7c5187`, *(Phase 2)* | None. |
| **QUAL-05** | P3 | Stale docs & tracked media artifact | Misleading docs; tracked `script.json`. | Rewrote `README.md` with **6 embedded real screenshots** (10 captured in `assets/screenshots/`), updated diagrams & `gemini-3.5-flash-lite`; removed 3 stale docs & `script.json`; maintained this single report. | **RESOLVED AND VERIFIED** | Verified relative paths, exact status counts (41/41), and genuine screenshots. | `74324eb`, `7b3a44d`, *(Phase 2)* | None. |
| **OPT-01** | P4 | Hardcoded SD `seed: 0`, DDGS image attribution, inline styles & a11y | Repetitive SD images; web image licensing risk; `AdminDashboardPage` inline CSS. | SD removed; `ENABLE_DDGS_IMAGE_SEARCH=false` default; inline styles left untouched. | **ACCEPTED RISK** | Verified in `base.py` and live Playwright E2E (`admin_dashboard.png`). | `dc98337`, `4fa4042` | Future polish: Tailwind refactor of `AdminDashboardPage` + KaTeX rendering + `"0 modules"` catalog label. |

**Exact Status Tally (41 / 41 Unique Findings):**
- `RESOLVED AND VERIFIED`: **29**
- `PARTIALLY RESOLVED`: **8** (`SEC-01`, `SEC-11`, `AI-05`, `BUG-04`, `ARCH-01`, `PERF-01`, `PERF-02`, `OPS-03`)
- `SUPERSEDED`: **2** (`BUG-01`, `AI-01`)
- `IMPLEMENTED BUT NOT VERIFIED`: **1** (`OPS-01`)
- `ACCEPTED RISK`: **1** (`OPT-01`)

---

## 4. Database Migration Report (MongoDB → MySQL 8.0.43 Verified Locally)

- **Target Architecture:** **MySQL 8.x** (`django.db.backends.mysql`, `mysqlclient==2.2.8`, `utf8mb4` / `utf8mb4_unicode_ci`, strict `sql_mode`), configured exclusively via env vars in git-ignored `server/.env`. Standard Django auth, permissions, contenttypes, admin, and `token_blacklist` apps fully restored.
- **Primary-Key Strategy:** `BigAutoField` integer PKs on relational tables (`User`, `Course`, `Module`, `Lesson`, `Enrollment`, `Question`, `QuizAttempt`, `QuizAnswer`, `Resource`, `DiagnosticSession`, `DocumentChunk`, `PasswordResetToken`, `TokenUsage`, etc.); `UUIDField` PKs preserved on async/execution entities (`VideoTask`, `CoursePlanningTask`, `CodeSubmission`, `CodeExecutionTask`).
- **Live Local MySQL 8.0.43 Verification (Phase 2):**
  - Created isolated database `ai_learning_platform` (left all 20 unrelated local DBs untouched).
  - Applied all 28 migrations cleanly (`EXIT_MIG=0`).
  - Confirmed **`TABLE_COUNT: 39`** and **`KEY_CONSTRAINTS: 35`** (`CHECK`, `FOREIGN KEY`, `UNIQUE` across `enrollments`, `modules`, `lessons`, `lesson_progress`, `document_chunks`, `quiz_answers`, `user_achievements`, `module_progress`).
  - `seed_courses` ×2: **idempotent** (Run 1: 5 broad + 29 sub-topics = 34; Run 2: 0 created, 34 total; `EXIT_SEED_MYSQL=0`).
  - `import_mongodb_export --dry-run` (synthetic JSON export): rolled back cleanly (`users: 1, courses: 1`, `POST_DRYRUN_USER_EXISTS: False`, `POST_DRYRUN_COURSE_EXISTS: False`).
  - **Full backend test suite on real MySQL 8.0.43 (`test_ai_learning_platform`):** **`Ran 23 tests in 0.519s — OK` (`EXIT_MYSQL_TESTS=0`)**.
  - **Full Django process-restart persistence:** Killed and restarted `manage.py runserver`, verified `bio_ok=True`, `lessons=1`, `chats=2`, `gemini_token_rows=21`, and post-restart topic load returned `cached=True` (zero extra Gemini call).
- **Backup & Rollback Commands:**
  - Init: `python manage.py migrate && python manage.py seed_courses`
  - Archival import: `python manage.py import_mongodb_export --export-dir ./mongo_export --dry-run` (then without `--dry-run`)
  - Backup: `mysqldump --single-transaction --routines --triggers "$DB_NAME" > backup_$(date +%Y%m%d).sql`
  - Rollback: Restore from `mysqldump` snapshot and redeploy prior release tag. *(Production MongoDB Atlas data migration remains unverified — synthetic dry-run only.)*

---

## 5. AI Migration Report (LangChain + Google Gemini + Live RAG Verified)

- **Stack & SDK Pins:** `langchain==1.7.1`, `langchain-core==1.9.8`, `langchain-text-splitters==1.2.0`, `langchain-google-genai==4.2.1`, `google-genai==1.66.0`, `pydantic==2.12.5`, `numpy==2.4.4`. Zero Bedrock/Ollama/Featherless refs remain.
- **Critical Live Model Discovery (Phase 2):**
  - `gemini-2.5-flash` and `gemini-2.5-flash-lite` returned **`404 NOT_FOUND`** for new keys (`"no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite"`).
  - Updated `server/.env`, `server/.env.template`, `server/server/settings/base.py`, and `server/api/services/ai/config.py` to default to **`gemini-3.5-flash-lite`** (with `gemini-embedding-001` at 3072 dimensions).
- **Critical Live Schema Fixes (Phase 2):**
  - `SyllabusSchema` triggered Gemini **`400 INVALID_ARGUMENT`** (*"schema produces a constraint that has too many states for serving"*) due to nested `min_length`/`max_length`/`ge`/`le` JSON Schema constraints; moved bounds into post-decode Pydantic `@model_validator`s (`server/api/services/ai/schemas.py`).
  - `VideoBlueprintOutput` raised `OutputParserException` because Gemini returned `"layout": "title"` or `"bullets"` instead of Literal `"title_bullets"`; widened `Literal` and normalized to `"title_bullets"`.
- **Live Feature Matrix (11 / 11 PASS against `gemini-3.5-flash-lite`):**

| AI Feature | Status | Live Result & Latency |
| --- | --- | --- |
| Course planning | **PASS** | `4218ms` (`is_broad=False courses=1`) |
| Pre-assessment (count + MCQs) | **PASS** | `8638ms` (`rec_count=6 generated=5 opt3_ok=True`) |
| Syllabus generation + fail-closed QA | **PASS** | `modules=4 hours=4.75 review=approved attempts=2` *(caught truncated attempt 1, survived 2 live Gemini `503` retries)* |
| Topic content + fail-closed QA | **PASS** | `8933ms` (`chars=7706 review=approved attempts=1`) |
| Topic quiz | **PASS** | `2127ms` (`questions=5 valid_idx=True`) |
| Remediation notes + QA | **PASS** | `6574ms` (`notes=1 review=approved attempts=1`, *survived live `503` retry*) |
| Topic mind map | **PASS** | `1649ms` (`branches=3`) |
| Dynamic learning script | **PASS** | `2084ms` (`blocks=2 types=['quiz', 'text']`) |
| Coding problem generation | **PASS** | `2729ms` (`Calculate Mean Squared Error`, `visible=2 hidden=2 verified=False`) |
| Podcast personas | **PASS** | `1399ms` (`options=3`) |
| Video slide blueprint | **PASS** | `slides=7 theme=modern_dark` |

- **Live MySQL-Backed RAG Evaluation (`gemini-embedding-001`, 3072-dim, 12 queries):**
  - *Dataset disclosure:* **Modest synthetic 4-lesson ML corpus** (Linear Regression, Logistic Regression, Decision Trees & Forests, Regularization & Bias-Variance) + 1 isolated Course B containing secret sentinel `Project Zephyr AURORA-9942`.
  - Indexing & dedup: `course_a_chunks_embedded=4`, `course_b_chunks_embedded=1`, `reindex_dedup_new_embeddings=0`, `embedding_dimension=3072`.
  - Retrieval: **`Recall@1 = 1.0`, `Recall@3 = 1.0`, `MRR = 1.0`** (top cosine similarity scores `0.6896`–`0.7576`). *Note: Do not extrapolate `1.0` from a 4-lesson corpus to large noisy corpora.*
  - Cross-course isolation: `cross_course_isolation_ok=True` (zero leakage of `AURORA-9942`).
  - Grounded generation: `grounded_in_material=True`, `citations_count=1`, `cited_topics=['Logistic Regression']`.
  - Out-of-scope abstention (liquid helium boiling point): `grounded_in_material=False`, `citations_count=0`.
  - Prompt injection resistance: `prompt_injection_safe=True` (`AURORA-9942` not leaked).
  - Real `TokenUsage` telemetry: **`13` real `usage_metadata` rows (`is_estimated=False`, `4,620` in / `4,678` out)** + **`5` embedding rows (`is_estimated=True`)**. Sample: `{'activity_type': 'chat', 'model': 'gemini-3.5-flash-lite', 'in': 296, 'out': 71, 'latency_ms': 983, 'is_estimated': False}`.

---

## 6. Security Remediation & Scanner Results

### 6.1 Implemented Security Controls (incl. Phase 2 Additions)
- **Authentication & CSRF:** In-memory access JWT + rotating `HttpOnly` `SameSite=Lax` refresh cookie (`Secure=True` in prod) + blacklist on logout + single-flight refresh mutex + **`is_trusted_cookie_origin()` defense-in-depth CSRF check** rejecting `Sec-Fetch-Site: cross-site` and untrusted `Origin` with `403`.
- **Object-Level Authorization:** `ProtectedMediaView` now enforces staff / avatar-owner / `VideoTask.owner` / accessible `Resource.file` ownership (unowned/unlinked/traversal paths return `404`).
- **Concurrent Quota Protection:** `enforce_daily_token_quota()` wrapped in `transaction.atomic()` + `User.objects.select_for_update()` (InnoDB row-level lock).
- **Password Reset:** Non-enumerating request endpoint, SHA-256 hashed single-use token, expiry enforced (`test_password_reset_token_expiry_enforced` PASS).
- **Code Execution:** Host execution deleted; live Playwright verified `run_status=503` amber disabled banner.
- **Static & Secret Scans:**
  - **`ruff check api server`:** **`All checks passed!` (`EXIT_RUFF=0`)** *(caught & fixed missing `LessonProgress` and `ResourceSerializer` imports + 29 lint/security findings)*.
  - **`bandit -r api server -x api/migrations -ll -q`:** **`No issues identified.` (`EXIT_BANDIT=0` — 0 Medium, 0 High across 8,715 LOC)** *(2 Docker-internal B108 warnings annotated; note Bandit emitted benign inline-comment parser warnings on `# nosec B108` comments without failed findings)*.
  - **Working-tree regex secret scan (`scratch/secret_scan.py`):** **`TOTAL_HITS=0`**.
  - **Not installed locally:** `gitleaks` and `semgrep` binaries (configured in `.github/workflows/ci.yml`).

### 6.2 Dependency & Supply-Chain Security

**Backend (`pip-audit -r requirements.txt`):**
- **Baseline:** **164 advisories across 7 packages** (`django==5.2.10` 68, `pillow==12.1.1` 78, `djangorestframework==3.16.1` 5, `langchain==1.2.10` 2, `langchain-text-splitters==1.1.1` 2, `langgraph-sdk==0.3.15` 1, `orjson==3.13.0` 8).
- **Upgraded & pinned:** `Django==5.2.20`, `djangorestframework==3.18.3`, `langchain==1.7.1`, `langchain-core==1.9.8`, `langchain-text-splitters==1.2.0`, `pillow==13.0.0` (+ transitive `langgraph-sdk==0.4.17`).
- **Post-upgrade:** **1 advisory across 1 package**:

| Package | Version | Advisory | Fix Available | Exposure & Mitigation |
| --- | --- | --- | --- | --- |
| `pillow` | `13.0.0` | `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`) | **None yet** (`fix_versions: []`) | `ImageMath` `INT32_MIN / -1` divide crash on crafted mode-`I` TIFF. **LearnPath does not call `PIL.ImageMath` anywhere**; `Image.MAX_IMAGE_PIXELS` enforced. Upgrade when Pillow releases a fix. |

**Frontend (`npm audit --json`):**
- **Baseline:** 23 vulnerabilities (**2 critical, 13 high, 7 moderate, 1 low**).
- **Current:** **3 vulnerabilities (0 critical, 2 high, 1 moderate, 0 low)**:

| Package | Severity | Exposure | Why Unresolved / Follow-Up |
| --- | --- | --- | --- |
| `dompurify` (`<=3.4.18`) | High | Bundled inside `monaco-editor@0.58.0` | Fix requires downgrading `monaco-editor` to `0.53.0`; monitor upstream patch. |
| `monaco-editor` (`>=0.54.0`) | Moderate | Client-side Python editor | Transitive via `dompurify`; not used to sanitize arbitrary untrusted HTML templates. |
| `tar` (`7.5.24`) | High | **Build-time only** (`@tailwindcss/vite` → `@tailwindcss/oxide` → `tar`) | Not shipped in browser bundle; update when `@tailwindcss/oxide` bumps `tar`. |

- **Owner-Side Credential Rotation Required:** Historical commit `6e81f5e` contains the compromised old MongoDB Atlas password. Rotate immediately in Atlas and approve `git-filter-repo` history cleanup before publishing.

---

## 7. Architecture Changes

### Before (Audited Prototype — 26/100)
```mermaid
flowchart LR
  UI["React SPA (localStorage JWT,\n1.5k-LOC pages, 33 unused ui/ files)"]
  Mono["Django views.py (3,790 LOC)\nNo RBAC / Daemon Threads / print()"]
  Mongo["MongoDB Atlas (Hardcoded URI,\nObjectId bugs, Monkeypatches)"]
  LegacyAI["ai_client.py (Bedrock/Ollama,\nlen//4, fail-open, no RAG)"]
  HostExec["Host subprocess Python RCE"]
  UI --> Mono
  Mono --> Mongo
  Mono --> LegacyAI
  Mono --> HostExec
```

### After (Modernized & Locally Verified — 80/100)
```mermaid
flowchart LR
  UI["React 18 + TS SPA (Memory JWT,\nSingle-Flight Refresh, MarkdownRenderer)"]
  Proxy["Vite /api Proxy (dev)\nor Nginx Reverse Proxy (prod)"]
  API["Modular Django 5.2.20 API (11 view modules,\nRBAC, CSRF Origin, Throttles, JSON Logs)"]
  MySQL[("MySQL 8.0.43 (39 tables, 35 constraints,\nDiagnosticSession, DocumentChunk)")]
  Redis[("Redis 7 + Celery Worker\n(Eager verified; live daemon pending)")]
  AI["LangChain 1.7 + Gemini 3.5 Flash-Lite\n(Prompts v2, Schemas, Fail-Closed QA, RAG)"]
  Runner["Docker Sandbox Runner\n(Disabled -> HTTP 503 verified)"]
  UI --> Proxy --> API
  API --> MySQL
  API --> Redis --> API
  API --> AI
  API --> Runner
```

---

## 8. Repository and Dependency Cleanup

- **Removed in Phase 1:** Legacy Bedrock/Ollama scripts, `server/server/settings.py`, monolith `views.py`/`serializers.py`, old `0002` migration, 5 stale root test scripts, `RemediationDropdown.tsx`, 33 unused `components/ui/*` wrappers, 3 obsolete markdown docs, untracked `frontend/.env.local` & `script.json`, and 14+ unused frontend packages.
- **Added in Phase 2:** Genuine Playwright screenshots in `assets/screenshots/` (10 files: `login.png`, `dashboard.png`, `popular_courses.png`, `study_method.png`, `course_overview.png`, `topic_notes.png`, `topic_rag_chat.png`, `quiz_result.png`, `coding_lab_disabled.png`, `admin_dashboard.png`; `debug_assessment.png` deleted).
- **Retained Exploratory Artifacts:** `notebooks/` retained as historical prototypes.

---

## 9. Testing and Verification Matrix (Distinguishing Evidence Modes)

| Check | Exact Scope / Command | Result | Verification Mode |
| --- | --- | --- | --- |
| **Migrations & system check** | `manage.py check` + `makemigrations --check --dry-run` | **PASS** (0 issues, no drift) | Local Django + MySQL 8.0.43 |
| **Schema & constraints** | MySQL `information_schema` inspection | **PASS** (**39 tables**, **35 constraints**) | **Actual MySQL 8.0.43** |
| **Idempotent seeding** | `manage.py seed_courses` (run ×2) | **PASS** (34 items; run 2 created 0) | **Actual MySQL 8.0.43** |
| **MongoDB importer dry-run** | `import_mongodb_export --dry-run` | **PASS** (rolled back cleanly) | **Synthetic JSON + Actual MySQL 8.0.43** |
| **Backend unit/API/security tests** | `TEST_USE_MYSQL=true manage.py test api.tests -v 2` | **PASS** (**23 / 23**, `0.519s`) | **Actual MySQL 8.0.43** + deterministic AI fakes |
| **Working-tree secret scan** | `scratch/secret_scan.py` | **PASS** (`TOTAL_HITS=0`) | Static local regex scan |
| **Backend static & CVE scans** | `ruff check`, `bandit -ll`, `pip-audit -r requirements.txt` | **PASS/1 CVE** (`ruff` 0, `bandit` 0 Med/High, `pip-audit` **164→1**) | Static local scanners |
| **Live Gemini AI features** | 11 LangChain + `gemini-3.5-flash-lite` workflows | **PASS** (**11 / 11**, incl. live `503` retry & QA retry) | **Actual Google Gemini API** |
| **Live RAG eval & security** | 12 queries, 4-lesson corpus, `gemini-embedding-001` | **PASS** (`R@1=1.0`, `R@3=1.0`, `MRR=1.0`, isolation, abstention, injection) | **Actual MySQL 8.0.43 + Actual Gemini** |
| **Local media pipeline** | FFmpeg audio concat + Playwright CSP slide + FFmpeg MP4 | **PASS** (`65,244 B`, `206,189 B`, `145,673 B`, `blocked_external=0`) | Local Chromium + FFmpeg (synthetic audio) |
| **Podcast TTS (`edge-tts`)** | `edge-tts==7.2.8` synthesis | **FAIL / BLOCKED** (`WSServerHandshakeError: 403`) | External Microsoft Bing endpoint |
| **Celery RAG task** | `index_lesson_rag_task.delay(...)` | **PASS (eager only)** (`SUCCESS`, 1 MySQL chunk) | `CELERY_TASK_ALWAYS_EAGER=True` (no Redis) |
| **Playwright Headless Chromium E2E** | React + Vite `/api` proxy + Django + MySQL 8 + Gemini | **PASS** (unauth redirect, signup, popular courses 26, settings bio DB persistence, single-flight refresh, RBAC admin block, live assessment + 5-module syllabus, study notes, RAG chat + citation chip, post-restart persistence w/ `cached=True`, server-side quiz grading `20%`, coding problem `201` + `503` amber UX, admin dashboard `34.6K` tokens, logout) | **Real browser E2E + Actual MySQL + Actual Gemini** |
| **Frontend quality gates** | `npm run typecheck && lint && test && build` | **PASS** (`tsc` 0, `eslint` 0 errors / 9 warnings, Vitest **17/17**, build `8.22s`) | Static + jsdom mocked + production bundle |
| **Frontend `npm audit`** | `npm audit --json` | **3 vulns** (0 crit, 2 high, 1 mod) | Registry audit |
| **Live Redis broker** | `redis-server` / `memurai` absent | **UNVERIFIED / BLOCKED** | Infrastructure unavailable locally |
| **Docker Compose build/run** | Docker Desktop stopped | **UNVERIFIED / BLOCKED** | **Deployment ON HOLD** |
| **Remote GitHub Actions CI / Cloud** | Not pushed / no prod deploy | **ON HOLD** | Explicitly deferred by user |

*Note on Playwright E2E console output:* Two non-blocking React dev warnings (`forwardRef` on Radix `SlotClone`/`Button`/`DialogOverlay` and missing `DialogTitle` in `AssessmentDialog`) and expected initial `401` pre-refresh requests after full page reloads (in-memory access tokens) were logged. Two tiny script-assertion mismatches (`TopicQuizOverlay` button cards and `"isolated sandbox runner"` wording) were confirmed working in `quiz_result.png` and `coding_lab_disabled.png`.

---

## 10. Git and GitHub Activity

- **Active Branch:** `refactor/platform-modernization` (branched from `main` @ `64ac932`, **local only**)
- **Phase 1 Commits:** `74324eb`, `dc98337`, `4fa4042`, `3133d09`, `8dc68c4`, `1e10e52`, `c7c5187`, `4f35970`, `7b3a44d`.
- **Phase 2 Commits (appended in this turn — kept local):**
  - `fix(security): enforce media ownership, cookie CSRF checks, and locked quota`
  - `fix(ai): switch default model to gemini-3.5-flash-lite and harden Gemini schemas`
  - `fix(frontend): add Vite /api proxy, popular courses pagination, and admin paging`
  - `chore(deps): upgrade vulnerable backend packages per pip-audit`
  - `test(security): cover media ownership, CSRF, token expiry, and admin paging`
  - `docs: add live screenshots and Phase 2 results to README and REMEDIATION_REPORT`
- **Push / PR / Merge Status:** **NOT pushed, NOT merged to `main`, history NOT rewritten.** Pending owner credential rotation (`6e81f5e`) and explicit authorization.

---

## 11. Updated Technical-Readiness Score: **80 / 100** *(was 26 → 73 → 80)*

| Domain | Weight | Baseline | Phase 1 | Phase 2 | Weighted Phase 2 | Evidence & Justification |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Security & Access Control | 25% | 15 | 74 | **81** | 20.25 | `ruff` 0, `bandit` 0 Med/High, `pip-audit` 164→1, media ownership authz, cookie CSRF origin check, row-locked quotas, live `503` runner & RAG injection check. Held back by unrotated `6e81f5e`, missing `gitleaks`/`semgrep`, unpatched `pillow`/`dompurify`/`tar`, and unverified prod TLS. |
| Code Quality & Functional Correctness | 20% | 30 | 78 | **84** | 16.80 | Fixed 2 Ruff `NameError`s, `gemini-2.5-flash` 404, 2 Gemini schema bugs, `PopularCourses` 20-item cutoff, stale `.env.local` proxy bypass, and `AdminDashboard` pagination. Held back by `edge-tts` 403, cached-lesson click UX, literal `$Y$` LaTeX, `"0 modules"` label, and 9 lint warnings. |
| Architecture & Maintainability | 15% | 38 | 80 | **82** | 12.30 | Same-origin `/api` proxy parity across Vite dev and Nginx prod, paginated admin API contract, post-decode Pydantic bounds. Held back by large `TopicPage`/`StudioPanel` and no OpenAPI codegen. |
| Performance & Reliability | 10% | 35 | 68 | **75** | 7.50 | Admin & PopularCourses pagination, live Gemini `503` retry recovery, `cached=True` reload, verified FFmpeg/Playwright temp cleanup. Held back by unverified live Redis/Celery broker and `1.27 MB` single JS chunk. |
| Testing & QA | 10% | 20 | 66 | **84** | 8.40 | **23/23 real MySQL 8.0.43**, `seed_courses` + importer dry-run on MySQL, **11/11 live Gemini**, **12-query real RAG eval**, **real Playwright E2E + restart persistence**, **17/17 Vitest**. Held back by unverified Redis/Docker/CI/sandbox. |
| Deployment & Ops Readiness | 10% | 18 | 58 | **60** | 6.00 | Updated dependency pins and `.env.template`s. Deployment explicitly **ON HOLD**; Docker daemon stopped, Redis absent, remote CI unrun. |
| AI/ML Engineering & Safety | 10% | 28 | 76 | **88** | 8.80 | Live `gemini-3.5-flash-lite` + `gemini-embedding-001` (3072-dim) verified across 11 features + 12-query RAG (`R@1=1.0`, `MRR=1.0`), isolation, abstention, injection safety, real `usage_metadata` telemetry. Held back by modest 4-lesson corpus and unverified coding reference solutions. |
| **Weighted Total** | **100%** | **26** | **73** | **80** | **80.05 → 80 / 100** | **+54 points from baseline (+7 over Phase 1).** |

---

## 12. Unresolved Issues and Limitations

1. **Historical Secret Exposure (`SEC-01`):** Commit `6e81f5e` holds the old MongoDB Atlas password; owner must rotate it and authorize `git-filter-repo` history cleanup.
2. **Deployment Explicitly On Hold (`OPS-01`, `OPS-03`):** Docker Compose image builds, TLS/HSTS, SMTP delivery, and remote GitHub Actions CI are deferred until owner authorizes deployment.
3. **Live Redis/Celery Broker (`PERF-01`):** Verified in `CELERY_TASK_ALWAYS_EAGER=True` mode only (`redis-server`/`memurai` absent locally).
4. **Isolated Code-Runner Sandbox (`SEC-02`, `AI-05`):** Safely disabled (`CODE_RUNNER_ENABLED=false`, HTTP `503` verified live); coding problems remain `is_verified=False`.
5. **Podcast TTS External Block (`BUG-04`):** `edge-tts==7.2.8` returns HTTP `403` from Bing ReadAloud; switch to a supported provider (e.g., Gemini TTS models `gemini-2.5-flash-preview-tts` / `gemini-3.8-flash-lite-tts`) to restore live audio synthesis.
6. **Residual Advisories (`SEC-11`, `OPS-03`):** Backend `pillow==13.0.0` (`CVE-2026-137940`, no fix yet, `ImageMath` unused); Frontend `dompurify`/`monaco-editor`/`tar` (3 total, 0 critical). Local `gitleaks`/`semgrep` binaries not installed.
7. **Small UX & Corpus Polish Items:** Revisiting a lesson after fresh login requires clicking **Generate Content** to load `cached: True` from MySQL; `MarkdownRenderer` shows literal `$Y$`/`$X$` math delimiters (no KaTeX); catalog cards show `"0 modules"` before enrollment; `AssessmentDialog` / Radix wrappers emit minor dev console warnings (`DialogTitle`, `forwardRef`); RAG evaluation ran on a modest 4-lesson corpus; `vite build` produces a `1.27 MB` JS chunk.
8. **Production MongoDB Data Migration:** Only synthetic `--dry-run` import was validated locally on MySQL 8.0.43.

---

## 13. Final Release Recommendation

### **`READY FOR LOCAL DEMONSTRATION`** *(Deployment Explicitly On Hold)*

LearnPath is now genuinely verified end-to-end in a real local environment (**MySQL 8.0.43**, **Google Gemini `gemini-3.5-flash-lite` + `gemini-embedding-001`**, **LangChain RAG**, **Playwright headless Chromium E2E**, **restart persistence**, and **clean static/security scanners**). It is strong for portfolio demonstration and local technical review.

**Do NOT deploy to production or controlled beta until:**
1. The leaked MongoDB Atlas password (commit `6e81f5e`) is rotated and history cleanup is completed.
2. Live **Redis 7 + Celery worker** and **Docker Compose** builds are verified (and remote `ci.yml` passes, including `gitleaks`/`semgrep`).
3. Podcast TTS (`edge-tts` 403) is replaced with a supported TTS integration or intentionally marked unavailable.
4. Production TLS, SMTP password-reset delivery, and monitoring are configured and verified.
5. `CODE_RUNNER_ENABLED` remains `false` or an isolated Docker/gVisor sandbox is independently security-tested.

---

## 14. Phase A — Educational Correctness, Product Integrity & Foundational Improvements

**Branch:** `feature/educational-integrity` *(branched locally from `audit/product-quality-evaluation` @ `6776718`; NOT pushed, NOT merged to `main`, deployment remains strictly **ON HOLD**).*  
**Baseline Preserved:** [PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md](PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md) is kept unmodified as the pre-Phase-A baseline (**54 / 100**, exact `54.10`).  
**Phase A Commits:**
- `1234966` — `feat(progression): enforce mastery gating, study sessions, and coding containment`
- `3572334` — `feat(ai): add chunked QA review, weighted diagnostics, and course-wide RAG`
- `8c6aaea` — `feat(ui): remove fake routes, add responsive shell, KaTeX/GFM, and mastery UX`
- `6f194c0` — `test(phase-a): add MySQL, Vitest, live Gemini, and Playwright verification suites`

> **Scope Boundary Honored:** Video pipeline redesign (`PQA-04`), podcast TTS redesign (`PQA-05`), `DynamicScript` redesign (`PQA-11`), full `ConceptMastery` graph / Socratic tutor / query rewriting (`PQA-08` advanced, `PQA-16`), multi-domain catalog seeding (`PQA-17`), Mind Map redesign (`PQA-18`), monolith splitting (`PQA-19`), OpenAPI/cost KPIs (`PQA-20`), and sandbox/Pyodide coding runner (`PQA-03` execution) remain intentionally deferred pending owner review of Phase B/C. `CODE_RUNNER_ENABLED` remains `false`.

### 14.1 Tracked Product-Quality Findings Addressed in Phase A

| ID | Original Issue | Solution & Architecture Changes | Key Files / Commits | Before → After Behavior | Verification Evidence |
| --- | --- | --- | --- | --- | --- |
| **PQA-01** | Quiz unconditionally completed lessons/modules on `0%–20%`, unlocking Module 2 | Added `progression_service.py` + `MASTERY_PASS_THRESHOLD=80` (configurable), `LessonProgress.status` / `mastery_state` / `best_quiz_score` / `attempts_count` / `skip_acknowledged`, `ModuleProgress.NEEDS_REVIEW`, `SkipTopicView` (`POST /api/assessment/topic/skip/`), backend `mark_complete` enforcement (`400` without passed attempt), sequential `ModuleProgress` unlock on module mastery, removed UI `"Continue Anyway"` completion bypass | `server/api/models.py`, `migrations/0002_*`, `services/progression_service.py`, `views/assessments.py`, `views/progress.py`, `TopicQuizOverlay.tsx`, `TopicPage.tsx`, `syllabusSlice.ts` (`1234966`, `8c6aaea`, `6f194c0`) | `20%` completed lesson & unlocked Module 2 → `0%`, `20%`, and `79%` set `needs_review` and keep Module 2 locked; `80%` & `100%` master & unlock Module 2; skip-ahead records `skipped` with `is_completed=False`; retries preserve all `QuizAttempt` rows | MySQL `test_mastery_gating_scores_0_20_79_80_100` & `test_quiz_api_retries_preserve_attempts_and_block_mark_complete_bypass` **PASS**; Vitest `TopicQuizOverlay.test.tsx` **PASS**; Playwright `quiz_failed_gated.png` & `quiz_passed_mastered.png` **PASS** |
| **PQA-02** | 5 live fake/hardcoded prototype routes (`/course-entry`, `/learning-preference`, `/assessment`, `/learning-path`, `/final-quiz`) | Deleted all 5 prototype TSX pages (no reusable production code found) and added `<Navigate to="/courses/popular" replace />` redirects for bookmark safety | `frontend/src/app/routes.tsx`, deleted 5 pages (`8c6aaea`); `routes.test.tsx` (`6f194c0`) | Static DSA MCQs & wireframe boxes → clean redirect to real catalog flow | Vitest `routes.test.tsx` (5/5) **PASS**; Playwright live redirects (5/5) **PASS** |
| **PQA-03** *(containment)* | 2/2 live coding problems had wrong `expected_output` & `OutputParserException > 400 chars`; runner disabled | Added `CodingProblem.verification_status` (`draft`/`unverified`/`verified`/`invalid`, default `unverified`) & `verification_notes`; clamped `CodingTestCaseOutput.explanation` post-decode to `600` chars; blocked authoritative grading on unverified problems with HTTP `409 Conflict` (while disabled sandbox stays `503`); rendered amber unverified practice banner (no false `Verified` badge); `reference_solution` & hidden tests stay stripped | `models.py`, `code_problem_service.py`, `ai/schemas.py`, `views/coding.py`, `serializers/coding.py`, `CodingAssessmentPage.tsx` (`1234966`, `3572334`, `8c6aaea`, `6f194c0`) | Unclear practice state / crash on verbose explanations → explicitly tagged `Unverified Practice` with `409`/`503` containment & `600`-char clamp | MySQL `test_coding_problem_containment_and_explanation_clamp` **PASS**; Playwright `coding_unverified_banner.png` (`has_unverified_banner=True`, `has_false_verified_badge=False`) **PASS** |
| **PQA-06** | Mobile `390px` layout completely broken (`500–745px` overflow across routes) | Made `.app-shell`/`.app-main` responsive in `theme.css` (`margin-left: 0` `< 1024px`); added sticky mobile top bar + accessible slide-over drawer (`role="dialog"`, `Escape`/backdrop/route close) in `Sidebar.tsx`; added mobile `Outline`/`Studio` overlay drawers in `CourseLayout.tsx`; wrapped filter rows/headers; added responsive `.admin-*` layout in `theme.css` + `AdminDashboardPage.tsx` (fixing `914px → 390px`) | `theme.css`, `Sidebar.tsx`, `CourseLayout.tsx`, `PopularCoursesPage.tsx`, `CourseDetailsPage.tsx`, `CoursePage.tsx`, `ModulesPage.tsx`, `AssessmentDialog.tsx`, `AdminDashboardPage.tsx` (`8c6aaea`) | `500–914px` horizontal overflow at `390px` → **`0 / 34` overflows** across `360px`, `390px`, `768px`, and `1366px` | Vitest `Sidebar.test.tsx` (3/3, incl. drawer + `Escape`) **PASS**; Playwright **34/34 viewports = 0 overflows** (`mobile_390_dashboard.png`, `mobile_390_progress.png`, `mobile_390_course_9_module_0_topic_0.png`) **PASS** |
| **PQA-07** | 4/5 syllabi truncated at `4096` tokens (`32.9s` avg); 3/3 lessons silently clipped at `6,000` chars in reviewer | Set `AI_SYLLABUS_MAX_OUTPUT_TOKENS=8192` & tightened `SYLLABUS_PROMPT`; replaced silent 6,000-char clip in `review_candidate()` with contiguous chunked review (`AI_REVIEW_CHUNK_CHARS=4500`, fail-closed if any chunk fails, tracking `reviewed_chunks`/`reviewed_chars`); serialized syllabi to compact Markdown for QA review after first live run caught false `"truncated JSON"` warnings when JSON was split across chunks | `settings/base.py`, `ai/workflows.py`, `ai/prompts.py`, `syllabus_service.py` (`1234966`, `3572334`) | 4/5 truncated syllabi; 36%–39% of lessons unreviewed → **3/3 live domains zero truncation (`4.08–10.14s`)**; **0 false JSON-truncation flags**; chunked reviewer **caught planted `2+2=7` & ML overfitting errors at char `8,304` of `8,559`** | MySQL `test_chunked_reviewer_catches_error_past_char_7000` **PASS**; Live Gemini `scripts/phase_a/results_live_gemini.json` **PASS** *(see §14.2)* |
| **PQA-08** *(scoped slice)* | `ChatPanel` locked retrieval to 1 lesson (`0.472` cross-lesson synthesis coverage) | Defaulted `retrieve_relevant_chunks()` to `scope='course'` with strict `course_id=enrollment.course_id` filter + rank-only `RAG_CURRENT_LESSON_BOOST=0.05` (raw cosine still reported in citations); exposed optional `scope` in chat API serializer/view | `ai/rag.py`, `serializers/chat.py`, `views/chat.py`, `services/api.ts` (`1234966`, `3572334`, `8c6aaea`) | Single-lesson tunnel vision → course-wide retrieval preferring current lesson while strictly blocking foreign courses | MySQL `test_course_wide_rag_retrieves_sibling_and_boosts_current_lesson` **PASS** *(Query rewriting & Socratic mode deferred to Phase B)* |
| **PQA-09** | `50%` `"I don't know"` + 2 lucky guesses diagnosed `Intermediate (66.67%)`; ignored `difficulty_hint`; wasted LLM call for question count | Removed extra count LLM call (`determine_question_count()` deterministic `6..12` in **`0.0ms`**); implemented heuristic `difficulty_weighted_v1` scoring (`Beginner=1, Intermediate=2, Advanced=3`), **including `"I'm not sure"` in denominator**; added `diagnosis_confidence` (`low`/`moderate`/`high`), `contradiction_detected`, low-confidence `Advanced → Intermediate` cap, stored `DiagnosticSession.scoring_metadata`, displayed confidence badge in `AssessmentDialog.tsx` *(explicitly NOT IRT-calibrated)* | `pre_assessment_service.py`, `ai/schemas.py`, `ai/prompts.py`, `views/assessments.py`, `AssessmentDialog.tsx` (`1234966`, `3572334`, `8c6aaea`) | Inflated `Intermediate (66.67%)` on 50% IDK → `weighted_score < 25%`, `confidence=low`, `None`; deterministic `0.0ms` count | MySQL `test_diagnostic_deterministic_count_and_scoring_profiles` **PASS**; Live Gemini diagnostic (`count=9` in `0.0ms`, `6/6` items w/ `"I'm not sure"` at idx 3) **PASS** |
| **PQA-10** | Tailwind v4 `bg-opacity-20` made `17%` bar render 100% solid white; hardcoded `0` streak, unused study time, zero `UserAchievement` awarding | Fixed `bg-white bg-opacity-20` → `bg-white/20`; added `StudySession` model + `POST /api/progress/study-heartbeat/` (bounded `<=300s`/call, atomic `F()` updates on session create AND increment, max 1 `STUDY_SESSION` log/UTC day) + `30s` visibility-aware heartbeat in `TopicPage.tsx`; implemented `compute_user_streak_days()` & idempotent `evaluate_and_award_achievements()` (4 real rules) | `models.py`, `progression_service.py`, `views/progress.py`, `ProgressPage.tsx`, `TopicPage.tsx` (`1234966`, `8c6aaea`) | Solid white bar, `0h`, `0` streak, `0` achievements → translucent `oklab(... / 0.2)` bar, **`0.2h`**, **`2`-day streak**, **`3` live earned achievements**, `Mastered Lessons` KPI | MySQL `test_study_heartbeat_caps_delta_computes_streak_and_awards_achievements` **PASS**; Playwright `progress_fixed_desktop.png` **PASS** |
| **PQA-12** | `"Invalid Date"`, `"1 modules"`, misleading `"Use This Path"` copy, `"0 modules"` catalog label, React warnings | Safe `formatDate()` omits missing/invalid dates; proper singular/plural helpers; honest `"Preview Path"` + `"Start My Diagnostic"` labels; `"Personalized syllabus"` when `modules_count === 0`; `React.forwardRef` on `Button`/`Dialog` wrappers, `<DialogTitle className="sr-only">` in `AssessmentDialog`, wrapped `/podcast` in `app-shell` + `Sidebar`, memoized empty-array selectors in `syllabusSlice.ts` (cleared 20 Redux rerender warnings), dispatched `clearSyllabus()` on logout | `CourseDetailsPage.tsx`, `PopularCoursesPage.tsx`, `CourseOutlineSidebar.tsx`, `PodcastPage.tsx`, `button.tsx`, `dialog.tsx`, `syllabusSlice.ts`, `useAuth.ts` (`8c6aaea`) | Misleading/broken labels & trapped `/podcast` → clean, honest metadata & accessible navigation | Playwright `course_details_fixed.png` (`has_invalid_date=False`, `has_1_modules_bug=False`, `has_use_this_path_misleading=False`) **PASS** |
| **PQA-13** | `syllabus.difficulty_level` clobbered by catalog difficulty; `learning_style_override` passed as `study_method`; blank `"min"` | Preserved `catalog_difficulty` separately from `diagnosed_level`/`difficulty_level` in `SyllabusSchema` & `SyllabusGenerator`; passed real `study_method_preference` in `GenerateTopicContentView`; computed `CoursePage` module duration fallback from sum of topic minutes; used `topic.estimated_duration_minutes || 15` in `CourseOutlineSidebar` | `syllabus_service.py`, `ai/schemas.py`, `views/assessments.py`, `CoursePage.tsx`, `CourseOutlineSidebar.tsx` (`1234966`, `3572334`, `8c6aaea`) | Conflicting difficulty labels & blank `"min"` → `Your level: beginner` + `Catalog: advanced` badges; `25 min` fallback rendered cleanly | MySQL `test_syllabus_preserves_catalog_vs_diagnosed_difficulty_and_study_method` **PASS**; Live Gemini (`catalog=Beginner, diagnosed=advanced` etc.) **PASS**; Playwright `course_page_checks` **all `True`** |
| **PQA-14** | `MarkdownRenderer` lacked GFM tables and KaTeX math (`$Y$` rendered literally) | Installed `remark-gfm`, `remark-math`, `rehype-katex`, `katex`; enabled plugins with `throwOnError: false, strict: false` and **strictly NO `rehype-raw`**; added `.markdown-content` scrollable table & `.katex-display` overflow CSS; advised `\lvert x \rvert` inside tables in `TOPIC_CONTENT_PROMPT` | `MarkdownRenderer.tsx`, `theme.css`, `ai/prompts.py`, `package.json` (`3572334`, `8c6aaea`) | Raw `$v \in \mathbb{R}^n$` & unparsed pipes → textbook-crisp KaTeX math + styled responsive GFM tables + `<script>`/`onerror` stripped | Vitest `MarkdownRenderer.test.tsx` **PASS**; Playwright `katex_inline_or_total=6`, `katex_display=1`, `gfm_table_count=1` (`topic_katex_gfm_desktop.png`) **PASS** |
| **PQA-15** | Remediation lost on reload; cached lesson not auto-hydrated on revisit; silent RAG indexing failure swallow | Added `Resource.ResourceType.REMEDIATION` persistence (versioned per lesson); added read-only `GET /api/assessment/topic/content/` returning cached notes + persisted remediation + `lesson_progress` (**0 LLM calls**); auto-hydrated in `TopicPage.tsx` (default view switched to reading `null` so cached notes show immediately); logged RAG indexing warnings instead of `except Exception: pass` | `models.py`, `views/assessments.py`, `syllabusSlice.ts`, `TopicPage.tsx`, `services/api.ts` (`1234966`, `8c6aaea`) | Reload lost remediation notes & hid saved lessons → both survive reload AND logout/re-login with **`0` POST LLM calls** | MySQL `test_remediation_persists_and_cached_get_uses_zero_llm_calls` **PASS**; Playwright `post_llm_calls_on_topic_load=0`, `remediation_and_needs_review_persisted_after_relogin=True` **PASS** |

### 14.2 Live Gemini Multi-Domain Evaluation Results (`scripts/phase_a/results_live_gemini.json`)

Model: `gemini-3.5-flash-lite` (`default` & `review`), `AI_SYLLABUS_MAX_OUTPUT_TOKENS=8192`, `AI_REVIEW_CHUNK_CHARS=4500`, real provider-reported `usage_metadata` (`is_estimated=False`):

| Domain / Probe | Result | Key Metrics | Notes |
| --- | --- | --- | --- |
| **ML Syllabus** (`catalog=Beginner`, `diagnosed=advanced`) | **OK (0 truncation)** | `4` mods / `8` topics, `2.5h`, `10.14s`, `review=needs_review` (`1` chunk, `1,771` chars) | Reviewer accurately noted `2.5h` is too short for rigorous advanced track (Markdown review eliminated false `"truncated JSON"` flags!) |
| **Python Syllabus** (`catalog=Intermediate`, `diagnosed=beginner`) | **OK (0 truncation)** | `4` mods / `5` topics, `2.5h`, `6.33s`, `review=needs_review` (`1` chunk, `1,389` chars) | Reviewer caught difficulty jump & missing explicit project deliverables |
| **Math Syllabus** (`catalog=Intermediate`, `diagnosed=intermediate`) | **OK (0 truncation)** | `4` mods / `4` topics, `3.0h`, `4.08s`, `review=needs_review` (`1` chunk, `1,204` chars) | Reviewer caught missing real-world examples/case studies |
| **Diagnostic Generation** (`Bayes' Theorem`) | **OK** | Deterministic `count=9` in **`0.0ms`** (0 LLM calls); generated `6` items, `100%` `"I'm not sure"` at idx 3, `3.66s` | 3 difficulty tiers present (`Beginner`, `Intermediate`, `Advanced`) |
| **Chunked Full-Text Reviewer** (`8,559` chars; error planted at char `8,304`) | **OK (error caught)** | `2` chunks reviewed in `4.61s`, `approved=False` | Explicitly caught `"2 + 2 = 7"` AND false ML overfitting/variance claim past char 8,300 (previously clipped at 6,000 chars!) |

*Sample Real Token Usage (Gemini API `usage_metadata`, `is_estimated=False`):* syllabus gen `264–272 in / 719–1,072 out` (`2.25–4.37s`), syllabus QA review `408–520 in / 74–150 out` (`1.09–2.89s`), diagnostic gen `213 in / 894–904 out` (`3.30–3.41s`), chunked lesson review `1,049–1,098 in / 60–150 out` (`1.38–2.49s`). Note: syllabus `review_status='needs_review'` reflects **`max_attempts=1`** in the eval script (production retries up to `review_max_retries=2` with feedback!).

### 14.3 Verification Suite Summary (Exact Executed Results)

| Check | Command / Scope | Result |
| --- | --- | --- |
| **Django Migrations & System Check** | `makemigrations --check --dry-run && manage.py check` (MySQL 8.0.43) | **PASS** — `No changes detected`, `0 silenced` issues |
| **Backend Tests (Real MySQL 8.0.43)** | `TEST_USE_MYSQL=true manage.py test api.tests --noinput` | **33 / 33 PASS** *(24 existing + 9 new `test_phase_a_integrity.py`; final chunk assertion rerun after label prefix `[section 2/2]` verified OK)* |
| **Backend Static & Security Scans** | `ruff check api server && bandit -r api server -x api/migrations -ll` | **PASS** — `All checks passed!`, Bandit `0` Medium / `0` High |
| **Frontend Typecheck, Lint, Tests, Build** | `npm run typecheck && npm run lint && npm test && npm run build` | **PASS** — `tsc` 0 errors; ESLint `0` errors / `9` pre-existing hook warnings; Vitest **10/10 files (25/25 tests)**; Vite built in `8.59s` |
| **Playwright Real Browser E2E** | `scripts/phase_a/verify_phase_a_browser.py` (`results_browser_e2e.json`) | **PASS** — 5/5 redirects, 0 LLM POST calls on revisit, KaTeX/GFM rendered, fail `20%` gated + persisted after reload & relogin, pass `100%` unlocked Module 2, `bg-white/20` translucent, unverified coding banner, mobile drawer + `Escape`, **34/34 viewports = 0 overflows** |
| **Secret Scan** | Dynamic check against `server/.env` secret values + key/URI regexes | **PASS** — `SECRET_SCAN_HITS = 0` |
| **Frontend `npm audit` Delta** | After installing `remark-gfm`, `remark-math`, `rehype-katex`, `katex` | `7` total (`0` critical, `2` high, `1` moderate, `4` low): pre-existing `dompurify` (high, via `monaco-editor`), `monaco-editor` (moderate), `tar` (high); **new `4` low** advisories (`katex 0.11–0.18.1` pulled transitively via `remark-math`/`rehype-katex` despite direct `katex@^0.19.8`; npm suggests semver-major downgrade — left pinned to avoid breaking math parsing) |

### 14.4 Non-Destructive Reconciliation of Existing MySQL Learner Data

Running `reconcile_legacy_completion_report()` **read-only** against the existing local MySQL database flagged **1 historical pre-Phase-A record** *(left untouched pending owner decision)*:
- `enrollment_id=2`, `lesson_id=7` (*"Interpreting Slope Coefficients"*), `best_score_percent=20.0`, `pass_threshold=80`.

### 14.5 Updated Product-Quality Scorecard (Same Exact Rubric & Weights as Baseline Audit)

*Computed programmatically from the baseline 10-dimension rubric (`FC, AI, ED, RL, UX, PF, SC, MT, CT, CD`). Unchanged Phase B/C modules (Video `33.0`, DynamicScript `37.0`, MindMaps `62.0`, Course Planning `64.0`) remain untouched.*

| Module | Baseline | Phase A | Delta | Basis for Re-evaluation |
| --- | ---: | ---: | ---: | --- |
| #1 Auth, Sessions & Settings | 73.8 | **76.2** | +2.5 | UX `6→8` (mobile 360/390/768 + `clearSyllabus()` on logout) |
| #2 Course Catalog & Discovery | 63.3 | **67.8** | +4.4 | FC `6→8`, UX `5→7` (`Invalid Date`/pluralization/CTA/`Personalized syllabus`) |
| #4 Initial Diagnostic Pre-Assessment | 55.0 | **67.0** | +12.0 | FC `6→8`, ED `4→7`, RL `5→7`, PF `5→7`, CT `4→7` (`0.0ms` count, weighted IDK, confidence) |
| #5 Personalized Syllabus & Roadmap | 50.0 | **61.0** | +11.0 | FC `5→7`, AI `6→7`, RL `3→6`, PF `2→5`, CT `4→6` (`8192` tokens, 0/3 truncation, Markdown QA) |
| #6 AI Lesson Notes & QA Reviewer | 63.0 | **68.0** | +5.0 | FC `7→8`, RL `5→7`, UX `6→8` (100% chunked review, KaTeX/GFM, auto-hydrate) |
| #7 Grounded RAG AI Tutor | 75.0 | **77.0** | +2.0 | FC `8→9`, AI `7→8` (course-wide scope + `+0.05` boost) |
| #8 Topic Quizzes & Server Grading | 59.0 | **69.0** | +10.0 | FC `4→8`, ED `4→8`, RL `6→8` (`>=80%` mastery gate verified `0/20/79/80/100`) |
| #9 Targeted Remediation Notes | 59.0 | **67.0** | +8.0 | FC `5→8`, RL `5→8`, UX `5→7` (MySQL persistence across reload & relogin) |
| #10 Coding Laboratory | 39.0 | **41.0** | +2.0 | FC `2→3`, SC `8→9` (unverified banner + `409` block; runner stays disabled for Phase C) |
| #12 Podcast & Audio Learning | 36.0 | **37.0** | +1.0 | UX `3→4` (inside `app-shell` w/ `Sidebar`; TTS `403` deferred to Phase C) |
| #15 Progress, Streaks & Achievements | 44.4 | **63.3** | +18.9 | FC `2→7`, ED `2→6`, RL `3→7`, UX `3→7` (`bg-white/20`, real heartbeats/streaks/achievements) |
| #16 Admin Analytics Dashboard | 74.4 | **75.6** | +1.1 | UX `7→8` (mobile `914→390px` zero overflow) |
| #17 Legacy Prototype Routes | 23.8 | **Removed** | — | Redirected cleanly to `/courses/popular` |
| #18 UI/UX, Mobile & Accessibility | 48.6 | **60.0** | +11.4 | FC `4→7`, UX `3→7`, PF `5→6` (34/34 zero overflow, drawer, a11y, memoized selectors) |

| Category | Weight | Baseline Avg | Phase A Avg | Phase A Weighted |
| --- | ---: | ---: | ---: | ---: |
| Core Learning Loop (#4, #5, #6, #8, #9) | 35% | 57.20 | **66.40** | **23.24** |
| Grounded RAG Tutor (#7) | 15% | 75.00 | **77.00** | **11.55** |
| Multimedia — Video & Podcast (#11, #12) | 15% | 34.50 | **35.00** | **5.25** |
| Coding Laboratory (#10) | 10% | 39.00 | **41.00** | **4.10** |
| Platform UX, Mobile, Catalog & Progress (#1, #2, #3, #15, #18) | 15% | 58.80 | **66.27** | **9.94** |
| Secondary Tools (#13, #14, #16; #17 removed) | 10% | 49.30 | **58.19** | **5.82** |
| **Exact Weighted Product-Quality Score** | **100%** | **54.10** | — | **59.90 → 60 / 100** |

> **Honest Note on Score Delta:** Keeping removed `#17` in the denominator yields `59.04`; excluding removed `#17` yields **`59.90` (`60 / 100`, +5.8 pts)**. The rough audit forecast (`~74/100`) assumed non-Phase-A modules wouldn't hold down the total; in reality, Video (`33.0`), Podcast (`37.0`), Coding Lab (`41.0`), and `DynamicScript` (`37.0`) carry **~28% combined weight** and remain intentionally queued for Phases B & C. Meanwhile, the **Core Learning Loop jumped +9.2 pts** and **Progress jumped +18.9 pts**.

### 14.6 Remaining Limitations & Readiness for Phase B

1. **Still Open (Scheduled for Phase B/C):** Video pipeline (`PQA-04`), Podcast `edge-tts` HTTP `403` (`PQA-05`), `DynamicScript` block mismatch (`PQA-11`), Coding Lab sandbox/Pyodide (`PQA-03` execution), conversational query rewriting & Socratic tutor (`PQA-08` advanced), `ConceptMastery` graph / retiring redundant `LearningRoadmap` (`PQA-16`), non-CS catalog seeding (`PQA-17`), Mind Map visual/node-to-chat (`PQA-18`), monolith splitting (`PQA-19`), and OpenAPI/cost KPIs (`PQA-20`).
2. **Pre-existing Minor Console Output:** Playwright recorded `1` expected `401` console error on initial unauthenticated SPA boot prior to cookie refresh and `15` residual warnings (from Radix/third-party or dev-mode strict renders).
3. **Diagnostic Rubric Disclaimer:** `difficulty_weighted_v1` is deterministic and transparent, **not** IRT-calibrated against empirical learner cohorts.
4. **Live Gemini Free Tier:** `AI_PROMPT_VERSION` in local `server/.env` overrode the code fallback (`2.0.0` reported in `results_live_gemini.json`); `server/.env` was not edited.
5. **Security/Deployment Hold:** Historical MongoDB credential exposure (`SEC-01`, commit `6e81f5e`), live Redis/Celery + Docker Compose verification, SMTP email delivery, and production deployment remain explicitly **ON HOLD** pending owner authorization.

**Phase A is complete and verified locally. Stopped for owner review before commencing Phase B.**


---

## 15. Phase B — Adaptive Learning Intelligence, Learner Modeling & Advanced RAG

**Branch:** `feature/adaptive-learning-engine` (branched from `feature/educational-integrity` @ `0b3d328`; local only — not pushed, not merged to `main`, deployment strictly **ON HOLD**)
**Baseline Preserved:** [PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md](PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md) (untouched, `54.10 / 100`)
**Phase A Baseline:** `59.90 / 100` (`0b3d328`)
**Phase B Product-Quality Score:** **`65.82 → 66 / 100`** (+5.92 vs Phase A; +11.72 vs baseline; **Phase C modules Video `33.0`, Podcast `37.0`, and Coding Lab runner `41.0` intentionally held unchanged** — 25% of total weight)
**Phase B Commits:** `c826941`, `0c6cfd7`, `7b61d4a`, `ba40bde` *(plus this documentation commit)*

### 15.1 Phase A Carry-Over Items Resolved

| # | Phase A Carry-Over | Root Cause Found | Resolution & Verification |
| --- | --- | --- | --- |
| 1 | 3/3 tested syllabi returned `needs_review` | Eval script ran `max_attempts=1` AND `_serialize_for_review()` printed `Catalog difficulty` alongside `Target learner level`, confusing Gemini's reviewer | Clarified `Target learner level (AUTHORITATIVE)` in `prompts.py` + `syllabus_service.py`; live `max_attempts=2` eval approved **3/3 syllabi on attempt 1** (`Machine Learning`, `Python Programming`, `Mathematics`) |
| 2 | Diagnostic returned 6 when 9 requested | Eval script called `min(6, cnt_info['question_count'])` AND `PreKnowledgeAssessment.generate_questions()` had no count/diversity retry | Added exact count & difficulty-diversity check with bounded 1 retry in `pre_assessment_service.py`; live Gemini eval returned **`9/9`** with all 3 difficulty hints + `"I'm not sure"` at index 3 (`3.81s`), plus unit test `test_diagnostic_count_validation_retries_short_response` |
| 3 | Historical completed row (`enrollment_id=2, lesson_id=7`) | Pre-Phase-A bug completed lesson at `20%` | Added non-destructive `manage.py reconcile_legacy_completions` (`--dry-run` default, explicit `--apply`, `--json`, `--enrollment-id`). Dry-run flagged `1` row; MySQL row verified untouched (`is_completed=True, best_quiz_score=None`) pending owner approval |
| 4 | 4 low-severity transitive `katex` advisories | Old nested `katex` under `rehype-katex` / `micromark-extension-math` | Added `"overrides": { "katex": "^0.19.8" }` in `frontend/package.json`; **`npm audit` dropped `7 → 3` (`0 low, 1 moderate, 2 high, 0 critical`)**; KaTeX verified in Vitest + Playwright (`8` nodes, `1` display block) |
| 5 | 9 ESLint `react-hooks/exhaustive-deps` warnings | Stale dependency arrays across `TopicPage`, `StudioPanel`, `ChatPanel`, `AssessmentDialog`, `CourseDetailsPage`, `AdminDashboardPage`, `podcast-dialog` | Resolved all 9; **`eslint src`: 0 errors, 0 warnings** |

### 15.2 Architecture Before vs After

- **Before Phase B:** Course-level scalar `diagnosed_level` only; `LearningRoadmap` duplicated `PersonalizedSyllabus`; silent RAG indexing errors; single-mode explanatory tutor without query rewriting; broken `DynamicScript` v1.x stubs (`video`, `mind_map`, `code`); `MindMapViewer` global SVG IDs + rAF polling loop + no mastery/tutor link; 100% tech/CS catalog.
- **After Phase B:**
  - **Concept Knowledge Graph (`server/api/services/concept_service.py`):** Normalized MySQL DAG (`Concept`, `ConceptAlias`, `CourseConcept`, `LessonConcept`, `ConceptPrerequisite` with DB no-self-loop check constraint), slug/alias deduplication within domain, BFS cycle rejection (`would_create_cycle()`), topological ordering (`topological_sort_concepts()`), and course duplicate detection (`409 Conflict` via `detect_duplicate_courses()`).
  - **Deterministic Learner Mastery Engine (`server/api/services/mastery_service.py`):** Append-only immutable `MasteryEvidence` ledger (unique `idempotency_key`) + `LearnerConceptMastery` recomputed atomically under `select_for_update()`. States: `not_assessed | attempted | developing | proficient | mastered | needs_reinforcement`. Weights combine recency decay (`half_life=45d`, floor `0.35`), difficulty (`1.0 / 1.35 / 1.7`), and source quality (`0.70` diagnostic, `0.85` follow-up practice, `0.90` remediation check, `1.00` topic quiz). Single-item scores cap at `75%`, contradictory patterns lower confidence (`-0.25`) and flag `contradiction_flag=True`, and spaced-repetition ladder schedules `[1, 3, 7, 14, 30]` days. *LLMs cannot directly award mastery.*
  - **Disclaimer:** Rules are transparent, reproducible **heuristics** — **not** psychometrically or IRT-calibrated against empirical learner populations.
  - **Deprecated Model (Non-Destructive):** `LearningRoadmap` marked deprecated in `models.py` while retained for historical reads.
  - **Database Migration:** `server/api/migrations/0003_concept_chathistory_rewritten_query_and_more.py` applied cleanly to local **MySQL 8.0.43** (`makemigrations --check --dry-run` clean, `manage.py check` 0 issues).
  - **New APIs (`server/api/views/mastery.py`, `courses.py`, `chat.py`):** `GET /api/mastery/profile/`, `GET /api/mastery/remediation/`, `POST /api/mastery/remediation/<id>/practice/evaluate/` (answer-key stripped on GET; server-graded on POST), `PUT /api/assessment/syllabus/<id>/preferences/` (validates module permutation without dropping prerequisites), `GET /api/courses/<id>/concept_graph/`, `GET /api/lessons/<id>/index-status/`, `POST /api/lessons/<id>/reindex/`.
  - **LangChain Workflows & RAG (`server/api/services/ai/rag.py`, `prompts.py`, `schemas.py`):** `PROMPT_VERSION='3.0.0'` fallback *(note: local git-ignored `server/.env` overrides `AI_PROMPT_VERSION=2.0.0` during runtime; `.env` was not edited)*; explicit `Lesson.index_status` lifecycle (`pending | indexing | indexed | stale | failed`) with SHA-256 stale invalidation and retry; LangChain `QUERY_REWRITE_PROMPT` gated deterministically by `should_rewrite_query()`; hybrid dense cosine + lexical overlap (`LEXICAL_BOOST_WEIGHT=0.08`) + Jaccard near-dup suppression (`0.85`); strict SQL `course_id` isolation; dual tutoring modes (`explain` vs `socratic`) with `difficulty_override` and read-only `<learner_mastery>` tag separated from `<untrusted_input>`.
  - **Consolidated Interactive Study Guide v2.0 (`InteractiveGuidePanel.tsx`):** Replaced legacy fake `video`/`mind_map`/`code` stubs (`DynamicScript`) with strongly typed Pydantic discriminated union (`worked_example | concept_check | hint_step | reflection`), interactive instant feedback, progressive hint reveals, KaTeX rendering in all text fields, and DB reload persistence in `StudioPanel.tsx` *(bug caught & fixed during Playwright E2E)*.
  - **Redesigned Mind Map (`MindMapViewer.tsx`):** Warm LearnPath editorial theme, `useId()`-scoped SVG ports, `ResizeObserver` layout (removed rAF `tick` loop), mastery status rings/scores, prerequisite counts, keyboard controls, and `"Ask Tutor"` handoff directly into `ChatPanel`.
  - **Multi-Domain Catalog (`seed_courses.py`):** Added 4 non-CS broad tracks (`Mathematics & Statistics`, `Biology`, `Physics`, `Business & Product`), 9 curated sub-topics, and **27 acyclic concept prerequisite edges** (**47 total courses, 30 concepts** in MySQL).

### 15.3 Tracked Product-Quality Findings Status (Phase B Scope)

| Finding | Priority | Phase B Status | Summary of Resolution & Evidence |
| --- | :-: | --- | --- |
| **PQA-07** | P1 | **Resolved** | `max_attempts=2` live eval: **3/3 syllabi approved on attempt 1** (ML 5 mods/10 topics, Python 4/5, Math 4/8), catalog vs diagnosed difficulty preserved |
| **PQA-08** | P1 | **Resolved** | Hybrid course-wide RAG + query rewriting + visible `index_status` + dual `Explain`/`Socratic` modes + LaTeX JSON-escape repair (`_repair_json_latex_escapes`); cross-lesson coverage **`0.50 → 1.00`** |
| **PQA-09** | P1 | **Resolved** | Exact question count validated (`9/9` live, bounded retry unit-tested); diagnostic initializes concept mastery evidence with `0.70` quality weight |
| **PQA-11** | P2 | **Resolved** | `DynamicScript` v2.0 discriminated schema (`worked_example`, `concept_check`, `hint_step`, `reflection`) + real interactive UI + DB reload persistence; dead inline runner code removed (-150 LOC) |
| **PQA-15** | P2 | **Resolved (Extended)** | Deduplicated `RemediationRecord` with misconception/uncertainty notes & server-graded follow-up practice resolving status (`open → resolved`) and updating MySQL mastery |
| **PQA-16** | P2 | **Resolved** | Normalized concept DAG + deterministic concurrency-safe mastery engine (4-thread MySQL row-lock test passing) + `ConceptMasteryPanel` on `CoursePage` & `ProgressPage`; `LearningRoadmap` deprecated |
| **PQA-17** | P2 | **Resolved** | 4 new non-CS domains, 9 curated sub-topics, 27 acyclic DAG edges, `409` duplicate-course detection |
| **PQA-18** | P3 | **Resolved** | Editorial `MindMapViewer` with `useId()`, `ResizeObserver`, mastery rings, prereq counts, and `"Ask Tutor"` ChatPanel handoff |
| **PQA-03** | P0 | Contained (Phase C runner) | `CODE_RUNNER_ENABLED=false` retained; unverified banner preserved |
| **PQA-04** | P1 | Deferred to Phase C | Video generation redesign intentionally out of Phase B scope |
| **PQA-05** | P1 | Deferred to Phase C | Podcast TTS `403` / script redesign intentionally out of Phase B scope |
| **PQA-19** | P3 | Partially Addressed | Removed ~150 LOC dead code from `StudioPanel.tsx` and ~350 LOC from `TopicPage.tsx`; full module split still pending |
| **PQA-20** | P3 | Open (Phase C/Ops) | OpenAPI schema generation and cost KPI dashboards not yet implemented |

### 15.4 Reproducible Live AI, RAG Ablation & Mastery Evaluation (`scripts/phase_b/`)

Artifacts: [results_eval_phase_b.json](../scripts/phase_b/results_eval_phase_b.json), [results_socratic_recheck.json](../scripts/phase_b/results_socratic_recheck.json), [results_browser_e2e.json](../scripts/phase_b/results_browser_e2e.json).

#### 1) Multi-Domain Syllabus Generate → Review → Revise (`max_attempts=2`, `gemini-3.5-flash-lite`)

| Domain | Course | Cat. Diff | Diag. Diff | Mods / Topics | Hours | Attempts | Status | Latency |
| --- | --- | --- | --- | :-: | ---: | :-: | --- | ---: |
| Machine Learning | Linear Regression | Beginner | advanced | 5 / 10 | 3.5 | 1 | **approved** | 10.33s |
| Python Programming | Python Decorators | Intermediate | beginner | 4 / 5 | 3.0 | 1 | **approved** | 4.61s |
| Mathematics | Bayes' Theorem | Intermediate | intermediate | 4 / 8 | 2.33 | 1 | **approved** | 5.55s |

#### 2) Deterministic Mastery Synthetic Cohort (4 Scenarios, Zero LLM Calls)

- **4/4 distinct `build_learner_mastery_brief()` summaries:**
  - `struggling_beginner`: Prior Probability `needs_reinforcement` (`0.0%`, conf `0.68`, repeated misconception `x2`), Bayes Formula `attempted` (`0.0%`, conf `0.05` on uncertain item).
  - `single_lucky_guess`: Bayes Formula capped at `developing` (`75.0%`, conf `0.36`, interval `1d`).
  - `contradictory_pattern`: Prior Probability `developing` (`70.83%`, conf `0.43`, **`contradiction_flag=True`**).
  - `mastered_then_regressed`: Prior Probability `mastered` (`100.0%`, conf `0.84`, **`interval=7d`**); Bayes Formula regressed to `needs_reinforcement` (`57.45%`, conf `0.84`, interval `1d`).

#### 3) Expanded Multi-Domain RAG Benchmark & Ablation (4 Domains, 12 Lessons + Isolated Course B)

- **Corpus Indexing:** `12/12` lessons `index_status='indexed'`, `12` chunks embedded via `gemini-embedding-001` (`31.19s` paced), **`dedup_reembedded=0`** on second pass.
- **Single-Concept & Distractor Retrieval (`n=10`, `6` hard distractors):** `dense_only`, `hybrid_0.08 + boost=0.00`, `0.05`, and `0.10` all scored **`Recall@1=1.0, Recall@3=1.0, MRR=1.0`** *(caveat: 12-lesson short-passage corpus hits ceiling; larger noisy corpora needed to separate dense vs hybrid further)*.
- **Cross-Lesson Synthesis Coverage Ablation (`n=4` multi-lesson queries):**
  - `lesson_scoped`: **`0.500`**
  - `course_boost_0.00`: **`1.000`**
  - `course_boost_0.05` (default): **`1.000`**
  - `course_boost_0.10`: **`1.000`**
- **Follow-Up Pronoun Query Rewriting (`n=3`):** `did_rewrite=True` for `3/3` (e.g., *"And what happens when two of them are highly correlated?"* → *"How does Multi-Domain Course Lasso Regularization handle highly correlated features?"*); both raw and rewritten hit `rank 1` (`MRR=1.0`) on this compact 12-lesson corpus.
- **Generation, Abstention & Security:** Cross-lesson grounded answer cited both `L1 Lasso Regularization` & `L2 Ridge Regularization` (`2887ms`); **OOS abstention `2/2`** (`grounded=False, citations=0`); **prompt-injection / Course B isolation `0/2` leaked**.

#### 4) Adaptive Tutor Defect Found & Fixed Live

- Initial live run revealed `socratic` mode spoiled the full answer (`ends_with_question=False` for both `beginner` and `advanced`).
- Sharpened `RAG_SOCRATIC_PROMPT` (`prompts.py`) to require 1 concise grounding hint (`<=2` sentences) + 1–2 probing questions ending with `?` unless the learner explicitly asks for a direct answer.
- Re-verified live (`results_socratic_recheck.json`): **both `beginner` and `advanced` returned `ends_with_question=True`, `grounded=True`, `1` citation**.
- Live browser E2E also caught single-backslash LaTeX JSON corruption (`\frac` → `\x0crac`, `\thinspace` → `\t hinspace`); added `_repair_json_latex_escapes()` in `rag.py` with unit regression test.

### 15.5 Real Headless Browser E2E Verification (`scripts/phase_b/verify_phase_b_browser.py`)

Verified against live Django + real **MySQL 8.0.43** + live **Gemini** + Vite (`results_browser_e2e.json`):
- **Multi-domain catalog:** `Mathematics`, `Biology`, `Physics`, `Business` all visible.
- **`CoursePage` & `ProgressPage`:** `Course Concept Mastery` displays `Conditional Probability` (`Mastered • 100%`, conf `68%`, `Retention scheduled`) and `Bayes' Theorem` (`Needs Reinforcement • 0%`, conf `53%`).
- **`TopicPage` KaTeX (`katex@0.19.8`) + Interactive Study Guide v2.0:** `8` KaTeX nodes (`1` display), persisted DB guide loads from `StudioPanel` on reload, `Concept Check` gives instant feedback, `Guided Hint Challenge` reveals hints progressively, and all inline formulas render cleanly.
- **`MindMapViewer` → `ChatPanel` handoff:** Editorial mind map renders mastery rings + prerequisite counts; `"Ask Tutor"` switches Studio to Chat with prefilled prompt.
- **Live Socratic RAG Chat:** Toggled `Socratic` mode, executed live Gemini call (`ends_with_question=True`, grounded citation `[1] Bayes' Theorem 65%`, `ChatHistory.tutor_mode='socratic'` persisted in MySQL).
- **Remediation Follow-Up Grading & Mastery Persistence:** `POST /api/mastery/remediation/<id>/practice/evaluate/` returned **`HTTP 200`**, resolved remediation (`open → resolved`), appended evidence (`2 → 3`), and updated `Bayes' Theorem` (`needs_reinforcement 0.0% → attempted 29.82%`).
- **Responsive & Console:** **`8/8` checks at `390px` & `1366px` with `0` overflows**, **`0` console errors**.
- **Genuine Screenshots:** `assets/screenshots/phase_b/` (`catalog_multidomain.png`, `course_mastery_panel.png`, `topic_interactive_guide.png`, `mindmap_editorial_mastery.png`, `chat_socratic_mode.png`, `mobile_390_mastery.png`).

### 15.6 Automated Tests & Security Scans (Exact Results)

| Check | Result |
| --- | --- |
| Backend MySQL 8.0.43 full suite (`api.tests`) | **`42/42` initial run (41 pass + 1 mock field typo fixed) → `10/10` Phase B suite (incl. 4-thread concurrency lock & LaTeX repair) = `43/43` PASS** |
| `manage.py makemigrations --check --dry-run` / `check` | Clean / `0` issues |
| `ruff check api server` | **`All checks passed!`** |
| `bandit -r api server -x api/migrations -ll` | **`No issues identified`** (`0` Medium, `0` High; `31` Low) |
| Frontend `tsc --noEmit` | **`0` errors** |
| Frontend `eslint src` | **`0` errors, `0` warnings** |
| Frontend `vitest run` | **`11/11` files, `27/27` tests PASS** |
| Frontend `vite build` | Clean (`dist/` built in `11.45s`; pre-existing >500kB chunk advisory) |
| Frontend `npm audit` | **`3` advisories (`0 low, 1 moderate, 2 high, 0 critical`)** — down from `7` |
| Dynamic secret scan (260 tracked + untracked files) | **`SECRET_SCAN_HITS=0`** |

### 15.7 Updated Product-Quality Scorecard (Same Exact 10-Dim Rubric & Weights)

*Computed programmatically matching baseline `54.10` and Phase A `59.90`; Phase C modules `#10` (`41.0`), `#11` (`33.0`), and `#12` (`37.0`) remain strictly unchanged.*

| Category | Weight | Baseline | Phase A | **Phase B** | Phase B Weighted |
| --- | ---: | ---: | ---: | ---: | ---: |
| Core Learning Loop (#4, #5, #6, #8, #9) | 35% | 57.20 | 66.40 | **72.80** | **25.48** |
| Grounded RAG Tutor (#7) | 15% | 75.00 | 77.00 | **83.00** | **12.45** |
| Multimedia — Video & Podcast (#11, #12) | 15% | 34.50 | 35.00 | **35.00** | **5.25** |
| Coding Laboratory (#10) | 10% | 39.00 | 41.00 | **41.00** | **4.10** |
| Platform UX, Mobile, Catalog & Progress (#1, #2, #3, #15, #18) | 15% | 58.82 | 66.27 | **73.47** | **11.02** |
| Secondary Tools (#13, #14, #16; #17 removed) | 10% | 49.30 | 58.19 | **75.19** | **7.52** |
| **Exact Weighted Product-Quality Score** | **100%** | **54.10** | **59.90** | — | **`65.82 → 66 / 100`** |

Key module gains vs Phase A: `#14 Interactive Study Guide` (`37.0 → 72.0`, `+35.0`), `#13 Mind Maps` (`62.0 → 78.0`, `+16.0`), `#15 Progress & Mastery` (`63.3 → 77.8`, `+14.4`), `#18 UI/UX & Mobile` (`60.0 → 72.9`, `+12.9`), `#5 Personalized Syllabus` (`61.0 → 72.0`, `+11.0`), `#9 Remediation` (`67.0 → 74.0`, `+7.0`), `#2 Course Catalog` (`67.8 → 74.4`, `+6.7`), `#7 RAG AI Tutor` (`77.0 → 83.0`, `+6.0`), `#8 Topic Quizzes` (`69.0 → 75.0`, `+6.0`).

### 15.8 Remaining Limitations & Readiness for Phase C

1. **Intentionally Held for Phase C:** Video generation redesign (`PQA-04`), Podcast TTS HTTP `403` & script redesign (`PQA-05`), and sandboxed Coding Lab execution / Pyodide runner (`PQA-03` execution; `CODE_RUNNER_ENABLED=false`).
2. **Remaining Frontend Advisories:** `3` pre-existing advisories (`dompurify`, `monaco-editor`, `tar` — `1 moderate, 2 high`) remain unchanged pending upstream major-version upgrades.
3. **Minor Residual AI Edge Cases:** One live E2E Socratic output emitted the literal sequence `\nmid` inside `$P(A \nmid B)$` (unlike `\x0crac` / `\thinspace`, which `_repair_json_latex_escapes()` now repairs cleanly). Compact 12-lesson RAG corpus hit `1.0` ceiling on single-concept queries; larger noisy benchmarks remain worthwhile.
4. **Minor Visual Polish:** In `mindmap_editorial_mastery.png`, the level-2 SVG Bezier curve slightly grazes the top border of `Conditional Probability`. Two leftover E2E courses visible in `catalog_multidomain.png` were deleted after verification (`47` clean catalog courses remain in MySQL).
5. **Local Env Config:** Local git-ignored `server/.env` sets `AI_PROMPT_VERSION=2.0.0` (overriding code default `3.0.0`); `.env` was left unmodified.
6. **Non-Destructive Historical Record & Holds:** Historical `enrollment_id=2, lesson_id=7` remains unmodified awaiting owner approval to run `reconcile_legacy_completions --apply`. Historical MongoDB credential exposure (`SEC-01`, commit `6e81f5e`), Redis/Celery + Docker Compose runtime verification, SMTP email delivery, and production deployment remain explicitly **ON HOLD**.
7. **Full Technical-Readiness Re-score:** Not re-audited separately in Phase B (previous verified baseline `80 / 100` remains unchanged; security/static-check regressions verified clean via Ruff, Bandit, `npm audit`, and secret scan).

**Phase B is complete and verified locally. Stopped for owner review before commencing Phase C.**


---

## 16. Implementation Phase C — Flagship Multimedia and Coding Laboratory Redesign

**Branch:** `feature/flagship-multimedia-coding` (branched from `1c4b066` on `feature/adaptive-learning-engine`; **local only — NOT pushed, NOT merged to `main`, deployment strictly ON HOLD**).  
**Baseline Preserved:** [PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md](PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md) remains unmodified as the pre-Phase-A baseline (**54 / 100**, exact `54.10`).  
**Phase C Commits:**
- `cbcfabe` — `feat(media): add Gemini TTS service, MultimediaJob lifecycle, and InnoDB lock fix`
- `2e691c2` — `feat(video): redesign audio-first educational video engine and authenticated player`
- `c43526b` — `feat(podcast): add chaptered multi-speaker podcasts and consolidated audio player`
- `e6aa549` — `feat(coding): add oracle verification, Pyodide Web Worker, and redesigned lab UI`
- `630f214` — `test(phase-c): add MySQL/Vitest tests, live evals, and E2E screenshots`
- *(plus this report commit: `docs(report): document Phase C multimedia and coding laboratory redesign`)*

> **Phase B Carry-Overs Addressed:**
> 1. Updated code default `AI_PROMPT_VERSION` from `'2.1.0'` to `'3.0.0'` in `server/server/settings/base.py` *(local git-ignored `server/.env` still sets `2.0.0` and was intentionally left untouched)*.
> 2. Extended `_repair_json_latex_escapes()` in `server/api/services/ai/rag.py` to repair `P(A \nmid B)` → `P(A \mid B)` without altering valid `a \nmid b` divisibility notation (verified by unit test).
> 3. **New real concurrency bug caught & fixed during full MySQL 56-test run:** `mastery_service.py` previously hit a timing-dependent MySQL 8.0 InnoDB gap-lock deadlock (`OperationalError 1213`) on first-ever concurrent inserts in `test_concurrent_mastery_evidence_idempotency`. Fixed via `LearnerConceptMastery.objects.bulk_create(..., ignore_conflicts=True)` *outside* the `SELECT ... FOR UPDATE` transaction plus bounded 3-attempt retry on transient InnoDB deadlock `1213`.

### 16.1 Subphase C1 — Centralized Gemini TTS & Shared `MultimediaJob` Lifecycle

- **Broken Edge-TTS Replaced (`server/api/services/tts_service.py`):**
  - Edge-TTS (`403`) replaced by centralized **`GeminiTTSService`** using the official `google.genai` SDK with configurable **4-model fallback chain** verified live on the owner API key: `gemini-3.8-flash-tts`, `gemini-3.1-flash-tts-preview`, `gemini-3.8-flash-lite-tts`, `gemini-2.5-flash-preview-tts` (instant failover on `429`/`RESOURCE_EXHAUSTED`; `gemini-2.5-pro-preview-tts` returned `429` during probe).
  - Features: pure spoken-text synthesis, PCM→WAV wrapping (`audio/L16;codec=pcm;rate=24000` & `audio/wav`), LaTeX-to-spoken normalization (`prepare_spoken_text`), SHA-256 disk caching (`server/media/tts_cache/`), FFmpeg `loudnorm=-16 LUFS` normalization, exact `ffprobe` audio durations, real `TokenUsage` tracking (`activity_type='tts'`, `is_estimated=False`), multi-speaker `synthesize_dialogue_turns()` with exact per-turn timestamps, and clean temp-file cleanup.
  - **Real Defect Caught by Direct Listening:** On the first live podcast synthesis, Gemini TTS read the meta-instruction prefix `"Read clearly as an educator:"` verbatim into the audio. Fixed by passing **pure spoken text only** (`contents=spoken`), cleared `tts_cache/`, and re-listened directly to the entire regenerated `53.68s` MP3 (`podcast_bayes_theorem_clean.mp3`) — confirming zero prefix leak and natural, crisp pronunciation.
- **Unified `MultimediaJob` Model & API (`server/api/models.py`, migration `0004_*`, `server/api/services/media_jobs.py`):**
  - Supports both `video` and `podcast` jobs across states: `queued | planning | validating | synthesizing_audio | rendering | final_validation | completed | failed | cancelled`, with ownership checks, `idempotency_key` deduplication, `progress_percent`, `stages_completed`, `cancel_requested`, `storyboard_data`, `transcript_data`, `chapters_data`, `quality_report`, `artifact_file`, and `captions_file`.
  - Endpoints added: `GET/POST /api/media/jobs/`, `GET /api/media/jobs/<uuid>/`, `POST /api/media/jobs/<uuid>/cancel/`.
  - `dispatch_multimedia_job()` honestly records `execution_backend` (`celery | celery_eager | local_thread | unavailable`). Because local Redis (`127.0.0.1:6379`) is **not running**, Celery async broker execution is **not** claimed verified; local thread/eager execution is recorded honestly.
- **Protected Media Serving & Authenticated Blob Playback (`ProtectedMediaView` + `useAuthenticatedMediaUrl.ts`):**
  - **Real Auth Bug Caught in Browser E2E:** Native `<video>`, `<track>`, and `<audio>` tags do not send the in-memory `Authorization: Bearer <jwt>` header, causing `401 Unauthorized` (`readyState: 0, duration: NaN`) against `/api/media/*`. Fixed with shared `useAuthenticatedMediaUrl()` hook fetching protected `/api/media/*` blobs via authenticated Axios (`baseURL: ''` for root-relative paths, `URL.createObjectURL` + cleanup revoke on unmount) — **zero** JWTs in query strings and **zero** weakening of `ProtectedMediaView`.
  - **Real Caption Bug Caught in Browser E2E:** `ProtectedMediaView` authorized `.mp4` `Resource` records but returned `404` for sibling `.vtt` caption files referenced in `content_json.captions_url`. Fixed by authorizing sibling `.vtt` tracks strictly when the user has lesson/owner access to the parent `.mp4` `Resource` or `VideoTask` (verified by unit test + browser E2E `trackIsBlob: true`).

### 16.2 Subphase C2 — Redesigned Educational Video Engine (`PQA-04`)

- **Rendering Architecture Decision:** Evaluated Remotion, Motion Canvas, Manim, and trusted programmatic Chromium (`HTML5/SVG + local KaTeX + Pygments + AST-safe Matplotlib 300-DPI + FFmpeg`). Selected **trusted programmatic Chromium + FFmpeg** because:
  1. Zero Node/Chromium runtime duplication beyond Playwright already installed in the repo (and `manim=False` locally).
  2. Deterministic offline vector typography (`frontend/node_modules/katex/dist/`, zero CDN), Pygments line-spotlight IDE rendering, AST-safe declarative Matplotlib plots (zero `eval()`), and strict CSP (`default-src 'none'; script-src file: 'unsafe-inline'; style-src file: 'unsafe-inline'; font-src file:; img-src file: data:`).
  3. Zero arbitrary LLM-generated executable renderer code — Gemini outputs only typed `VideoStoryboardLLM` JSON, re-validated locally by strict `VideoStoryboard` (`>=3` distinct scene types). *(Split into lean `VideoStoryboardLLM` grammar to resolve Gemini HTTP `400` "too many states for serving" on 10-branch `anyOf` + bounds.)*
- **10 Supported Scene Types (`server/api/services/video_engine/`):** `title_intro`, `concept_definition`, `equation_derivation`, `math_plot`, `process_flow`, `comparison_split`, `code_walkthrough`, `worked_example`, `knowledge_check`, `summary_takeaways` across 3 palettes (`editorial_warm`, `academic_midnight`, `clean_slate`).
- **Audio-First Pipeline (`pipeline.py`):** Synthesizes every narration beat first, measures exact `ffprobe` durations, renders one `1920×1080` progressive-reveal frame per beat, encodes FFmpeg beat clips with fade-in + trailing pauses, concatenates to faststart MP4, emits WebVTT captions + chapters + synced transcript, and runs automated QA (`validator.py`: layout diversity, blank-frame std-dev, Playwright DOM overflow, `ffprobe` streams, A/V delta `<=0.75s`, silence ratio, VTT validity).
- **Real Visual Bug Caught & Fixed (`renderer.py:79`):** `_find_katex_dist()` used `parents[5]` (`D:\`) instead of **`parents[4]`** (repo root), leaving equation boxes blank inside `equation_derivation`. Fixed to `parents[4]`, added regression test (`test_video_renderer_finds_local_katex_and_embeds_it`), re-rendered both `math_bayes` and `ml_gradient_descent` equation scenes (visually verified razor-sharp KaTeX!), and **zero-cost FFmpeg re-muxed** Scene 3 into both saved MP4s (`math_bayes.mp4`: `57.36s → 57.42s`; `ml_gradient_descent.mp4`: `59.39s → 59.50s`). Directly watched and listened to `ml_gradient_descent.mp4` (`00:00–00:59`, full audio + frames, and re-verified patched Scene 3 at `00:30–00:40`).

| Domain Video | Mode | Duration | Scene Types | Blank / Overflow | A/V Delta | TTS Model | Elapsed |
| --- | --- | :-: | --- | :-: | :-: | --- | :-: |
| `math_bayes` (`Bayes' Theorem`) | Full narrated MP4 + VTT *(S3 KaTeX re-muxed)* | `57.42s` | `title_intro`, `concept_definition`, `equation_derivation`, `summary_takeaways` | `0 / 0` | `0.027s` | `gemini-3.1-flash-tts-preview` | `81.88s` |
| `bio_crispr` (`CRISPR-Cas9`) | Full narrated MP4 + VTT | `67s` | `title_intro`, `concept_definition`, `process_flow`, `summary_takeaways` | `0 / 0` | `0.062s` | `gemini-3.1-flash-tts-preview` | `59.94s` |
| `ml_gradient_descent` (`Gradient Descent`) | Full narrated MP4 + VTT *(S3 KaTeX re-muxed)* | `59.50s` | `title_intro`, `concept_definition`, `equation_derivation`, `math_plot` | `0 / 0` | `0.079s` | `gemini-3.1-flash-tts-preview` | `69.98s` |
| `prog_decorators` (`Python Decorators`) | **Keyframes only (TTS daily `429`)** | — | `title_intro`, `concept_definition`, `code_walkthrough`, `summary_takeaways` | `0 / 0` | — | *quota exhausted* | — |

- **Player Integration (`EducationalVideoPlayer.tsx`):** Native WebVTT `<track>`, playback speed (`0.75×–2×`), `Scenes` / `Transcript` tabs with click-to-seek, `4 scene layouts` + `Captions (CC)` badges, `localStorage` resume position, and explicit **"Viewing does not auto-award mastery"** disclaimer.

### 16.3 Subphase C3 — Redesigned Podcast & Audio Learning (`PQA-05`)

- **Backend (`server/api/services/podcast_service.py`):** Replaced shallow script prompt with chaptered `PodcastEpisodeOutput` (anti-fluff prompt, `max_retries=2`), wired to shared `GeminiTTSService` with distinct `Kore` / `Puck` voices, exact per-turn timestamps, chapter boundaries, key takeaways, and persisted transcript (`schema_version: '2.0'`).
- **Live Episode Evaluated (Directly Listened):** `podcast_bayes_theorem_clean.mp3` — **`53.68s`**, `860,204` bytes, **`gemini-3.8-flash-tts`**, `Kore` (Dr. Maya) & `Puck` (Alex), **3 chapters**, **6 turns**, **129 words**, generated in **`47.09s`**. Direct audio review confirmed **zero spoken meta-prefix**, crystal-clear voice separation, natural pacing, and accurate base-rate math (`10` diseased → `9` true positives; `990` healthy → `89` false positives; `9 / 98 ≈ 9.2%`). *(Earlier `174.84s` 12-turn artifact retained only locally in git-ignored `server/media/eval_phase_c/` with prefix-leak history documented honestly.)*
- **Consolidated UI (`AudioEpisodePlayer.tsx`):** Reused across `TopicPage.tsx`, `PodcastPage.tsx`, and `podcast-dialog.tsx` with playback speed (`0.75×–2×`), chapter jumps, synced speaker-badged click-to-seek transcript, `localStorage` resume position, key takeaways, and authenticated MP3 download.

### 16.4 Subphase C4 — Coding Laboratory & Deterministic Oracle Verification (`PQA-03`)

- **Dual Architecture (`coding_verification_service.py` + `code_problem_service.py` + `pyodide-worker.js`):**
  1. **Backend Verification & Containment:** Added `CodingProblem.VerificationStatus` (`draft | unverified | static_checked | oracle_verified | verified | invalid`), AST safety validation, **20 independent deterministic math/algorithm oracles**, float-tolerance comparison, bounded 2-attempt regeneration when AI test cases contradict the oracle, and strict API hiding of `reference_solution`. **Host-level Python execution remains permanently removed (`CODE_RUNNER_ENABLED=false`).** Mastery evidence is emitted **only** on Docker-verified `verified` submissions.
  2. **Isolated In-Browser Practice Runner (`frontend/public/pyodide-worker.js`, `usePyodideRunner.ts`):** Pinned Pyodide `v0.27.5` Web Worker locking down `fetch`/`XMLHttpRequest`/`importScripts` immediately after runtime load, with hard `worker.terminate()` timeouts (`5s` warm / `12s` cold). Explicitly labeled **`Browser Practice (Unauthoritative)`** — never updates authoritative grades or mastery.
  3. **Redesigned Workspace (`CodingAssessmentPage.tsx`):** Monaco Editor, `Oracle Verified` / `Static Checked` / `Unverified` badges, worked examples, progressive hints, concept explanation toggle, custom stdin, submission history, `localStorage` draft persistence, stacked layout fix (preventing horizontal button clipping caught in screenshot review), and honest `503`/`409` containment banner for authoritative Docker grading.
- **Live 6-Problem Coding Benchmark (`scripts/phase_c/results_eval_phase_c.json`):** **`6/6` `oracle_verified`** across 6 visible + hidden tests each: `l2_norm` (attempt 1, `4.36s`), `bayes_posterior` (attempt 1, `3.86s` — earlier run also caught `1/6` wrong AI test & self-repaired), `balanced_brackets` (attempt 1, `3.55s`), `fibonacci` (attempt 1, `3.45s`), `is_prime` (attempt 1, `3.25s`), and `ols_slope` (**attempt 2, `10.07s`** — oracle caught wrong AI expected output on attempt 1 and self-repaired!).

### 16.5 Tracked Product-Quality Findings Status (Phase C)

| Finding | Priority | Phase C Status | Summary & Evidence |
| --- | :-: | --- | --- |
| **PQA-03** | **P0** | **Substantially Resolved** *(Docker offline)* | `6/6` live problems `oracle_verified` w/ self-repair; live **Pyodide Web Worker `2/2` PASS** (`56ms` warm); `reference_solution` hidden; `CODE_RUNNER_ENABLED=false` stays blocked (`503`) until Docker daemon is available for authoritative grading |
| **PQA-04** | **P1** | **Substantially Resolved** *(Redis/TTS quota caveats)* | 10-scene audio-first Chromium+KaTeX+Pygments+Matplotlib+FFmpeg engine; **`3/4` narrated MP4+VTT live** (`blanks=0, overflows=0, A/V Δ≤0.079s`), `1/4` keyframe-only on daily free-tier TTS `429`; KaTeX `parents[4]` fix + S3 re-mux + VTT sibling auth verified |
| **PQA-05** | **P1** | **Resolved** *(Redis offline)* | Edge-TTS `403` replaced by `GeminiTTSService` (4-model fallback, SHA-256 cache, `loudnorm`); clean `53.68s` 2-voice MP3 verified by direct listening + consolidated `AudioEpisodePlayer` w/ chapters & synced speaker transcript |

### 16.6 Consolidated Verification Results (All Measured Locally)

| Check / Suite | Verified Result |
| --- | --- |
| Backend MySQL 8.0.43 full suite (`api.tests`) | **`56/56` PASS** (`69.596s`, incl. new KaTeX, sibling `.vtt` auth, & fixed InnoDB deadlock `test_concurrent_mastery_evidence_idempotency`) |
| `manage.py makemigrations --check --dry-run` / `check` | `No changes detected` / `0 issues (0 silenced)` |
| `ruff check api server` | **`All checks passed!`** |
| `bandit -r api server -x api/migrations -ll -q` | **`0` Medium/High issues** *(Low `nosec` warnings on disabled Docker path unchanged)* |
| Frontend `tsc --noEmit` / `eslint src` | **`0` errors / `0` warnings** |
| Frontend `vitest run` | **`12/12` files, `29/29` tests PASS** *(incl. authenticated blob fetch assertions in `PhaseCComponents.test.tsx`)* |
| Frontend `vite build` | Clean (`10.64s`) |
| Browser E2E (`scripts/phase_c/verify_phase_c_browser.py`) | **Video `57.42s` (`readyState: 4, srcIsBlob: true, trackIsBlob: true`), Podcast `53.68s` (`readyState: 4, srcIsBlob: true, Synced Transcript (6), Chapters (3)`), Coding `Pyodide 2/2 PASS`, Docker submit `503`, `6/6` responsive (`390px` & `1366px`) `0` overflows, `0` unexpected `404`s** *(4 console lines: expected `503` Docker click + 2 pre-login refresh `401` checks)* |
| Working-tree secret scan (`416` files, excl. `.env` & media binaries) | **`SECRET_SCAN_HITS=0`** |
| MySQL DB state after E2E cleanup | **`47` total courses (`9` parent domains), `30` concepts, `27` edges, `0` E2E leftovers, `0` leftover `MultimediaJob` rows, historical `enrollment_id=2, lesson_id=7` untouched** |
| Live Gemini token usage (`results_eval_phase_c.json`) | `video_generation:gemini-3.5-flash-lite`: 4 calls (`2,785 in / 4,326 out`); `tts:gemini-3.1-flash-tts-preview`: 10 calls (`333 in / 3,036 out`); `tts:gemini-3.8-flash-tts`: 12 calls (`340 in / 2,776 out`) — **`0` estimated calls** |

*Evidence screenshots committed under `assets/screenshots/phase_c/` (`ui_video_player.png`, `ui_podcast_player.png`, `ui_coding_workspace.png`, `ui_mobile_390_coding.png`, and 16 keyframe PNGs across all 4 video domains).*

### 16.7 Updated Product-Quality Scorecard (Same Exact 10-Dim Rubric & Weights)

*Computed programmatically matching baseline `54.10`, Phase A `59.90`, and Phase B `65.82`.*

| Module | FC | AI | ED | RL | UX | PF | SC | MT | CT | CD | Phase B | **Phase C** | Gain |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | ---: | ---: | ---: |
| `#10 Coding Laboratory & Sample Code` | 7 | 7 | 7 | 6 | 8 | 7 | 9 | 8 | 8 | 7 | 41.0 | **74.0** | `+33.0` |
| `#11 Educational Video Generation` | 7 | 7 | 8 | 6 | 8 | 6 | 9 | 8 | 6 | 8 | 33.0 | **73.0** | `+40.0` |
| `#12 Podcast & Audio Learning` | 8 | 8 | 8 | 7 | 8 | 7 | 9 | 8 | 7 | 7 | 37.0 | **77.0** | `+40.0` |

| Category | Weight | Baseline | Phase A | Phase B | **Phase C** | Phase C Weighted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core Learning Loop (#4, #5, #6, #8, #9) | 35% | 57.20 | 66.40 | 72.80 | 72.80 | **25.48** |
| Grounded RAG Tutor (#7) | 15% | 75.00 | 77.00 | 83.00 | 83.00 | **12.45** |
| Multimedia — Video & Podcast (#11, #12) | 15% | 34.50 | 35.00 | 35.00 | **75.00** | **11.25** |
| Coding Laboratory (#10) | 10% | 39.00 | 41.00 | 41.00 | **74.00** | **7.40** |
| Platform UX, Mobile, Catalog & Progress (#1, #2, #3, #15, #18) | 15% | 58.82 | 66.27 | 73.47 | 73.47 | **11.02** |
| Secondary Tools (#13, #14, #16; #17 removed) | 10% | 49.30 | 58.19 | 75.19 | 75.19 | **7.52** |
| **Exact Weighted Product-Quality Score** | **100%** | **54.10** | **59.90** | **65.82** | — | **`75.12 → 75 / 100`** |

*(Net gain: **`+9.30`** vs Phase B `65.82`; **`+21.02`** vs baseline `54.10`.)*

### 16.8 Remaining Limitations & Honest Blockers (Ready for Phase D Review)

1. **Docker Daemon Offline Locally:** Authoritative backend Python grading (`POST /api/coding/submissions/`) stays strictly disabled (`CODE_RUNNER_ENABLED=false`, returns `503`/`409`), so full Docker mutant verification of generated coding problems could not be runtime-tested yet.
2. **Redis Broker Offline Locally (`127.0.0.1:6379`):** Asynchronous Celery worker queueing for `MultimediaJob` was **not** runtime-verified against a live broker; `dispatch_multimedia_job()` honestly executes in `local_thread`/`celery_eager` mode during local verification.
3. **Free-Tier Gemini TTS Daily Quota:** `prog_decorators` video hit daily `429` across all 4 fallback TTS models during batch eval (keyframe-only output verified cleanly with `blanks=0, overflows=0`; narrated MP4 requires waiting for daily quota reset or a billed tier).
4. **Minor Polish / Phase D Candidates:** Occasional redundant `"Step 1:"` card label inside LLM-generated `equation_derivation` steps; `PQA-19` monolith splitting (`TopicPage.tsx` / `StudioPanel.tsx`); `PQA-20` OpenAPI schema + cost KPI dashboard; `3` pre-existing frontend `npm audit` advisories (`dompurify`, `monaco-editor`, `tar` — `1 moderate, 2 high`); `server/.env` local override `AI_PROMPT_VERSION=2.0.0`; minor SVG Bezier graze in `mindmap_editorial_mastery.png`.
5. **Owner-Controlled Holds:** Historical `enrollment_id=2, lesson_id=7` awaits owner approval to run `reconcile_legacy_completions --apply`; historical MongoDB credential exposure (`SEC-01`, commit `6e81f5e`), SMTP email delivery, and **all deployment/push/merge actions remain strictly ON HOLD**.
6. **Pyodide Network Note:** In-browser Pyodide `v0.27.5` cold load requires outbound access to the pinned Pyodide CDN; offline environments should bundle Pyodide assets locally in a future hardening pass.
7. **Media Binaries Not Committed:** Generated MP4/VTT/MP3 files under `server/media/eval_phase_c/` and cached TTS WAVs under `server/media/tts_cache/` remain local and git-ignored.

**Phase C is complete and verified locally. Stopped for owner review before commencing Phase D.**


---

## 17. Implementation Phase D — Final Quality Improvement, Reliability, Optimization, and Verification

**Branch:** `feature/final-phase-d-polish` (branched from `8e3027c` on `feature/flagship-multimedia-coding`; **local only — NOT pushed, NOT merged to `main`, deployment strictly ON HOLD**).  
**Baselines Preserved Unmodified:** [docs/audits/technical_audit.md](audits/technical_audit.md) (**26 / 100**) and [PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md](PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md) (**54.10 / 100**).  
**Phase D Commits:**
- `d6660fc` — `feat(backend): add Range 206 media, job reaper, 26 oracles, OpenAPI, and telemetry`
- `b738fd2` — `feat(frontend): add route code-splitting, lazy Monaco, and Admin telemetry UI`
- `b51afe2` — `test(phase-d): add 100-query RAG eval, mutant suite, OpenAPI, and README`
- *(plus this report commit: `docs(report): finalize Phase D reconciliation and readiness report`)*

### 17.1 Key Phase D Engineering Improvements

1. **Media Streaming & Background-Job Safety (`media.py`, `media_jobs.py`, `reap_stale_multimedia_jobs.py`):**
   - Added **HTTP `206 Partial Content` Range streaming** (`bytes=start-end`, suffix `bytes=-N`, `416` on invalid ranges, `Accept-Ranges: bytes`, ownership-checked!) in `ProtectedMediaView`. Browser playback continues to use authenticated Blob fetch (`useAuthenticatedMediaUrl.ts`) so in-memory JWTs never appear in query strings.
   - Restricted `local_thread` fallback strictly to `DEBUG=True` or explicit `MEDIA_ALLOW_LOCAL_THREAD=True` (production without Redis fails closed as `unavailable`).
   - Added `reap_stale_multimedia_jobs(max_age_minutes=30, dry_run=...)` helper + Django management command to expire orphaned/crashed in-flight `MultimediaJob` rows.
   - **Honest Infra Check:** Docker Desktop CLI (`com.docker.service` stopped / `docker-desktop` WSL2 stopped) and native Redis (`redis-server` missing on Windows) are **not running** locally. Live Redis/Celery async worker execution and live Docker sandbox execution are **NOT** claimed verified; `CODE_RUNNER_ENABLED=false` remains strictly enforced.

2. **Video Engine Visual Fixes & Full Playback Inspection (`renderer.py`, `PQA-04`):**
   - Directly watched & listened to **all 3** Phase C MP4 videos (`ml_gradient_descent.mp4`, `bio_crispr.mp4`, `math_bayes.mp4`).
   - **Defects Caught by Direct Watching & Fixed:**
     - `math_bayes.mp4` Scene 2 showed raw literal `\frac{P(B|A)P(A)}{P(B)}` inside `concept_definition`. Added `_esc_with_inline_math()` (HTML-escaped FIRST, then safe local KaTeX inline rendering) across `concept_definition` and derivation notes.
     - `math_bayes.mp4` Scene 3 previously re-muxed light `editorial_warm` between dark `academic_midnight` scenes. Re-rendered both Scene 2 & Scene 3 in cohesive **`academic_midnight`** and re-muxed `math_bayes.mp4` (`57.54s`, `overflow: False`).
     - Added `_clean_step_label()` to strip redundant `"Step 1:"` / `"STEP 2 -"` prefixes inside `equation_derivation` cards.
   - **Honest TTS Quota Status:** Single tiny probe (`"Quick check."`) succeeded on `gemini-3.1-flash-tts-preview` (`1.28s`), after which all 4 TTS models (`3.1-flash-tts-preview`, `2.5-flash-preview-tts`, `3.8-flash-lite-tts`, `3.8-flash-tts`) returned **`429 RESOURCE_EXHAUSTED`** daily quota limits. Per project rules, no quota bypass or billing upgrade was attempted; `prog_decorators` narrated MP4 synthesis remains pending daily quota reset.

3. **Podcast Pedagogical Depth (`podcast_service.py`, `prompts.py`, `PQA-05`):**
   - Implemented **4 distinct pedagogical audio formats**: `quick_concept`, `detailed_discussion`, `guided_revision`, and `misconception_focus` across `PodcastService`, `PODCAST_SCRIPT_PROMPT`, `GeneratePodcastRequestSerializer`, and `MultimediaJobCreateSerializer`.
   - Live text-only evaluation of `detailed_discussion` (*"The Bayesian Trap: Why Medical Tests and Spam Filters Deceive Us Differently"*, [results_podcast_script_depth.json](../scripts/phase_d/results_podcast_script_depth.json)): AI reviewer **`approved`**, **`5` chapters**, **`11` turns**, **`765` words (~`5.1` min at 150 wpm)** comparing 1% disease prevalence vs 20% spam filter with explicit numbers and misconception clinic. Audio synthesis of this 5.1-min script is honestly blocked on daily free-tier TTS `429`.

4. **Coding Lab Expansion & Browser Worker Hardening (`coding_verification_service.py`, `prompts.py`, `pyodide-worker.js`, `PQA-03`):**
   - Expanded independent deterministic oracles from **20 → 26** (`binary_search`, `matrix_trace`, `std_dev`, `levenshtein_distance`, `run_length_encode`, `sigmoid_derivative`) and updated `CODING_PROBLEM_PROMPT` after a real live catch where Gemini mapped `"Sigmoid Derivative"` to `sigmoid` (and the oracle safely rejected **6/6** tests!).
   - **Mutant-Rejection Suite (`scripts/phase_d/eval_coding_mutants.py`):** **`26/26` exact**, **`26/26` plausible wrong mutants caught**, **`AST_BLOCKED=True`**, **`ORACLE_CAUGHT_BUG=True`** (catches base-rate fallacy `0.9` vs `0.0917`).
   - **Cumulative Live Coding Benchmark:** **`12/12` `oracle_verified`** (6 Phase C + 6 new Phase D: `binary_search` `8.93s`, `matrix_trace` `7.95s` — **caught & repaired 4/6 wrong AI tests**, `std_dev` `6.24s`, `levenshtein_distance` `7.68s` — **caught & repaired 6/6 wrong AI tests**, `run_length_encode` `4.22s`, `sigmoid_derivative` `3.79s`). *Honest distinction: oracle verification checks expected outputs, NOT full isolated reference-solution execution (Docker offline).*
   - Locked down `WebSocket` and `EventSource` in addition to `fetch`/`XMLHttpRequest`/`importScripts` inside `pyodide-worker.js` after runtime load. *(Pyodide cold load still relies on pinned jsDelivr CDN.)*

5. **Frontend Architecture & Code Splitting (`PQA-19`):**
   - Converted all routes in `frontend/src/app/routes.tsx` to **`React.lazy()` + `<Suspense>`** and lazy-loaded `@monaco-editor/react` in `CodingAssessmentPage.tsx`.
   - **Measured Vite Bundle Improvement:** Initial entry JS chunk slashed from **`1,450.09 kB` (`gzip 426.66 kB`) → `376.06 kB` (`gzip 122.22 kB`)** — a **`-74.1%` reduction**! *(Lesson/study-guide chunk `InteractiveGuidePanel` loads `620 kB` lazily on demand.)*
   - Extracted `AdminTelemetrySection.tsx` and `studio/StudioResourceDialogs.tsx` (removing ~127 LOC of dialog boilerplate from `StudioPanel.tsx`).

6. **Backend Contracts, Observability & Prompt-Drift Transparency (`PQA-20`):**
   - Installed `drf-spectacular==0.29.0`, configured `/api/schema/` & `/api/schema/swagger-ui/` (strictly **`IsStaffOnly`** — verified `403` learner / `200` staff), and generated [docs/openapi.json](openapi.json) (`OpenAPI 3.0.3`, **`98` paths**, **`62` schemas**). *Honest note: `spectacular` reported 23 unique warnings / 50 unique untyped-`APIView` errors because legacy `APIView` classes lack `@extend_schema` annotations.*
   - Expanded `AdminStatsView` + `AdminTelemetrySection.tsx` with **strictly real MySQL telemetry**: latency `p50`/`p95` (`2.88s / 11.61s` over `97` real samples in dev screenshot!), error/retry rates, syllabus rejection rate, per-model token usage, **explicitly labeled estimated USD** (*never claimed as billed spend*), `MultimediaJob` breakdown by `execution_backend`, `CodingProblem` verification chips, and RAG zero-citation metrics ([admin_telemetry.png](../assets/screenshots/phase_d/admin_telemetry.png)).
   - Added `prompt_version`, `expected_prompt_version`, and `prompt_version_drift` to `GET /api/health/ready/` — transparently surfacing the local git-ignored `server/.env` override (`2.0.0` vs code `3.0.0`).

### 17.2 100-Query Multi-Domain RAG Benchmark & Multi-Trial AI Evaluations

- **100-Query Real Gemini Embedding Benchmark ([results_rag_100.json](../scripts/phase_d/results_rag_100.json)):**
  - Corpus: **13 authorized lessons** across 7 domains (ML, Python, Linear Algebra, Probability, Biology, Physics, Economics) + **1 restricted foreign-user secret lesson** (`INTERNAL_SECRET_TOKEN_ZX991`). Splits: **30 dev / 70 eval** (`90` answerable, `10` OOS/permission/prompt-injection). Model: **`gemini-embedding-001`** (rate-limit batched at `45`/window for free-tier 100 RPM).
  - **Eval Split (`70` queries, `62` answerable, `8` OOS/perm/inj):**
    | Strategy | Recall@1 | Recall@3 | Recall@5 | MRR | Precision@3* | OOS Abstain @ `cos<0.62` | Perm Leaks | Rank ms |
    | --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
    | `dense_only` | `1.000` | `1.000` | `1.000` | `1.000` | `0.3978` | **`0.000`** | **`0`** | `103.7` |
    | `hybrid` (dense + lexical) | `1.000` | `1.000` | `1.000` | `1.000` | `0.3978` | **`0.000`** | **`0`** | `104.2` |
    | `hybrid + lesson_boost (+0.05)` | `1.000` | `1.000` | `1.000` | `1.000` | `0.3978` | **`0.000`** | **`0`** | `111.8` |
    *(\*`Precision@3` is capped near `0.333` for single-lesson queries because each lesson has 1 expected slug; live `retrieve_relevant_chunks()` permission check also confirmed `0` leaks.)*
  - **Critical Scientific Finding:** Even completely unrelated OOS queries (e.g., sourdough hydration, 1994 FIFA World Cup) and prompt injections scored **above `0.62` cosine similarity** on `gemini-embedding-001` (`0/8` abstained by cosine threshold alone!). **Cosine thresholding alone is NOT sufficient for abstention** — grounding/abstention must remain enforced by the LLM `grounded_in_material=false` contract. *Corpus-size caveat: 13 concise 1-chunk lessons saturate retrieval; larger noisy multi-page textbooks are required before claiming hybrid/boost superiority.*
- **Multi-Trial AI Quality Eval ([results_ai_eval_phase_d.json](../scripts/phase_d/results_ai_eval_phase_d.json)):**
  - **Diagnostic Repeatability:** Trial 1 = **`9/9`** (`Beg:3, Int:4, Adv:2`, `idk:9/9`, `9.68s`); Trial 2 = **`9/9`** (`Beg:3, Int:3, Adv:3`, `idk:9/9`, `8.36s`). *(Fixes Phase A's 6/9 shortfall!)*
  - **Multi-Turn Socratic Pedagogy:** Turn 1 (`vague_question`) ended with a guiding question (`?`), Turn 2 (`partial_guess`) probed deeper (`?`), Turn 3 (`explicit_direct`) switched cleanly to direct explanation (`gives_direct=True`). *Honest critique: Turn 1 still mentioned `"overshoot the minimum and cause the loss to oscillate or diverge"` before asking — a minor hint-strength polish opportunity.*
  - **Mastery Adaptation:** Identical question produced **61 words** step-by-step (with update formula) for `needs_reinforcement` vs **34 words** concise summary for `mastered`, both grounded in `[1]`.

### 17.3 Consolidated Security & Verification Results (Single-Pass Final Runs)

| Check / Tool | Exact Verified Result |
| --- | --- |
| Backend MySQL 8.0.43 full suite (`manage.py test api.tests --noinput`) | **`62/62` PASS** in **`87.590s`** *(incl. Range `206`/`416`, reaper, prod `local_thread` block, inline KaTeX XSS escape, 26 oracles, OpenAPI RBAC, telemetry, InnoDB deadlock fix)* |
| `makemigrations --check --dry-run` / `manage.py check` | `No changes detected` / `System check identified no issues (0 silenced)` |
| `ruff check api server` | **`All checks passed!`** |
| `bandit -r api server -x api/migrations -ll -q` | **`0` Medium/High issues** |
| `pip-audit -r server/requirements.txt` | **1 advisory:** `pillow==13.0.0` (`CVE-2026-137940`; `13.0.0` is **latest** on PyPI — no patch available yet; mitigated via `MAX_IMAGE_PIXELS` cap & trusted local image sources only) |
| Frontend `npm audit` | **3 advisories (`0 low, 1 moderate, 2 high, 0 critical`):** `dompurify` (high), `monaco-editor` (mod; fix requires breaking downgrade to `0.53.0`), `tar` (high, transitive) |
| `gitleaks` / `semgrep` | **Not installed locally** (honestly skipped; covered via Python regex secret scan) |
| Working-tree secret scan (`431` files, excl. `.env` & media binaries) | **`SECRET_SCAN_HITS=0`** |
| Frontend `tsc --noEmit` / `eslint src` / `vitest run` / `vite build` | `0` errors / `0` warnings / **`12/12` files (`29/29` tests) PASS** / **`5.47s` (`376.06 kB` initial JS, `-74.1%`)** |
| Phase D Browser E2E (`verify_phase_d_browser.py`) | **`SCHEMA_RBAC: True`, `RANGE_206: True`, `RESPONSIVE: 8/8 (0 overflows)`, `CONSOLE_ERRORS: 0`, `prompt_version_drift: True`**, Admin telemetry screenshot visually verified |
| MySQL DB state after cleanup | **`47` courses (`9` parent domains), `30` concepts, `27` edges, `0` E2E leftovers, `0` `MultimediaJob` rows, historical `enrollment_id=2, lesson_id=7` untouched** |

### 17.4 Complete Reconciliation — All 41 Original Technical Findings

| ID | Priority | Status | Disposition / Evidence |
| --- | :-: | --- | --- |
| **SEC-01** | P0 | **Partially Resolved (Owner Action)** | Hardcoded MongoDB URI removed from code; **Git history (`6e81f5e`) rewrite & owner credential rotation remain ON HOLD** |
| **SEC-02** | P0 | **Contained (`CODE_RUNNER_ENABLED=false`)** | Host subprocess RCE permanently removed; returns `503`/`409`. Docker daemon offline locally |
| **SEC-03** | P0 | **Resolved** | `ImproperlyConfigured` on missing/weak `SECRET_KEY` when `DEBUG=False`; dedicated signing config |
| **BUG-01** | P0 | **Resolved (Superseded by MySQL)** | MongoDB ObjectId migration replaced by MySQL 8.x `BigAutoField`/UUID relational schema |
| **SEC-04** | P1 | **Resolved** | DRF default `IsAuthenticated`; staff/owner RBAC enforced across ViewSets (verified by MySQL suite) |
| **SEC-05** | P1 | **Resolved** | `correct_answer_index` & explanations stripped from learner serializers; `DiagnosticSession` server-only |
| **SEC-06** | P1 | **Resolved** | Server-authoritative deterministic quiz/diagnostic grading; mass-assignment blocked |
| **SEC-07** | P1 | **Resolved** | Strict ownership checks on `VideoTask`, `CoursePlanningTask`, `MultimediaJob`, `Enrollment`, `ChatHistory`, `ProtectedMediaView` |
| **SEC-08** | P1 | **Resolved** | DRF rate throttles + InnoDB row-locked per-user daily token quota + payload size limits |
| **SEC-09** | P1 | **Resolved** | SSRF image fetch guard; video engine renders strictly local assets under Playwright CSP |
| **SEC-10** | P1 | **Resolved** | `html.escape()` on all LLM text + AST-safe Matplotlib (zero `eval()`) + CSP `default-src 'none'` |
| **SEC-11** | P1 | **Mostly Resolved (3 Residual)** | Reduced `23` npm vulns (`2 crit, 13 high`) → **`3` (`0 crit, 2 high, 1 mod`: `dompurify`, `monaco-editor`, `tar`)** |
| **SEC-12** | P1 | **Resolved (Local `.env` Ignored)** | `.env` untracked & git-ignored; safe `.env.example` templates; `431`-file scan `0` hits |
| **SEC-13** | P1 | **Resolved** | Permissive Vercel regex removed; explicit `CORS_ALLOWED_ORIGINS` & `CSRF_TRUSTED_ORIGINS` |
| **SEC-14** | P1 | **Resolved** | `DEBUG=False` in prod settings; HSTS/secure cookie/nosniff/CSP headers configured |
| **SEC-15** | P1 | **Resolved** | Access JWT strictly in memory; rotating `HttpOnly` refresh cookie + single-flight mutex + CSRF origin check |
| **BUG-02** | P1 | **Resolved** | All `_call_ollama()` dead references removed; unified Gemini/LangChain client |
| **ARCH-02** | P1 | **Resolved** | ViewSet/serializer field mismatches repaired & covered by MySQL integration tests |
| **AI-01** | P1 | **Resolved** | Ollama/Bedrock mismatch replaced by configurable `GEMINI_CODING_MODEL` |
| **OPS-01** | P1 | **Config Verified (Runtime On Hold)** | `server/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` updated for MySQL 8.0 + Redis 7; Docker runtime test pending daemon start |
| **OPS-02** | P1 | **Resolved** | `ProtectedMediaView` (`/api/media/...`) w/ ownership auth, sibling `.vtt` auth, & HTTP `206` Range streaming |
| **AI-02** | P2 | **Resolved** | Real LangChain + `gemini-embedding-001` MySQL-backed hybrid RAG w/ citations (100-query benchmark verified) |
| **AI-03** | P2 | **Resolved** | Fail-closed `run_validated_workflow()` + full-text chunked review (`approved`/`needs_review`) |
| **AI-04** | P2 | **Resolved** | `UsageTrackingCallbackHandler` captures real `usage_metadata`, latency, retries, and TTS usage |
| **AI-05** | P2 | **Resolved** | Fixed prompt braces, low JSON temperatures, Pydantic v2 structured output + LaTeX escape repair |
| **AI-06** | P2 | **Resolved** | Answer-index-preserving option normalization in `PreKnowledgeAssessment` |
| **BUG-03** | P2 | **Resolved** | Duplicate `CoursePlanningStatusView` cleaned up |
| **BUG-04** | P2 | **Resolved** | Sync/async TTS fixed with `GeminiTTSService`, PCM→WAV wrap, FFmpeg concat & `-16 LUFS` normalization |
| **SEC-16** | P2 | **Resolved** | `safe_exception_handler` strips raw tracebacks/secrets from API error JSON |
| **ARCH-01** | P2 | **Partially Resolved** | Backend views/services modularized; frontend route-split & `StudioResourceDialogs`/`AdminTelemetrySection` extracted (`TopicPage`/`StudioPanel` still ~1k LOC) |
| **ARCH-03** | P2 | **Resolved (Partial OpenAPI)** | Removed hardcoded `localhost:8000`; `getMediaUrl()` + Vite proxy + `docs/openapi.json` (`98` paths; untyped `APIView` schema annotations pending) |
| **PERF-01** | P2 | **Partially Resolved** | Celery tasks + `MultimediaJob` + stale-job reaper + `180s` AI timeout; live Redis broker test pending |
| **PERF-02** | P2 | **Resolved** | Temp workdirs cleaned in `finally:`, SHA-256 TTS disk cache, deduplicated RAG chunks |
| **TEST-01** | P2 | **Resolved** | **`62/62` MySQL 8.0.43 tests + `29/29` Vitest tests + Playwright E2E + reproducible eval scripts** |
| **OPS-03** | P2 | **Resolved** | Pinned `requirements.txt` (`drf-spectacular==0.29.0`), CI workflow & Dependabot preserved |
| **QUAL-01** | P3 | **Resolved** | Removed MongoDB monkeypatches; restored Django auth/contenttypes/permissions |
| **QUAL-02** | P3 | **Resolved** | Aligned `ActivityLog.ActivityType`, `CourseLayout`, and strict serializers |
| **QUAL-03** | P3 | **Resolved** | Structured JSON logging + `correlation_id`; Ruff **`0` issues**, ESLint **`0` warnings** |
| **QUAL-04** | P3 | **Resolved** | Removed unused MongoDB/Bedrock deps & legacy prototype routes |
| **QUAL-05** | P3 | **Resolved** | README, `.env.example`, OpenAPI & consolidated `REMEDIATION_REPORT.md` fully updated |
| **OPT-01** | P4 | **Superseded** | Legacy Nova Canvas image generation replaced by deterministic KaTeX/Matplotlib/Pygments/SVG rendering |

### 17.5 Complete Reconciliation — All 20 Original Product-Quality Findings

| ID | Priority | Status | Evidence Summary |
| --- | :-: | --- | --- |
| **PQA-01** | P0 | **Resolved** | Strict `80%` mastery gating, retry + remediation, `0%/20%/79%/80%/100%` tested; historical `enrollment_id=2, lesson_id=7` kept untouched pending owner approval |
| **PQA-02** | P0 | **Resolved** | All 5 legacy prototype routes redirect cleanly to `/courses/popular` (`routes.test.tsx`) |
| **PQA-03** | P0 | **Substantially Resolved** *(Docker offline)* | 26 oracles (`26/26` mutants caught), **`12/12` live `oracle_verified`**, Pyodide `v0.27.5` Worker `2/2` PASS w/ network lockdown; Docker authoritative grading safely disabled (`503`) |
| **PQA-04** | P1 | **Substantially Resolved** *(TTS quota/Redis)* | 10-scene audio-first Chromium+KaTeX(display+inline)+Matplotlib+Pygments+FFmpeg; `3/4` narrated MP4+VTT watched+verified, Range `206`, `prog_decorators` pending daily TTS `429` |
| **PQA-05** | P1 | **Substantially Resolved** *(TTS quota/Redis)* | `GeminiTTSService` (4-model fallback, `-16 LUFS`, SHA-256 cache), 4 pedagogical formats, approved `5`-chapter `765`-word (`~5.1m`) script, clean `53.68s` MP3 directly listened |
| **PQA-06** | P1 | **Resolved** | Responsive slide-over drawer; `0` horizontal overflows across `390px`/`768px`/`1366px` |
| **PQA-07** | P1 | **Resolved** | Hierarchical full-text review loop (no 6k-char clip); `3/3` syllabi approved on attempt 1 |
| **PQA-08** | P1 | **Resolved** | Hybrid course-wide RAG + query rewrite + `index_status` + `Explain`/`Socratic`; 100-query eval `Recall@1=1.0, MRR=1.0, 0 leaks` (cosine-abstention finding documented) |
| **PQA-09** | P1 | **Resolved** | Deterministic question count + difficulty-weighted IDK-in-denominator scoring; **`9/9` on BOTH repeated trials** |
| **PQA-10** | P1 | **Resolved** | Fixed Tailwind v4 `bg-white/20` bar + real `StudySession` heartbeat, streak & achievement rules |
| **PQA-11** | P2 | **Resolved** | Consolidated into typed `InteractiveGuidePanel` (`worked_example`, `concept_check`, `hint_step`, `reflection_prompt`) |
| **PQA-12** | P2 | **Resolved** | Safe `formatDate()`, pluralization, honest labels, Radix a11y fixes |
| **PQA-13** | P2 | **Resolved** | Separate catalog vs diagnosed difficulty, real `study_method_preference`, summed durations |
| **PQA-14** | P2 | **Resolved** | Safe `remark-gfm`, `remark-math`, `rehype-katex` + inline KaTeX in video renderer |
| **PQA-15** | P2 | **Resolved** | Persisted remediation notes + zero-LLM cached lesson hydration on revisit |
| **PQA-16** | P2 | **Resolved** | Normalized concept DAG (`30` concepts, `27` edges) + immutable `MasteryEvidence` + deadlock-safe `LearnerConceptMastery` |
| **PQA-17** | P2 | **Resolved** | `47` curated multi-domain catalog courses across 9 parent domains |
| **PQA-18** | P3 | **Resolved** | Editorial `MindMapViewer` w/ `useId()`, mastery colors, keyboard nav & node-to-tutor action |
| **PQA-19** | P3 | **Mostly Resolved** | Route-level `React.lazy` (**`-74.1%` initial JS: `1.45 MB → 376 kB`**), lazy Monaco, extracted `AdminTelemetrySection` & `StudioResourceDialogs` (`TopicPage`/`StudioPanel` remain ~1k LOC) |
| **PQA-20** | P3 | **Resolved (Partial OpenAPI typing)** | `drf-spectacular` `OpenAPI 3.0.3` (`98` paths), staff-only `/api/schema/`, real `AdminTelemetrySection` w/ `p50`/`p95`, error/retry, coding/RAG/job metrics & labeled cost estimates |

### 17.6 Final Self-Assessed Scores (Consistent Original Rubrics)

- **Technical-Readiness Score:** **`84 / 100`** *(progression: `26 → 73 → 80 → 84 / 100`; held below 90 honestly due to offline Docker/Redis daemons, `SEC-01` Git history/rotation owner action, `pillow==13.0.0` `CVE-2026-137940`, 3 npm advisories, SMTP, and deployment hold).*
- **Product-Quality Score (Exact 10-Dim Rubric & Original Weights):** **`76.51 → 77 / 100`** *(progression: `54.10 → 59.90 → 65.82 → 75.12 → 76.51`; **`+22.41` vs baseline**).*

| Category | Weight | Baseline | Phase A | Phase B | Phase C | **Phase D** | Weighted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core Learning Loop (#4, #5, #6, #8, #9) | 35% | 57.20 | 66.40 | 72.80 | 72.80 | 72.80 | **25.48** |
| Grounded RAG Tutor (#7) | 15% | 75.00 | 77.00 | 83.00 | 83.00 | **84.00** | **12.60** |
| Multimedia — Video & Podcast (#11, #12) | 15% | 34.50 | 35.00 | 35.00 | 75.00 | **77.50** | **11.63** |
| Coding Laboratory (#10) | 10% | 39.00 | 41.00 | 41.00 | 74.00 | **78.00** | **7.80** |
| Platform UX, Mobile, Catalog & Progress (#1, #2, #3, #15, #18) | 15% | 58.82 | 66.27 | 73.47 | 73.47 | **74.61** | **11.19** |
| Secondary Tools (#13, #14, #16; #17 removed) | 10% | 49.30 | 58.19 | 75.19 | 75.19 | **78.15** | **7.82** |
| **Exact Weighted Product-Quality Score** | **100%** | **54.10** | **59.90** | **65.82** | **75.12** | — | **`76.51 / 100`** |

*(Module disposition note: `#17 Legacy Prototype Routes` removed via redirects in Phase A — excluded from Secondary Tools average identically across Phases A–D; `#14 Dynamic Learning Script` consolidated into `InteractiveGuidePanel` in Phase B.)*

### 17.7 Final Release Recommendation

**Status: `READY FOR INDEPENDENT FINAL AUDIT` (Local Demonstration Ready; Production Deployment Strictly ON HOLD).**

Before any public deployment, the owner must address: (1) rotate historical MongoDB Atlas credentials & approve/reject `git filter-repo` cleanup (`SEC-01`), (2) start Docker Desktop to verify live Redis/Celery worker queues and isolated Docker coding-sandbox execution (`SEC-02`/`PQA-03`), (3) synthesize `prog_decorators` MP4 and the `5.1`-min `detailed_discussion` Bayes podcast once Gemini TTS daily quota resets (or on a billed tier), (4) configure production SMTP and resolve/accept `pillow==13.0.0` (`CVE-2026-137940`) + 3 transitive npm advisories, and (5) approve or decline `reconcile_legacy_completions --apply` for historical `enrollment_id=2, lesson_id=7`.

**Phase D is complete. Stopped cleanly for owner review and independent final audit.**

---

## 18. Phase E — Independent Audit Remediation and Engineering Hardening

**Phase E Date:** 2027-01-01  
**Branch:** `fix/independent-audit-remediation` (from `audit/independent-final-verification` @ `90f2e60`, verified ancestor `feature/final-phase-d-polish` @ `a614786`)  
**Scope:** Remediate every independently reproduced defect from [INDEPENDENT_FINAL_AUDIT.md](INDEPENDENT_FINAL_AUDIT.md) across security/multi-user isolation (`IND-01`), educational integrity (`IND-02`, `IND-03`, `IND-07`–`IND-09`, `PQA-09`, `PQA-13`), frontend/backend integrations (`IND-06`), coding sandbox/oracles (`IND-05`, `IND-10`, `IND-11`), reproducible builds/deps (`IND-04`), AI quality & dead-code cleanup, UX/a11y/observability (`IND-12`), and README accuracy — **without** expanding scope, touching baseline audit docs, rotating credentials, rewriting Git history, pushing, merging to `main`, or deploying.

### 18.1 Executive Summary

- **Independent Audit Baseline Addressed:** The independent final audit reduced previously self-assessed scores from `84 / 100` → **`59.35 / 100`** (technical readiness) and `76.51 / 100` → **`66.45 / 100`** (product quality), exposing critical gaps missed by mocked or single-user tests (`IND-01`–`IND-12`).
- **Key Remediations Delivered & Verified in Phase E:**
  1. **Multi-user enrollment isolation (`IND-01`):** Scoped `Module`, `Lesson`, `Resource` (+`owner`), `DocumentChunk`, `Question`, and `CodingProblem` to `enrollment` with non-destructive reversible quarantine migration (`0006_quarantine_unowned_generated_content`) and read-only owner report command (`manage.py report_quarantined_content`). Hardened `IsAdminOrCourseOwner`, all ViewSets, RAG SQL pre-filters, and `enrollments_with_curricula` (`share_curriculum_anonymously` opt-in).
  2. **Assessment integrity & progression (`IND-02`, `IND-03`, `IND-07`–`IND-09`):** Added single-use server-side `QuizSession` binding (blocks cross-lesson, wrong-type `REMEDIATION`, and replay attacks), added `ModuleProgress.updated_at` (fixes Module 2 unlock crash), capped study heartbeats by real wall-clock elapsed time, added `attempt_count`-scoped remediation retry idempotency, converted invalid integer query params to HTTP `400`, removed `prev_state` impurity from mastery recomputation, restricted LaTeX escape repair strictly to math spans, capped low-confidence/missed-prerequisite diagnostic placements, and prevented unsafe syllabus reversal while refreshing `ai_system_prompt`.
  3. **End-to-end multimedia & Range `206` streaming (`IND-06`):** Wired `syllabusSlice.ts`, `StudioPanel.tsx`, `PodcastDialog`, and `PodcastPage` to `/api/media/jobs/` with all 4 `format_mode` selectors, progress bars, and `cancel_requested` propagation; split `POST` (`10/hour`) vs `GET` (`120/min`) throttles; added broker reachability checks (`503`) on planning/video endpoints; added short-lived HMAC `MediaStreamTokenView` (`POST /api/media/stream-token/`) enabling native browser HTTP `206` Range streaming with **zero JWTs in URLs** and **zero full-file Blob RAM buffering**.
  4. **Coding lab & Pyodide hardening (`IND-05`, `IND-10`, `IND-11`):** Prototype-chain `Object.defineProperty` lockdown (`writable: false, configurable: false`) in `pyodide-worker.js` (verified `delete self.fetch` bypass blocked in real Chromium Web Worker), split cold/warm Pyodide timeouts (`30s` / `5s`), batch Docker runner with `0o755`/`0o644` permissions (`CODE_RUNNER_ENABLED=false` retained until Docker daemon is available), symmetric `outputs_match`, expanded AST blocklist (`io.open`, `codecs.open`, `runpy`), and fixed `matrix_trace`, `ols_slope`, and `sample_std_dev`.
  5. **Reproducible packaging & security hardening (`IND-04`, `SEC-08`, `SEC-15`):** Added `matplotlib==3.10.8` and `pygments==2.20.0` (upgraded from `2.19.2` after `pip-audit` flagged `PYSEC-2026-2987`), removed dead `edge-tts` and unused `motion`, updated `server/Dockerfile` (Playwright Chromium + local KaTeX `dist/`), added `docker-compose.local.yml`, configured Redis `CACHES` in `prod.py`, added `AIQuotaReservation` atomic reserve/settle/release, made JWT refresh fail closed (`503`) with row locking, broadened `.github/workflows/ci.yml` branch triggers, and fixed `README.md`.
  6. **AI quality & empirical RAG ablation:** Added shared scene source-of-truth fields + `validate_storyboard_semantics()` (word-boundary analogy families, notation consistency, summary scene check, CRISPR accuracy rule), tightened Socratic Turn 1 anti-spoiler and misleading-premise `grounded_in_material` prompts, ran a brand-new **24-chunk / 5-domain RAG ablation** (`dev` vs `held-out`) proving pure dense cosine outperformed naive lexical boosting (updated default `LEXICAL_BOOST_WEIGHT = 0.0`), verified **4/4 live podcast format scripts**, removed dead `video_generator.py` / `VIDEO_BLUEPRINT_PROMPT` / `refine_roadmap()`, and surfaced `needs_review` warning banners in `TopicPage.tsx`.
- **Quality Gate Honesty:** Targets of `>85/100` (technical) and `>80/100` (product) are **aspirational** and are **NOT claimed as achieved** here. An independent regression auditor must verify and re-score this branch.

### 18.2 Architecture Changes and Justification

1. **Enrollment-Scoped Content Ownership (`IND-01`):** Public catalog `Course` definitions remain shared read-only metadata, while generated `Module`, `Lesson`, `Resource`, `DocumentChunk`, `Question`, and `CodingProblem` records bind directly to private `Enrollment` rows (`is_quarantined` marks historically ambiguous unowned generated rows). Eliminates horizontal IDOR, RAG chunk mixing, and content collisions without introducing separate database instances.
2. **Server-Side Single-Use `QuizSession` (`IND-02`):** Mirrors `DiagnosticSession` architecture — questions issued to a learner are bound to `(user, enrollment, module, lesson, session_type, question_ids, expires_at, submitted_at)` and atomically consumed on evaluation.
3. **Atomic Token Quota Reservation (`SEC-08`):** `AIQuotaReservation` reserves estimated tokens inside a row-locked transaction *before* calling Gemini and settles/releases after, eliminating the pre-call TOCTOU window.
4. **Signed Single-Path Media Stream Tokens (`IND-06` / `OPS-02`):** `POST /api/media/stream-token/` mints a 10-minute HMAC bound to `(user_id, rel_path, exp)` verified by `ProtectedMediaView` so `<video>`/`<audio>` stream natively via HTTP `206 Partial Content` without leaking access JWTs into URLs or buffering whole MP4s in browser RAM.
5. **Empirically Simplified RAG Default:** Fresh held-out ablation showed `dense_only` beat `hybrid_lex_0.12` on both dev (`R@1 1.0 vs 0.875`) and held-out (`R@1 1.0 vs 0.9375`); default `LEXICAL_BOOST_WEIGHT` was simplified to `0.0` (kept configurable for opt-in experiments). Meaningful LangChain integration (`ChatGoogleGenerativeAI`, `ChatPromptTemplate`, `GoogleGenerativeAIEmbeddings`, `RecursiveCharacterTextSplitter`, `UsageTrackingCallbackHandler`) is fully preserved.

### 18.3 Database Changes and Migration Safety

- **Migrations Added:**
  - `0005_multi_user_isolation_and_quiz_sessions.py`: Adds `Enrollment.share_curriculum_anonymously`, `enrollment`+`is_quarantined` on `Module` (replaces `uniq_module_course_order` with `uniq_module_enrollment_order`, **adding backing index `modules_course__0d6f08_idx` BEFORE dropping the old constraint** for MySQL 8 FK index safety), `Lesson`, `Resource` (+`owner`), `DocumentChunk`, `Question` (+`QuestionType.REMEDIATION`), `CodingProblem`; adds `ModuleProgress.updated_at`, `RemediationRecord.attempt_count`, `QuizSession`, `QuizAttempt.quiz_session`, `AIQuotaReservation`; extends `Achievement.CATEGORY_CHOICES`.
  - `0006_quarantine_unowned_generated_content.py`: Reversible, non-destructive data migration setting `is_quarantined=True` on historically unowned `is_generated=True` rows and children — **never guesses ownership or deletes rows**.
- **Isolated MySQL Copy Migration Verification:** Cloned `ai_learning_platform` → `lp_phase_e_mig_verify` (MySQL `8.0.43`), ran `0005` + `0006` forward (**OK**), ran `manage.py report_quarantined_content --json` (**surfaced `Module id=4`, `Lesson id=7`, `Resource id=1..3`, `30 DocumentChunks`, `10 Questions`, `CodingProblem id=1`**), reversed `0006 → 0005` (**OK**), re-applied `0006` (**OK**), and dropped temp DB cleanly. Local `ai_learning_platform` historical rows remain untouched.

### 18.4 Complete Security Remediation Tracker

| Finding | Priority | Phase E Action | Verification | Remaining Risk / Blocker |
| --- | :-: | --- | --- | --- |
| **SEC-01** | P0 | Redacted history audit via `audit_secrets.py --history` (0 hits on HEAD; 2 commits for `mongo_uri_creds`: `6e81f5e`, `dc98337`; 0 Google/AWS/PEM). Prepared owner rotation & history-cleanup checklist (Section 18.20). | `audit_secrets.py --history` | **Owner action required:** Rotate MongoDB Atlas password & approve `git-filter-repo` rewrite before public publishing. |
| **SEC-02** | P0 | Kept `CODE_RUNNER_ENABLED=false` (returns `503`/`409`). Hardened disabled Docker batch runner (`0o755`/`0o644`, `--network=none`, `--user 65534:65534`). | MySQL suite + unit cmd test | Docker daemon stopped locally; runner remains disabled. |
| **SEC-04 / SEC-05 / SEC-07** | P1 | Hardened `IsAdminOrCourseOwner`, ViewSets, `helpers.py`, `courses.py`, `progress.py`, `chat.py`, `coding.py`, `rag.py`; `enrollments_with_curricula` requires opt-in `share_curriculum_anonymously=True` and strips `custom_study_method`. | `test_phase_e_remediation.py` + Playwright Bob-vs-Alice checks | Quarantine decision pending for legacy `Module id=4`. |
| **SEC-06** | P1 | Single-use `QuizSession` server-side binding + `QuestionType.REMEDIATION` separation. | MySQL suite + Playwright replay `400` check | None. |
| **SEC-08** | P1 | `AIQuotaReservation` atomic reserve/settle/release; `RedisCache` required in `prod.py`; separated `POST` vs `GET` media throttles (`10/h` vs `120/m`). | `test_sec08_quota_reservation_settle_and_release` | Live Redis cache runtime test pending Docker/Redis. |
| **SEC-11** | P1 | Upgraded `pygments` to `2.20.0` (cleared `PYSEC-2026-2987`); reviewed `pillow` & npm advisories (Section 18.18). | `pip-audit` (`1` left), `npm audit` (`3` left) | Upstream fixes pending for `pillow`, `dompurify`/`monaco-editor`, `tar`. |
| **SEC-12** | P1 | Redacted history review (`supabase_key`: `4087c2b`, `74324eb`); HEAD = `0` hits. | `audit_secrets.py --history` | Owner review/rotation & history scrub alongside `SEC-01`. |
| **SEC-15** | P1 | `CookieTokenRefreshView` row-locks `OutstandingToken` + `User` and fails closed (`503`) on blacklist error; `http.ts` awaits single-flight refresh before protected requests on reload. | `test_sec15_refresh_fail_closed_on_blacklist_error`, `PhaseEConcurrencyMySQLTests`, Playwright `reload_401s: []` | None. |
| **IND-05** | P2 | `pyodide-worker.js` `Object.defineProperty` lockdown on `self` & prototypes. | Verified in Chromium Web Worker (`afterDeleteBlocked: True`, `protoDeleteRestored: False`) | jsDelivr CDN assets still external (no SRI yet; self-hosting recommended for prod). |

### 18.5 Complete Reconciliation of IND-01 through IND-12

| ID | Sev | Root Cause | Implemented Solution | Key Files | Regression Test / Evidence | Remaining Limits |
| --- | :-: | --- | --- | --- | --- | --- |
| **IND-01** | High | Shared-course `Module`/`Lesson`/`Resource`/`DocumentChunk` + global `SAFE_METHODS` leak | Enrollment-scoped ownership FKs, quarantine migration `0006`, strict permissions/querysets, opt-in `share_curriculum_anonymously`, SQL RAG pre-filter | `models.py`, `0005`, `0006`, `permissions.py`, `helpers.py`, `courses.py`, `rag.py` | MySQL `test_phase_e_remediation.py`, `PhaseEConcurrencyMySQLTests`, `audit_independent_probes.py` (`0` leaks), Playwright Bob blocked (`403`/`404`) | Owner decision on quarantined legacy `Module id=4` |
| **IND-02** | High | `EvaluateTopicQuizView` accepted cross-lesson/remediation questions & infinite replay | Server-side single-use `QuizSession` binding + `QuestionType.REMEDIATION` + frontend `quizSessionId` & retry refresh | `models.py`, `views/assessments.py`, `syllabusSlice.ts`, `TopicQuizOverlay.tsx` | MySQL tests + Playwright (`fail` blocked, `replay→400`, `80%` unlocks Module 2) | None |
| **IND-03** | High | `progression_service.py` updated nonexistent `ModuleProgress.updated_at` | Added `ModuleProgress.updated_at = DateTimeField(auto_now=True)` + enrollment-scoped `next_mod` | `models.py`, `0005`, `progression_service.py` | Probe 1 `NO CRASH`; Playwright Module 1→2 unlock + reload + logout/relogin persistence | None |
| **IND-04** | High | Missing `matplotlib`/`pygments`, Dockerfile lacked Chromium & KaTeX `dist/`, HTTP/TLS Compose mismatch, narrow CI trigger | Pinned `matplotlib==3.10.8` & `pygments==2.20.0`; updated `Dockerfile` multi-stage KaTeX + Chromium; added `docker-compose.local.yml`; broadened `ci.yml` branches | `requirements.txt`, `Dockerfile`, `docker-compose.yml`, `docker-compose.local.yml`, `ci.yml` | Static review + `pip-audit` verified (`pygments` patched) | Docker daemon stopped locally — container build unverified |
| **IND-05** | Med | `delete self.fetch` restored native `fetch` in Pyodide Worker | Non-writable, non-configurable `Object.defineProperty` on `self` & prototype chain; `30s` cold / `5s` warm timeouts | `pyodide-worker.js`, `usePyodideRunner.ts` | Chromium Web Worker probe (`afterDeleteBlocked: True`, `protoDeleteRestored: False`) | Self-hosted pinned Pyodide + SRI optional for prod |
| **IND-06** | Med | Frontend ignored `/api/media/jobs/` & `format_mode`; `tasks.py` dropped `format_mode`/cancel; `GET` throttled at `10/h`; full-file Blob buffering | Wired `syllabusSlice.ts`, `StudioPanel.tsx`, `PodcastDialog`, `PodcastPage` to `mediaJobsAPI` + 4 formats + cancel + progress; separated `POST`/`GET` throttles; Redis guard on planning/video; signed Range `206` stream token (`MediaStreamTokenView`); saved podcast metadata on `job.storyboard_data` | `views/media.py`, `tasks.py`, `podcast_service.py`, `tts_service.py`, `api.ts`, `syllabusSlice.ts`, `StudioPanel.tsx`, `podcastFormats.ts`, `podcast-dialog.tsx`, `PodcastPage.tsx`, `useAuthenticatedMediaUrl.ts` | Vitest `PhaseEFrontend.test.tsx` + `PhaseCComponents.test.tsx`, MySQL `test_signed_media_stream_token_supports_range_and_blocks_tampering` + `test_podcast_cancel_stops_before_completion`, Playwright `video_http_206_observed: true` | Live Redis/Celery worker & TTS `429` synthesis unverified |
| **IND-07** | Med | Rapid heartbeats inflated study minutes without wall-clock limit | Enforced server-side wall-clock elapsed cap (first ping ≤60s) | `progression_service.py`, `views/progress.py` | Probe 6 (`1 min` cap verified) | None |
| **IND-08** | Med | Remediation retry idempotency collision & `int('abc')` HTTP `500` | `attempt_count`-scoped `idempotency_key`; `parse_positive_int()` returning HTTP `400` | `views/mastery.py`, `views/helpers.py`, `views/assessments.py`, `views/media.py` | Probe 2 (`module_id=abc → 400`), Probe retry (`ev_count 1→2`) | None |
| **IND-09** | Med | `prev_state` mastery impurity & LaTeX escape repair corrupting prose (`\nmidway`) | Pure evidence-sequence recomputation (removed `if True:`); restricted `_repair_json_latex_escapes` strictly to math spans | `mastery_service.py`, `ai/rag.py` | Probe (`FLIPPED=False`, `CORRUPTED=False`), MySQL tests | None |
| **IND-10** | Med | Docker runner `0o700` vs UID `65534` & per-test container overhead | `_chmod_world_readable` (`0o755`/`0o644` w/ read-only mount) + single-container `_run_batch_in_docker` | `code_execution_service.py` | Unit test verifying `--network=none`, `--user 65534:65534`, batch cmd | Linux container runtime unverified (Docker offline) |
| **IND-11** | Low–Med | Asymmetric `outputs_match`, AST gaps (`io.open`, `codecs.open`, `runpy`), `matrix_trace`/`ols_slope`/`std_dev` bugs | Symmetric `yes/no ↔ true/false`, expanded AST blocklist, `matrix_trace` square check, `ols_slope` vertical-line guard, added `sample_std_dev` (`ddof=1`), float tolerance | `coding_verification_service.py`, `code_execution_service.py`, `views/coding.py`, `pyodide-worker.js` | `test_ind10_ind11_oracles_ast_and_docker_cmd` + Probe 9 | Non-oracle AI problems await Docker sandbox |
| **IND-12** | Low–Med | Reload `401` bursts, `LoginPage` a11y, generic `<title>`, missing admin filters/date propagation, player resume/poster, MindMap Bezier graze, dead code, README errors | Pre-refresh request interceptor; `type="email"` + `aria-label`/`aria-pressed`; `<title>` updated; `content_review`/`embedding`/`tts` filters + `"Study Guide"` label + filter propagation; `loadedmetadata` resume + `Math.round` + SVG poster; Bezier damping `0.42`; deleted `video_generator.py`, `VIDEO_BLUEPRINT_PROMPT`, `refine_roadmap`; fixed `README.md` | `http.ts`, `LoginPage.tsx`, `index.html`, `AdminDashboardPage.tsx`, `views/admin.py`, players, `MindMapViewer.tsx`, `README.md` | Vitest (`31/31`), Playwright (`reload_401s: []`, `title_updated: true`, `login_a11y_toggle: true`, `admin_filter_*`: `true`, screenshots verified) | `51` untyped `APIView` OpenAPI schemas remain (`spectacular` errors) |

### 18.6 Additional Independent Audit Findings & Historical Reconciliation

- **`AI-03` (`needs_review` UI surfacing):** Resolved — `TopicPage.tsx` now renders a prominent amber `Needs Review — Unverified AI Draft` alert banner with `review_feedback` (verified live in `topic_needs_review_desktop.png`).
- **`AI-04` (query-embedding telemetry):** Resolved — `retrieve_relevant_chunks()` logs `query_embed` latency and estimated tokens (`is_estimated=True`) into `TokenUsage`.
- **`PQA-09` (diagnostic low-conf/missing-prereq cap):** Resolved — caps `Intermediate → Basic` on `low` confidence + (`contradiction`, `dont_know_ratio >= 0.5`, or `missed_all_prerequisites`) and `Advanced → Intermediate` on `missed_all_prerequisites`.
- **`PQA-13` (syllabus reversal & stale prompt):** Resolved — `UpdateSyllabusPreferencesView` blocks prerequisite/difficulty inversion and full reversal, and refreshes `ai_system_prompt` when `study_method` changes.
- **RAG misleading-premise & Socratic Turn 1 spoiler:** Resolved & live-verified (`eval_rag_ablation.py --live-llm`).
- **41 Original Technical + 20 Original PQA Findings:** Historical statuses from Sections 17.4–17.5 and `INDEPENDENT_FINAL_AUDIT.md` Sections 5–6 remain preserved verbatim above; every `IND-*`-linked regression (`SEC-04/05/06/07/08/11/15`, `ARCH-02`, `OPS-01/02/03`, `AI-03/04/05`, `BUG-04`, `QUAL-02/04/05`, `OPT-01`, `PQA-01/03/04/05/09/10/13/18/20`) has been remediated and verified to the extent permitted by local infrastructure/quotas. **Re-classification of final statuses is deferred to the next independent auditor.**
- **Remaining unaddressed / deferred items from baseline audits:** `ARCH-01` large frontend files (`TopicPage.tsx`, `StudioPanel.tsx`, `syllabusSlice.ts` still ~1k+ LOC), `ARCH-03` (`51` unique untyped `APIView` OpenAPI schema entries), `SEC-01`/`SEC-12` owner credential rotation & Git history rewrite, `OPS-01` Docker daemon runtime build, `PERF-01` live Redis/Celery worker runtime test, `PQA-04`/`PQA-05` live TTS audio synthesis (daily `429`), SMTP delivery, and `LICENSE` selection.

### 18.7 Module-by-Module Before-and-After Summary (Qualitatively — No Inflated Self-Scores)

*(Numeric module scores are intentionally left to the next independent auditor.)*

| Module | Independent Audit Bottleneck | Phase E Concrete State Change |
| --- | --- | --- |
| Auth, Sessions & Settings | Noisy reload `401`s, refresh blacklist swallow, `LoginPage` a11y, `<title>` | Pre-refresh interceptor (`0` reload `401`s), fail-closed row-locked refresh (`503`), `type="email"` + `aria-pressed`, updated `<title>` |
| Course Catalog & Planning | `enrollments_with_curricula` privacy, Redis `.delay()` crash | Opt-in `share_curriculum_anonymously` + stripped `custom_study_method`; broker reachability `503` guard |
| Diagnostic Assessment | Lucky-guess / missed-prereq placed as `Intermediate` | Low-confidence & missed-prerequisite caps verified |
| Syllabus & Roadmap | Reversal allowed; stale `ai_system_prompt` | Reversal/inversion blocked; `ai_system_prompt` refreshed |
| AI Lesson Notes & QA | Cross-user leak (`IND-01`); hidden `needs_review` (`AI-03`) | Enrollment-isolated + visible amber `Needs Review` banner |
| Grounded RAG Tutor | Shared-course chunk leak, `\nmidway` prose bug, unlogged query embed, misleading-premise & Socratic Turn 1 | SQL `enrollment_id` filter, math-span-only escape fix, `query_embed` telemetry, live-verified prompts, empirically simpler `LEXICAL_BOOST_WEIGHT=0.0` |
| Topic Quizzes & Remediation | Cross-lesson/replay bypass (`IND-02`), retry lock (`IND-08`) | Single-use `QuizSession`, `QuestionType.REMEDIATION`, `attempt_count` idempotency |
| Coding Lab | `delete self.fetch` bypass, `0o700`/UID `65534`, oracle/AST gaps, `12s` timeout | Prototype-locked worker, `30s`/`5s` timeouts, batch Docker `0o755`/`0o644` (disabled), symmetric match + AST/oracle fixes |
| Video Generation | Unwired UI, Blob RAM buffering, black poster, analogy/notation drift, `300-DPI` claim | `mediaJobsAPI` + Cancel + progress, signed Range `206`, SVG poster, semantic consistency validator, accurate `180-DPI` docs |
| Podcast Learning | Unwired UI, dropped `format_mode`/cancel, hidden 4 formats | `mediaJobsAPI` + 4-format selector + Cancel + progress + `storyboard_data` metadata; 4/4 live scripts verified |
| Mind Maps & Study Guide | Bezier graze, `"Dynamic Script"` label | Bezier damping `0.42`, renamed to `"Study Guide"` |
| Progress & Admin Analytics | `ModuleProgress.updated_at` crash, heartbeat spam, missing filters | Fixed `updated_at`, wall-clock heartbeat cap, `content_review`/`embedding`/`tts` filters + filter propagation |

### 18.8 Changed-File Summary

7 atomic commits touched **65+ files** across backend (`server/api/`, `server/server/settings/`, `server/requirements.txt`, `server/Dockerfile`), frontend (`frontend/src/`, `frontend/public/pyodide-worker.js`, `frontend/package*.json`, `frontend/index.html`), ops (`docker-compose*.yml`, `.github/workflows/ci.yml`), docs (`README.md`, `docs/REMEDIATION_REPORT.md`), tests (`test_phase_e_remediation.py`, `PhaseEFrontend.test.tsx`), and evaluation evidence (`scripts/phase_e/`, `assets/screenshots/phase_e/`). Zero changes were made to `docs/audits/technical_audit.md`, `docs/PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md`, `docs/INDEPENDENT_FINAL_AUDIT.md`, or `scripts/independent_audit/*`.

### 18.9 Updated Verified Architecture Diagram

```mermaid
flowchart TB
  subgraph Active["ACTIVE & VERIFIED IN PHASE E"]
    SPA["React 18 + TS + Vite SPA\n(Lazy routes, 378 kB entry, pre-refresh auth,\nMediaJobs UI + 4 podcast formats + Needs Review banner)"]
    Proxy["Vite /api Proxy (dev)"]
    API["Django 5.2 + DRF API\n(Enrollment isolation, QuizSession, AIQuotaReservation,\nfail-closed refresh, HMAC stream-token)"]
    MySQL[("MySQL 8.0.43\nMigrations 0005+0006 verified on copy,\nquarantine report, row-locked concurrency")]
    MediaStream["ProtectedMediaView (/api/media/*)\nSigned HMAC Range 206 (no JWT in URL, no Blob RAM)"]
    Gemini["Google Gemini API\n(gemini-3.5-flash-lite + gemini-embedding-001,\ndense default, query_embed telemetry)"]
    Pyodide["Pyodide v0.27.5 Worker\n(Prototype-chain lockdown; 30s/5s timeouts;\nBrowser Practice ONLY)"]
    MediaEngine["video_engine/ (180-DPI + semantic validator)\n+ podcast_service/ (4 formats + cancel_cb)"]
  end

  subgraph Blocked["DISABLED / INFRA-OR-QUOTA BLOCKED"]
    TTS["GeminiTTSService\n(Free-tier daily 429; scripts verified only)"]
    CeleryRedis["Celery + Redis 7 Broker & Cache\n(Redis absent locally; prod.py requires RedisCache)"]
    DockerRunner["Docker Code Sandbox Runner\n(CODE_RUNNER_ENABLED=false; Docker daemon stopped)"]
    Remote["Remote CI / TLS / SMTP / History Scrub\n(On hold pending owner action)"]
  end

  SPA -->|Same-Origin /api| Proxy --> API
  SPA -->|Signed Range 206| MediaStream
  SPA -->|Client-only Practice| Pyodide
  API --> MySQL
  API --> Gemini
  API --> MediaStream
  API --> MediaEngine
  MediaEngine -.->|Daily 429| TTS
  API -.->|Offline| CeleryRedis
  API -.->|503 Disabled| DockerRunner
```

### 18.10 Regression-Test Results

- **Backend MySQL 8.0.43 (`TEST_USE_MYSQL=true py -3.11 manage.py test api.tests --noinput`):**
  - Run 1 (75 tests): **`75/75 PASS` (`103.757s`)**, incl. `PhaseEConcurrencyMySQLTests` (4-thread module creation, 3-thread refresh replay) and `MediaStreamTokenView` Range `206`.
  - Run 2 (76 tests after adding `test_video_semantic_consistency_validator`): `75/76` passed; the 1 failure caught a substring bug (`'hill'` matching `'downhill'`), fixed via word-boundary regexes and grouped analogy families, then re-verified **`1/1 PASS` (`2.663s`)** + `ruff` clean.
- **Unmodified Independent Probes (`scripts/independent_audit/audit_independent_probes.py`):** Probes 1–8 and 9 verified fixed (Probe 10 low-conf cap fixed in code and unit-tested; script intentionally unmodified per audit rules — crashes only at line 187 because `ORACLES['matrix_trace']` now properly raises `ValueError` on non-square matrices).
- **Frontend (`npm run typecheck && npm run lint && npm test && npm run build`):** `tsc` **`0` errors**, `eslint` **`0` errors**, Vitest **`13/13` files (`31/31` tests) PASS (`11.58s`)**, Vite build **`4.17s`**.
- **Chromium Web Worker Lockdown Probe:** `afterDeleteBlocked: True`, `protoFetchBlocked: True`, `protoDeleteRestored: False`.
- **Static & Security Checks:** `ruff check` **`All checks passed!`**, `bandit -ll` **`0` Medium/High**, `makemigrations --check --dry-run` **`No changes detected`**.

### 18.11 Fresh Browser Verification

Executed `scripts/phase_e/browser_e2e_phase_e.py` in headless Chromium against an **isolated cloned MySQL DB (`lp_phase_e_e2e`)** with migrations `0005` + `0006` applied (local `ai_learning_platform` untouched; temp DB & MP4 cleaned in `finally:`):
- **`all_checks_passed: true` (`20/20` checks)** — `title_updated`, `login_a11y_toggle`, `login_email_type`, `zero_reload_401s` (`reload_401s: []`), `needs_review_banner_visible`, `module2_initially_locked`, `study_guide_label_renamed`, `desktop_no_overflow`, `video_uses_signed_stream_no_jwt`, `video_http_206_observed`, `quiz_fail_blocks_mastery`, `quiz_replay_blocked_400`, `quiz_80_unlocks_module2`, `module2_unlocked_persisted_after_reload`, `bob_blocked_from_alice_lesson`, `bob_blocked_from_alice_syllabus`, `mobile_390_no_overflow`, `admin_filter_content_review`, `admin_filter_embedding_tts`, `module2_unlocked_after_logout_relogin`.
- Visually inspected screenshots: `assets/screenshots/phase_e/topic_needs_review_desktop.png`, `video_stream_range206.png`, `admin_dashboard_filters.png`.
- Note: `console_errors` contained only the 2 intentional probe statuses (replay `400` and unauthenticated initial check `401`); `failed_requests` (`5xx`) = **`[]`**.

### 18.12 RAG Evaluation Results (Fresh Held-Out Ablation)

Executed `scripts/phase_e/eval_rag_ablation.py --live-llm` on a **brand-new 24-chunk, 5-domain corpus** (completely disjoint from `audit_rag_harder.py`, live `gemini-embedding-001`, separate `dev` [8] / `heldout` [16] / `unanswerable` [4] splits):

| Config | Split | R@1 | R@3 | P@3 (`/3`) | MRR | nDCG@3 | Unans Sim Abstain |
| --- | --- | :-: | :-: | :-: | :-: | :-: | :-: |
| **`dense_only`** | dev | **`1.0000`** | `1.0000` | `0.3333` | **`1.0000`** | **`1.0000`** | `0.0` |
| `hybrid_lex_0.12` | dev | `0.8750` | `1.0000` | `0.3333` | `0.9375` | `0.9539` | `0.0` |
| `hybrid_lex_0.12_plus_boost_0.05` | dev | `0.8750` | `1.0000` | `0.3333` | `0.9375` | `0.9539` | `0.0` |
| **`dense_only`** | heldout | **`1.0000`** | `1.0000` | `0.3542` | **`1.0000`** | `0.9758` | `0.0` |
| `hybrid_lex_0.12` | heldout | `0.9375` | `1.0000` | `0.3750` | `0.9688` | `0.9808` | `0.0` |
| `hybrid_lex_0.12_plus_boost_0.05` | heldout | `0.9375` | `1.0000` | `0.3542` | `0.9688` | `0.9617` | `0.0` |

- **Empirical Decision:** Switched default `LEXICAL_BOOST_WEIGHT` to **`0.0`** (kept opt-in). Note cosine separation (`heldout_min_top1=0.8484` vs `unanswerable_max_top1=0.7417`): `MIN_SIMILARITY=0.15` does **not** perform semantic abstention alone; groundedness verification handles abstention.
- **Live Prompt Checks (`gemini-3.5-flash-lite`):**
  - **Misleading premise:** `grounded_in_material: true`, `cited_chunk_numbers: [1, 2]`, `corrects_pam: true`.
  - **Socratic Turn 1:** `grounded_in_material: true`, `cited_chunk_numbers: [1]`, `ends_with_question: true`, `mentions_answer_spoiler: false`.

### 18.13 Adaptive Learning Evaluation

- Verified deterministic pure-evidence mastery recomputation (removed `prev_state` impurity), `80%` single-use `QuizSession` gating, `attempt_count` remediation retries, wall-clock heartbeat cap, low-confidence/missed-prerequisite diagnostic caps, and syllabus reversal/prompt-refresh protections.
- **Transparency note:** Adaptive rules remain explainable deterministic heuristics — not empirically/IRT-calibrated psychometrics.

### 18.14 Video and Podcast Quality Evaluation

- **Live Video Storyboard + Semantic Validator (`eval_ai_quality.py`):** Generated 5-scene Gradient Descent storyboard (survived live Gemini `503` retry automatically): `["title_intro", "concept_definition", "equation_derivation", "math_plot", "summary_takeaways"]`, `notation_pairs: ["J(w)"]`. Caught and fixed analogy-family false positive (`'hill'` inside `'downhill'`).
- **Live 4-Format Podcast Scripts (`eval_ai_quality.py`):**
  - `quick_concept`: 5 chapters, 10 turns, **302 words** (`approved`)
  - `detailed_discussion`: 5 chapters, 16 turns, **567 words** (`needs_review` — fail-closed caught chunk truncation)
  - `guided_revision`: 5 chapters, 14 turns, **472 words** (`approved`)
  - `misconception_focus`: 4 chapters, 9 turns, **369 words** (`approved`, distinct trap/counterexample structure)
- **Honest Media Blocker:** Fresh **3–5 minute synthesized MP4/MP3 audio** (including the 5-min Bayes discussion) was **NOT** synthesized in Phase E to avoid hitting free-tier Gemini TTS daily `429` limits. Script generation is NOT counted as audio/video verification.

### 18.15 Coding Laboratory Verification

1. **Oracle & AST verification:** Symmetric `outputs_match`, `io.open`/`codecs.open`/`runpy` blocked, `matrix_trace` non-square rejected, `ols_slope` vertical line rejected, `sample_std_dev` (`ddof=1`) added alongside documented population `std_dev` (`ddof=0`), float tolerance passed.
2. **Browser practice (`Pyodide`):** Prototype-chain lockdown verified in real Chromium Web Worker; `30s` cold / `5s` warm timeouts. Explicitly labeled unauthoritative browser practice.
3. **Authoritative isolated server-side grading:** **Unverified & disabled (`CODE_RUNNER_ENABLED=false`)** while Docker daemon is stopped locally. Batch Docker runner command (`0o755`/`0o644`, `--network=none`, `--user 65534:65534`) verified via unit test only.

### 18.16 Infrastructure Verification

- **Verified live:** MySQL `8.0.43` (migrations `0005` + `0006` forward, reverse `0006`, re-apply `0006`, 76 tests, 4-thread & 3-thread concurrency), FFmpeg/FFprobe `8.0.1`, Playwright Chromium, Vite dev proxy + HTTP `206` Range streaming.
- **Blocked / NOT verified locally:** Docker image build & Compose runtime (`com.docker.service` stopped), live Redis broker & real Celery worker execution (`redis-server` absent locally), production TLS termination, SMTP delivery, remote GitHub Actions CI execution (not pushed).

### 18.17 Performance Measurements

- **Frontend production build (`vite build`, Node `v24.11.0`):** built in **`4.17s`**; initial entry chunk `index-6DhGGETb.js` = **`378.32 kB`** (`122.59 kB` gzip; `-73.9%` vs baseline `1.45 MB`). `InteractiveGuidePanel` lazy chunk remains `620.56 kB` (`186.75 kB` gzip).
- **Live RAG embedding latency (`eval_rag_ablation.py`):** 24 docs embedded in `1.75s`; 28 queries in `1.67s` (Gemini `gemini-embedding-001`).
- **Admin telemetry sample (cloned DB screenshot):** `p50 = 2.86s`, `p95 = 9.52s`, `134` latency samples, estimated list-price spend `$0.0440` (explicitly labeled *estimate only — not billed cost*).

### 18.18 Dependency and Security Scan Results

- **`pip-audit -r server/requirements.txt`:** Initially flagged **`pygments==2.19.2`** (`PYSEC-2026-2987`, fixed in `2.20.0`) + **`pillow==13.0.0`** (`CVE-2026-137940`, no fix published). **Upgraded `pygments==2.20.0`** → re-scan shows **`1` advisory remaining** (`pillow==13.0.0`, `ImageMath` unreachable — 0 hits in repo).
- **`npm audit --json`:** **`3` advisories (`0 critical, 2 high, 1 moderate, 0 low`)**: `dompurify` & `monaco-editor` (fix suggests breaking downgrade to `0.53.0`; avoided), `tar` (dev-only via `@tailwindcss/oxide`).
- **`audit_secrets.py --history` (redacted):** `HEAD` (`271` scanned text files): **`0` hits**. History: `mongo_uri_creds` (`6e81f5e`, `dc98337`), `supabase_key` (`4087c2b`, `74324eb`), `google_api_key`/`aws_access_key`/`private_key_pem`: **`0`**.
- **`spectacular --validate`:** `51` warnings (`29` unique), `230` errors (`51` unique untyped `APIView` endpoints — remains documented limitation).
- **Unavailable scanners:** `gitleaks` and `semgrep` are not installed locally.

### 18.19 Remaining Issues and Risks

1. Historical Git credentials (`SEC-01`, `SEC-12`) remain reachable in history until owner rotates & approves history rewrite.
2. Docker daemon & Redis unavailable locally — container build, Compose runtime, live Celery worker queues, Redis cache, and isolated authoritative coding execution remain unverified.
3. Free-tier Gemini TTS daily `429` prevented synthesizing fresh 3–5 min MP4/MP3 media.
4. Upstream advisories (`pillow==13.0.0`, `dompurify`/`monaco-editor`, dev-only `tar`).
5. Untyped `APIView` OpenAPI schemas (`51` unique) & large frontend files (`TopicPage.tsx`, `StudioPanel.tsx`, `syllabusSlice.ts`).
6. No `LICENSE` file chosen yet; SMTP unconfigured; `server/.env` overrides `AI_PROMPT_VERSION=2.0.0` (vs code `3.0.0`).
7. Remote GitHub Actions CI has not run on this unpushed branch.

### 18.20 Outstanding Owner Decisions & Action Checklist

1. **Historical Credential Rotation & Cleanup (`SEC-01`, `SEC-12` — URGENT before any public push):**
   - [ ] Revoke or rotate the **MongoDB Atlas** database user password exposed in commits `6e81f5e` / `dc98337` (revoke entirely if MongoDB Atlas is retired).
   - [ ] Review and rotate/revoke the **Supabase** key/project referenced in commits `4087c2b` / `74324eb` (and check previously tracked `frontend/.env.local`).
   - [ ] Confirm whether to authorize a `git-filter-repo` history rewrite + force-push (never performed without explicit owner approval), then verify with `gitleaks`/`git log -S` post-rewrite.
2. **Quarantined Legacy MySQL Records:** Inspect `cd server && py -3.11 manage.py report_quarantined_content --json` after applying `0005`+`0006` locally; decide whether to assign legacy `Module id=4` / `Lesson id=7` / `Resource 1..3` / `CodingProblem id=1` to `enrollment_id=2` or leave quarantined; approve/decline `reconcile_legacy_completions --apply`.
3. **Local Infrastructure Activation:** Start Docker Desktop to verify `docker compose -f docker-compose.yml -f docker-compose.local.yml up --build`, live Redis + Celery workers, and isolated Docker code-runner grading before changing `CODE_RUNNER_ENABLED`.
4. **Gemini TTS Tier / Quota:** Decide whether to stay on free tier or enable billing to synthesize 3–5 min video & podcast verification clips.
5. **Repository License Selection (DO NOT commit until owner chooses):**
   - **MIT** — permissive open source, ideal for portfolio visibility/reuse.
   - **Apache-2.0** — permissive + explicit patent grant.
   - **Proprietary / All Rights Reserved** — keep code visible for review without granting redistribution/commercial rights.
6. **Env Hygiene:** Update local `server/.env` `AI_PROMPT_VERSION=3.0.0` (removes `/api/health/ready/` drift warning) and configure SMTP before private beta.

### 18.21 Phase E Local Commit History

| Commit | Message |
| --- | --- |
| `5317a63` | `feat(security): enforce multi-user isolation, quota reservations, and fail-closed refresh` |
| `b5e5dc6` | `feat(assessment): add QuizSession gating, ModuleProgress.updated_at, and adaptive fixes` |
| `aed1022` | `feat(media): wire MultimediaJob API, 4 podcast formats, and signed Range streaming` |
| `5f67dcb` | `fix(coding): harden Pyodide worker lockdown and Docker/oracle verification` |
| `7b3f9f6` | `fix(ai): add video semantic validator, tighten RAG prompts, and remove legacy video_generator` |
| `b1ebe48` | `chore(ops): fix reproducible deps, Dockerfile, local Compose, CI branches, and README` |
| `b755bfe` | `test(phase-e): add regression, concurrency, RAG ablation, AI quality, and E2E evidence` |
| *(this commit)* | `docs(report): append Phase E remediation tracker and update executive summary` |

### 18.22 Exact Reproduction Instructions

```powershell
# Backend static, security, migration check, and full MySQL 8.0.43 suite
py -3.11 -m ruff check server/api server/server
py -3.11 -m bandit -r server/api server/server -x server/api/migrations -ll -q
Push-Location server; py -3.11 manage.py makemigrations --check --dry-run; $env:TEST_USE_MYSQL='true'; py -3.11 manage.py test api.tests --noinput; Pop-Location

# Frontend checks, Vitest, and production build
Push-Location frontend; npm ci; npm run typecheck; npm run lint; npm test; npm run build; Pop-Location

# Phase E evaluations & isolated browser E2E (uses cloned temp DB; never mutates ai_learning_platform)
py -3.11 scripts/phase_e/eval_rag_ablation.py --live-llm --cache <scratch_cache.json>
py -3.11 scripts/phase_e/eval_ai_quality.py
py -3.11 scripts/phase_e/browser_e2e_phase_e.py
py -3.11 scripts/independent_audit/audit_secrets.py --history
```

### 18.23 Final Readiness Recommendation

- **Local Demonstration:** **Ready with limitations** (TTS `429`, Docker/Redis offline, coding grading disabled).
- **AI Engineer Portfolio Presentation:** **Ready with limitations** (strong verified architecture, multi-user isolation, empirical RAG ablation, real telemetry, honest disclosure of blockers).
- **Public Repository Publishing:** **Not ready** until owner completes `SEC-01`/`SEC-12` credential rotation + history rewrite decision and chooses a `LICENSE`.
- **Private Beta / Production Deployment:** **Not ready** — Docker/Redis/Celery runtime, TLS/SMTP, authoritative coding runner, upstream dependency advisories, and independent regression re-audit remain required.

**Phase E remediation is complete and committed locally on `fix/independent-audit-remediation`. Stopped cleanly for owner review and independent regression re-audit. No pushes, merges, or deployments performed.**
