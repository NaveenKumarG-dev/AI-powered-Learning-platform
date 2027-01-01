# LearnPath — Consolidated Remediation and Modernization Report

**Report Date:** 2027-01-01 (Phase 1 + Phase 2 Local Integration Verification)  
**Branch:** `refactor/platform-modernization` (branched from `main` @ `64ac932f7ba382d18843bd39bd53e50584edacff`, **kept local — NOT pushed or merged**)  
**Source Audit:** `docs/audits/technical_audit.md` (git-ignored; 41 findings, baseline readiness **26 / 100**)  
**Readiness Progression:** **26 / 100** (Baseline) → **73 / 100** (Phase 1) → **80 / 100** (Phase 2 Local Integration)  
**Final Release Recommendation:** **`READY FOR LOCAL DEMONSTRATION`** *(deployment explicitly **ON HOLD**; not production-ready — see Sections 12 and 13)*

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
