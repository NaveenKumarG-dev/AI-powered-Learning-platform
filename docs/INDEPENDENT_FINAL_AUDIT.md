# Independent Final Audit — LearnPath AI-Powered Learning Platform

**Audit Date:** 2027-01-01  
**Auditor Role:** Independent Principal AI Engineer, Senior Software Architect, Application Security Engineer, QA Engineer, and Technical Product Evaluator  
**Operating Mode:** Strictly **audit-only** — zero application source files modified, zero baseline audits modified, zero pushes/merges/history rewrites, zero deployment actions, zero secret values printed, zero existing learner records mutated.

---

## 1. Executive Summary

LearnPath has genuinely transformed from an insecure, non-functional multi-pivot prototype (baseline technical score **26 / 100**, baseline product-quality score **54.10 / 100**) into an impressive local AI engineering project with real MySQL 8.0.43 persistence, LangChain + Google Gemini orchestration, real `usage_metadata` observability, responsive desktop/mobile UI, offline KaTeX/Pygments/Matplotlib video rendering, crystal-clear Gemini TTS voice synthesis, and a well-tested 26-oracle coding verification engine.

However, **the implementation agent's self-assessed scores (`84 / 100` technical readiness, `76.51 / 100` product quality) are materially overstated** because previous verification suites missed several severe architectural, security, functional, deployment, and wiring defects that this independent audit empirically reproduced:

1. **Multi-tenant privacy leak & cross-user collision (`IND-01`, High — Security/Architecture):** `Module`, `Lesson`, and `Resource` are attached directly to the shared catalog `Course` (`get_or_create_module_from_syllabus` matches `(course, order)`), while `IsAdminOrCourseOwner` allows any authenticated user to read `SAFE_METHODS` globally. An **unenrolled** user can read any learner's generated notes and quiz-failure `REMEDIATION` via `GET /api/resources/`, `/api/lessons/`, and `/api/modules/`. A second learner enrolling in the same course **receives the first learner's personalized module and remediation notes** via `GET /api/assessment/topic/content/`.
2. **Mastery gate & quiz replay bypass (`IND-02`, High — Security/Educational Integrity):** `EvaluateTopicQuizView` checks `course=enrollment.course` without scoping `question_ids` to `lesson_id` or `question_type`, and allows infinite replay of identical `question_ids`. Submitting a Lesson 1 question passed Lesson 2's mastery gate (`passed=True`), and replaying the same question turned `0%` into `100%`.
3. **Guaranteed HTTP 500 crash unlocking a locked Module 2 (`IND-03`, High — Bug):** `progression_service.py:194` executes `next_mp.save(update_fields=['status', 'started_at', 'updated_at'])`, but `ModuleProgress` has **no `updated_at` column** — reproduced empirically as `ValueError`.
4. **Broken clean Docker/production build (`IND-04`, High — Deployment):** `server/requirements.txt` omits **`matplotlib`** and **`pygments`** (both required by `video_engine/`). `server/Dockerfile` installs neither Playwright Chromium nor `frontend/node_modules/katex/dist/`. `docker-compose.yml` sets `DJANGO_ENV=production` (`SECURE_SSL_REDIRECT=True`, `AUTH_COOKIE_SECURE=True`) behind plain HTTP `nginx.conf` (port 80).
5. **Pyodide Web Worker network-lockdown bypass (`IND-05`, Medium — Security):** `pyodide-worker.js` shadows `self.fetch` via plain assignment, leaving `WorkerGlobalScope.prototype.fetch` intact. Verified in real Chromium Web Worker: `delete self.fetch` immediately restores native `fetch`.
6. **Major Phase C/D features built in backend but disconnected from frontend (`IND-06`, Medium — Completeness):** Zero references to `/api/media/jobs/` or `format_mode` exist in `frontend/src`. The UI still calls legacy `POST /api/videos/generate/` (which calls `.delay()` without checking Redis reachability) and synchronous `POST /api/podcast/generate/`. Meanwhile `tasks.py:execute_multimedia_podcast_job` **drops `format_mode`** and never checks `cancel_requested`. `MultimediaJobListCreateView` applies `MediaGenerationRateThrottle` (`10/hour`) to `GET` polling.
7. **Historical credential exposure still reachable in Git history (`SEC-01`, High — Owner Action):** Commit `6e81f5e` contains a `mongodb+srv://` URI with credentials and `tlsAllowInvalidCertificates=true`, and **is an ancestor of `HEAD`**. Three commits touch `frontend/.env.local`, and three contain a Supabase key in `.env.template`.
8. **Multimedia demos are ~1-minute prototypes with visual/audio analogy mismatches (`PQA-04`, `PQA-05`):** All 3 watched MP4s (`57.5s`, `59.5s`, `66.8s`) look far better than the baseline grey-circle slides, yet **3 of 3** show a *different analogy on screen vs in narration* in Scene 2, `ml_gradient_descent.mp4` mixes `J(w)`/`w` with `f(x)`/`x` and ends abruptly without a summary, `bio_crispr.mp4` simplifies Cas9 as "delete or replace", and the clean Bayes podcast is `53.68s` (6 turns / 129 words) — the `5.1`-minute script was never synthesized due to free-tier TTS daily `429`.

### Independent Scores vs. Reported Scores

| Metric | Baseline Audit | Phase D Reported | **Independent Audit** | Delta vs. Reported |
| --- | ---: | ---: | ---: | ---: |
| **Technical Readiness** (original 7-domain weights) | 25.55 (`26/100`) | `84 / 100` | **`59.35` (`59 / 100`)** | **−24.65** |
| **Product Quality** (10-dim rubric, excl. removed `#17`) | 54.10 (`54/100`) | `76.51 / 100` | **`66.45` (`66 / 100`)** | **−10.06** |
| **Product Quality** (sensitivity: `#17` kept at baseline `23.8`) | 54.10 (`54/100`) | — | `65.31 / 100` | — |
| **Product Quality** (sensitivity: `#17` scored `0`) | 54.10 (`54/100`) | — | `64.72 / 100` | — |

### Summary Verdicts

| Target | Verdict |
| --- | --- |
| **Local demonstration** | **Ready with limitations** |
| **AI Engineer portfolio presentation** | **Ready with limitations** |
| **Public repository publishing** | **Not ready** |
| **Private beta usage** | **Not ready** |
| **Production deployment** | **Not ready** |

---

## 2. Exact Audited Branch and Commit Hash

- **Audited Source Branch:** `feature/final-phase-d-polish` @ **`a6147864a027af6e68ce22baf987b70dc7706d6a`**
- **Audit Branch (local only):** `audit/independent-final-verification` (branched from `a6147864a027af6e68ce22baf987b70dc7706d6a`)
- **Baseline Branch:** `main` @ `64ac932f7ba382d18843bd39bd53e50584edacff` (38 commits between `main` and `feature/final-phase-d-polish`; 220 total commits reachable from `HEAD`)
- **Working Tree at Audit Start:** Clean (zero uncommitted user changes)
- **Baseline Files Verified Untouched:** `docs/audits/technical_audit.md` (git-ignored, unchanged), `docs/PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md` (zero diff), `docs/REMEDIATION_REPORT.md` (zero diff)
- **Remote Push / Merge / History Rewrite:** **None performed**

---

## 3. Audit Methodology and Environment

### Hardware / Runtime / Tool Versions
- **OS:** Windows (`pwsh`)
- **Python:** `3.11.9` (used for Django/MySQL/tests/scanners) · `3.14.6` (system default)
- **Node.js / npm:** `v24.11.0` / `11.19.1`
- **Database:** `MySQL80` service **Running**, MySQL **`8.0.43`** (49 tables, 159 FK/UNIQUE/CHECK constraints in `ai_learning_platform`)
- **Media:** FFmpeg / FFprobe **`8.0.1`**
- **Docker:** CLI `29.3.1` installed; `com.docker.service` **Stopped** (Linux engine pipe unreachable — kept stopped per audit scope)
- **Redis:** `redis-cli` / broker **not installed / unavailable** locally
- **Security Tools Available:** `ruff`, `bandit`, `pip-audit`, `npm audit`, custom redacted Python regex secret scanner
- **Security Tools Unavailable:** **`gitleaks`** and **`semgrep`** are not installed locally (limitation disclosed)

### Independent Audit Activities Executed
1. Complete read of [technical_audit.md](file:///d:/AI-powered-Learning-platform/docs/audits/technical_audit.md), [PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md](file:///d:/AI-powered-Learning-platform/docs/PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md), [REMEDIATION_REPORT.md](file:///d:/AI-powered-Learning-platform/docs/REMEDIATION_REPORT.md) (all 889 lines incl. Section 17), [README.md](file:///d:/AI-powered-Learning-platform/README.md), and key evaluation scripts/JSONs.
2. Source-code review of Django settings, URLs, permissions, throttles, cookies, exception/logging utilities, all API view modules, all serializer modules, Celery tasks, AI/RAG package, TTS/podcast/video/coding/progression/mastery/concept services, Dockerfile/Compose/Nginx/CI configs, `pyodide-worker.js`, and key React pages/components/hooks.
3. Full re-execution of backend checks (`ruff`, `bandit -ll`, `pip-audit`, `makemigrations --check`, `manage.py check`, `spectacular --validate`, `62/62` tests against real MySQL 8.0.43) and frontend checks (`tsc --noEmit`, `eslint src`, `vitest run`, `vite build`, `npm audit --json`).
4. 10 targeted empirical audit probes (`scripts/independent_audit/audit_independent_probes.py`) executed on an isolated SQLite `:memory:` DB, plus a Chromium Web Worker lockdown bypass test (`audit_worker_bypass.py`) and read-only MySQL inspection (`audit_mysql_readonly.py`).
5. Independent multi-chunk RAG benchmark & ablation (`audit_rag_harder.py`: 11 authorized multi-chunk lessons + 1 restricted foreign course = 27 chunks, 24 hard queries incl. lexical-heavy, multi-hop, conflicting versions, misleading premise, OOS, and prompt injection) + 6 live `answer_with_rag()` LLM evaluations.
6. Direct playback review (audio + video frames) of **all 3 generated MP4s** (`math_bayes.mp4`, `ml_gradient_descent.mp4`, `bio_crispr.mp4`) and **both MP3s** (`podcast_bayes_theorem_clean.mp3`, `podcast_bayes_theorem.mp3`), plus visual review of keyframe and UI screenshots (`assets/screenshots/phase_b/`, `phase_c/`, `phase_d/`).
7. Fresh headless Chromium Playwright browser audit (`audit_browser_fresh.py`) against live Django + MySQL 8.0.43 + Vite, with isolated test users cleaned up afterward (confirmed `users=6, courses=47, enrollments=1, media_jobs=0`).
8. Authoritative web advisory verification for `CVE-2026-137940` (`pillow==13.0.0`), `dompurify` (`<=3.4.18`), `monaco-editor` (`0.58.0`), and `tar` (`7.5.24`).

### Historical Document Discrepancies Identified
- **Phase 1 vs Phase 2 tracker count:** Phase 1 executive text informally cited "35 / 4 / 2", while Section 3 contained 29 / 8 / 2 / 1 / 1 (later reconciled inside Section 1).
- **Phase B vs Phase C `AI_PROMPT_VERSION`:** Section 15.2 claimed code fallback updated to `'3.0.0'`, whereas Section 16 explicitly admits `base.py` still defaulted to `'2.1.0'` until Phase C changed it. Local `server/.env` still overrides `AI_PROMPT_VERSION=2.0.0` (`prompt_version_drift=True`).
- **README & docstring DPI claim:** `README.md` (lines 15, 38, 80) and `video_engine/` docstrings claim **"Matplotlib 300-DPI"**, whereas [charts.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_engine/charts.py#L92) and [charts.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_engine/charts.py#L173) actually render at **`dpi=180`**.
- **README env template path:** [README.md](file:///d:/AI-powered-Learning-platform/README.md#L96) tells users to copy `.env.example`; the actual tracked files are `server/.env.template` and `frontend/.env.template`.
- **Table / constraint count drift:** `REMEDIATION_REPORT.md` Phase 2 reports `39 tables, 35 constraints`; current live MySQL 8.0.43 has **`49` tables and `159` FK/UNIQUE/CHECK constraints** after migrations `0002`–`0004`.
- **Phase D `OPS-03` & `BUG-04` marked "Resolved":** Premature — remote GitHub Actions CI has never run on `feature/*` branches (`ci.yml` only triggers on `[main, refactor/*]`), `gitleaks`/`semgrep` were not run locally, `requirements.txt` omits `matplotlib` & `pygments`, and TTS audio synthesis for `prog_decorators` and the `5.1`-min Bayes podcast remains blocked on daily `429`.
- **Phase D `MultimediaJob` / `Range 206` framing:** While both exist in backend code and tests, the **frontend never calls `/api/media/jobs/`**, and `useAuthenticatedMediaUrl.ts` buffers entire files into memory as a `Blob` (never using HTTP `206` streaming in the browser).
- **Admin screenshot vs current DB state:** `admin_telemetry.png` showed `10` users / `4` enrollments / `112` calls during Phase D screenshot capture; current MySQL DB after cleanup holds `6` users / `1` enrollment / `109` `TokenUsage` rows (`107` Gemini Flash-Lite non-estimated, `1` embedding estimated, `1` TTS non-estimated).

---

## 4. Verified Architecture Diagram

```mermaid
flowchart TB
  subgraph Active["ACTIVE & LOCALLY VERIFIED"]
    SPA["React 18 + TS + Vite 6.4.6 SPA\n(17 lazy routes, 376 kB entry / 620 kB guide chunk;\nIn-memory JWT + HttpOnly refresh cookie)"]
    Proxy["Vite /api Proxy (dev)\n(127.0.0.1:5173 -> 127.0.0.1:8000)"]
    API["Django 5.2.20 + DRF 3.18.3 API\n(11 view modules, 98 OpenAPI paths\n[50 untyped APIView errors], LocMemCache)"]
    MySQL[("MySQL 8.0.43 (ai_learning_platform)\n49 tables, 159 constraints,\n47 courses, 30 concepts, 27 edges")]
    Gemini["Google Gemini API\n(gemini-3.5-flash-lite + gemini-embedding-001\n+ real TokenUsage telemetry)"]
    MediaLocal["ProtectedMediaView (/api/media/*)\nOwnership + sibling .vtt + Range 206\n(NOTE: Browser Blob fetch bypasses Range 206)"]
    Pyodide["Pyodide v0.27.5 Web Worker\n(Browser Practice — cdn.jsdelivr.net, no SRI;\nNOTE: delete self.fetch bypasses lockdown)"]
    MediaEngine["video_engine/ + podcast_service/\n(Chromium + local KaTeX + Pygments + 180-DPI\nMatplotlib + FFmpeg 8.0.1)"]
  end

  subgraph OptionalOrBlocked["DISABLED / OPTIONAL / UNVERIFIED"]
    TTS["GeminiTTSService (4-model fallback)\n(Previously verified; currently free-tier daily 429)"]
    CeleryRedis["Celery 5.6.2 + Redis 7 Broker\n(UNVERIFIED: Redis absent locally;\nlegacy /videos/generate & /courses/plan call .delay())"]
    MediaJobs["/api/media/jobs/ (MultimediaJob)\n(Backend-only; UNUSED by frontend UI)"]
    DockerRunner["Docker Code Sandbox Runner\n(DISABLED: CODE_RUNNER_ENABLED=false -> 503/409;\nDocker daemon stopped)"]
    SMTP["Production SMTP / TLS / Remote CI\n(UNVERIFIED: console email backend, HTTP nginx,\nci.yml skips feature/*)"]
  end

  SPA -->|Same-Origin /api| Proxy --> API
  SPA -->|Client-only Practice| Pyodide
  API --> MySQL
  API --> Gemini
  API --> MediaLocal
  API -->|Sync Podcast / Video| MediaEngine
  MediaEngine -.->|Quota 429| TTS
  API -.->|Offline| CeleryRedis
  API -.->|Unwired in UI| MediaJobs
  API -.->|503 Disabled| DockerRunner
  API -.->|Unconfigured| SMTP
```

---

## 5. Complete Reconciliation of All 41 Original Technical Findings

Status vocabulary strictly per audit rules: `Fully resolved and independently verified`, `Partially resolved`, `Implemented but runtime verification incomplete`, `Contained but underlying risk remains`, `Superseded by architecture changes`, `Unresolved`, `Regression introduced`, `Unable to verify`.

| ID | Sev | Original Problem | Reported Status (Phase D) | **Independently Verified Status** | Key File Path(s) & Lines | Verification Method & Actual Evidence | Residual Problems & Corrective Action |
| --- | :-: | --- | --- | --- | --- | --- | --- |
| **SEC-01** | P0 | Hardcoded MongoDB Atlas creds + `tlsAllowInvalidCertificates=true` | Partially Resolved (Owner Action) | **Contained but underlying risk remains** | `server/server/settings/base.py`; commit `6e81f5e` | Redacted Python check on HEAD (`259` text files, `0` hits) + `git show 6e81f5e:server/server/settings.py` (`has creds pattern: True`, `has tlsAllowInvalidCertificates: True`, ancestor of `HEAD: True`). | Rotate compromised Atlas password immediately and execute owner-approved `git-filter-repo` rewrite before public publishing. |
| **SEC-02** | P0 | Unsandboxed host Python execution (RCE) | Contained (`CODE_RUNNER_ENABLED=false`) | **Contained but underlying risk remains** | [code_execution_service.py](file:///d:/AI-powered-Learning-platform/server/api/services/code_execution_service.py#L39-L260) | MySQL test `test_code_runner_disabled_by_default_and_no_interactive_exec` PASS; live `CODE_RUNNER_ENABLED=False`, `BACKEND=disabled`. | Docker daemon offline; Linux UID `65534` vs `0o700` `tmpdir` permission bug (`IND-10`) & exact string compare (`IND-11`) exist in disabled Docker path. |
| **SEC-03** | P0 | Insecure fallback `SECRET_KEY` JWT forgery | Resolved | **Fully resolved and independently verified** | [base.py](file:///d:/AI-powered-Learning-platform/server/server/settings/base.py#L33), [prod.py](file:///d:/AI-powered-Learning-platform/server/server/settings/prod.py#L12-L14) | Ran `DJANGO_ENV=production SECRET_KEY=''` → exit `1`, `ImproperlyConfigured`. | Operators must inject CSPRNG ≥50-char key in prod. |
| **BUG-01** | P0 | Incomplete MongoDB `ObjectId` migration | Resolved (Superseded by MySQL) | **Superseded by architecture changes** | [models.py](file:///d:/AI-powered-Learning-platform/server/api/models.py#L1-L1441) | MySQL 8.0.43 verified (`49` tables, `159` constraints), `62/62` MySQL tests PASS. | Production MongoDB data migration unverified (synthetic dry-run only in Phase 2). |
| **SEC-04** | P1 | Broken RBAC on core ViewSets | Resolved | **Partially resolved** | [permissions.py](file:///d:/AI-powered-Learning-platform/server/api/permissions.py#L34-L60), [courses.py](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L163-L235) | Write RBAC verified by MySQL tests. **HOWEVER**, `IsAdminOrCourseOwner` grants `SAFE_METHODS` to ANY authenticated user globally on `Module`/`Lesson`/`Resource` ViewSets (`IND-01`). | Scope `Module`, `Lesson`, and `Resource` querysets & read permissions strictly to enrollment/owner/staff (or split `Catalog` vs `UserEnrollment` models). |
| **SEC-05** | P1 | Unauth leak of quiz answers & curricula | Resolved | **Partially resolved** | [progress.py](file:///d:/AI-powered-Learning-platform/server/api/views/progress.py#L120-L140), [courses.py](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L131-L154) | `QuestionViewSet` strips answers for learners (MySQL test PASS). `enrollments_with_curricula` requires auth & strips IDs, yet still exposes anonymized users' `syllabus` (which may embed `custom_study_method` text). | Add opt-in flag or restrict `enrollments_with_curricula` to template samples; enforce `IND-01` remediation isolation. |
| **SEC-06** | P1 | Client-supplied grading & mass assignment | Resolved | **Partially resolved** | [assessments.py](file:///d:/AI-powered-Learning-platform/server/api/views/assessments.py#L700-L790), [serializers/courses.py](file:///d:/AI-powered-Learning-platform/server/api/serializers/courses.py#L105-L120) | Diagnostic server-side grading & `EnrollmentSerializer` `read_only_fields` verified. **HOWEVER**, Probe 3 proved `EvaluateTopicQuizView` accepts cross-lesson/remediation `question_ids` & infinite replay (`IND-02`). | Filter `Question` by `lesson=lesson` & `question_type=TOPIC_QUIZ`; bind each generated quiz to a single-use or attempt-limited `QuizSession`. |
| **SEC-07** | P1 | IDOR across video, planning, lessons, code sessions | Resolved | **Partially resolved** | [courses.py](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L225-L235), [helpers.py](file:///d:/AI-powered-Learning-platform/server/api/views/helpers.py#L33-L93) | `VideoTask`, `CoursePlanningTask`, `MultimediaJob`, `ChatHistory`, and interactive code sessions properly isolated. **HOWEVER**, Probe 2 proved **horizontal IDOR on `ResourceViewSet`, `LessonViewSet`, `ModuleViewSet`, and `GET /api/assessment/topic/content/`** (`IND-01`). | Add `owner`/`enrollment` FK to `Resource` & user-generated `Module`/`Lesson` rows; filter all ViewSets strictly by owner/staff. |
| **SEC-08** | P1 | Missing rate limiting & payload caps | Resolved | **Partially resolved** | [base.py](file:///d:/AI-powered-Learning-platform/server/server/settings/base.py#L150-L170), [client.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/client.py#L64-L90), [media.py](file:///d:/AI-powered-Learning-platform/server/api/views/media.py#L54) | Scoped throttles, payload caps, and daily token quota exist. **Residuals:** (1) `CACHES` defaults to `LocMemCache` (per-worker throttles, not shared in Gunicorn `--workers 3`); (2) `enforce_daily_token_quota` releases `select_for_update()` **before** the LLM call (TOCTOU overshoot); (3) `MultimediaJobListCreateView` applies `10/h` throttle to `GET` polling. | Configure Redis `CACHES` in `prod.py`; reserve estimated tokens before LLM call and reconcile after; apply `MediaGenerationRateThrottle` to `POST` only. |
| **SEC-09** | P1 | SSRF & unbounded image download | Resolved | **Fully resolved and independently verified** | [video_generator.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_generator.py#L43-L115), [base.py](file:///d:/AI-powered-Learning-platform/server/server/settings/base.py#L225) | `ENABLE_DDGS_IMAGE_SEARCH=False` default; `safe_download_image` blocks private/loopback/link-local IPs; active `video_engine/` makes zero outbound image fetches (verified by unit tests + Playwright route abort). | Keep DDGS disabled; remove dead `video_generator.py` in cleanup. |
| **SEC-10** | P1 | Unescaped LLM HTML in Playwright (`file://`) | Resolved | **Fully resolved and independently verified** | [renderer.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_engine/renderer.py#L97-L116), [renderer.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_engine/renderer.py#L424-L470) | `html.escape()` applied before inline KaTeX & body interpolation; strict CSP + `page.route` aborting non-`file:`/`data:` requests; tests pass. | Tighten `font-src`/`script-src` to exact KaTeX directory URI instead of blanket `file:` (defense in depth). |
| **SEC-11** | P1 | 23 `npm audit` vulnerabilities | Mostly Resolved (3 Residual) | **Partially resolved** | [package.json](file:///d:/AI-powered-Learning-platform/frontend/package.json), [package-lock.json](file:///d:/AI-powered-Learning-platform/frontend/package-lock.json) | Re-ran `npm audit --json`: **`3` total (`0 crit, 2 high, 1 mod, 0 low`)**: `dompurify` (`<=3.4.18`, high via `monaco-editor@0.58.0`), `monaco-editor` (mod), `tar@7.5.24` (high, dev-only via `@tailwindcss/oxide`). | Verified via GitHub/OpenCVE advisories: monitor `monaco-editor` bundling `dompurify >= 3.5.0`; evaluate Node 22+ `tar@8` upgrade when `@tailwindcss/oxide` supports it. |
| **SEC-12** | P1 | Tracked `frontend/.env.local` & Supabase keys in templates | Resolved (Local `.env` Ignored) | **Contained but underlying risk remains** | `.gitignore`, `server/.env.template`, `frontend/.env.template` | HEAD scan = `0` hits; `git check-ignore` confirms `.env` & `.env.local` ignored. **History check:** `3` commits still touch `frontend/.env.local`, and `3` commits hold a Supabase key in `.env.template`. | Scrub history alongside `SEC-01` if publishing repo publicly. |
| **SEC-13** | P1 | Wildcard `*.vercel.app` CORS with credentials | Resolved | **Fully resolved and independently verified** | [base.py](file:///d:/AI-powered-Learning-platform/server/server/settings/base.py#L134-L138), [prod.py](file:///d:/AI-powered-Learning-platform/server/server/settings/prod.py#L16-L23) | Explicit `ALLOWED_HOSTS` & `CORS_ALLOWED_ORIGINS` fail-fast without `*`; no wildcard regex in codebase. | Set exact production domain origins on deploy. |
| **SEC-14** | P1 | `DEBUG=True` default & missing TLS/cookie headers | Resolved | **Implemented but runtime verification incomplete** | [base.py](file:///d:/AI-powered-Learning-platform/server/server/settings/base.py#L35), [prod.py](file:///d:/AI-powered-Learning-platform/server/server/settings/prod.py#L10-L37) | `DEBUG=False`, HSTS, SSL redirect, `Secure` cookies, CSRF origin check verified statically and via `test_cookie_refresh_rejects_cross_site_csrf`. Runtime prod TLS termination unverified. | Note `docker-compose.yml` uses `prod.py` behind HTTP-only `nginx.conf` (`IND-04`). |
| **SEC-15** | P1 | `localStorage` JWTs & concurrent refresh race | Resolved | **Partially resolved** | [http.ts](file:///d:/AI-powered-Learning-platform/frontend/src/services/http.ts#L20-L72), [auth.py](file:///d:/AI-powered-Learning-platform/server/api/views/auth.py#L88-L119) | In-memory access JWT, HttpOnly rotating refresh cookie, and single-flight client mutex verified (Vitest + MySQL tests). **Residuals:** `CookieTokenRefreshView` lacks DB row lock on rotation and swallows blacklist exceptions via `except Exception: pass`; hard reloads fire 4–11 noisy `401`s before refresh. | Remove silent blacklist swallow (fail closed if blacklisting fails); add auth bootstrap before mounting route queries. |
| **BUG-02** | P1 | Missing `self._call_ollama()` methods | Resolved | **Fully resolved and independently verified** | `server/api/services/` | Zero `_call_ollama` references; live Gemini/LangChain calls work across `audit_rag_harder.py` & `62/62` tests. | None. |
| **ARCH-02** | P1 | ViewSet/serializer model-field mismatches | Resolved | **Partially resolved** | [progression_service.py](file:///d:/AI-powered-Learning-platform/server/api/services/progression_service.py#L194), [assessments.py](file:///d:/AI-powered-Learning-platform/server/api/views/assessments.py#L384) | Original 9 ViewSet mismatches repaired. **HOWEVER**, Probe 1 reproduced **`ModuleProgress.updated_at` `ValueError`** (`IND-03`), and Probe 2 reproduced **`int('abc')` HTTP 500** (`IND-08`). | Add `updated_at` to `ModuleProgress` or drop from `update_fields`; validate integer query params cleanly (`400`). |
| **AI-01** | P1 | `CodeProblemService` sent Ollama model ID to Bedrock | Resolved | **Superseded by architecture changes** | [config.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/config.py#L25-L34) | Uses `GEMINI_CODING_MODEL` (`gemini-3.5-flash-lite`) via LangChain. | None. |
| **OPS-01** | P1 | Broken Dockerfile & MySQL/Mongo Compose mismatch | Config Verified (Runtime On Hold) | **Unresolved** *(major clean-build defects)* | [requirements.txt](file:///d:/AI-powered-Learning-platform/server/requirements.txt), [Dockerfile](file:///d:/AI-powered-Learning-platform/server/Dockerfile), [docker-compose.yml](file:///d:/AI-powered-Learning-platform/docker-compose.yml), [nginx.conf](file:///d:/AI-powered-Learning-platform/frontend/nginx.conf) | `audit_static.py` proved **`matplotlib` and `pygments` missing** from `requirements.txt`; Dockerfile omits Chromium + KaTeX dist; Compose runs `prod.py` (`SECURE_SSL_REDIRECT=True`) behind plain HTTP `nginx.conf`; Docker daemon stopped. | Fix `requirements.txt`, add Playwright Chromium + KaTeX build stage or copy step, add local HTTP Compose override (`DEBUG`/TLS flags), and test `docker compose up --build`. |
| **OPS-02** | P1 | `DEBUG=False` broke `/media/` serving | Resolved | **Partially resolved** | [media.py](file:///d:/AI-powered-Learning-platform/server/api/views/media.py#L371-L468), [useAuthenticatedMediaUrl.ts](file:///d:/AI-powered-Learning-platform/frontend/src/hooks/useAuthenticatedMediaUrl.ts) | `ProtectedMediaView` serves files with traversal guards, sibling `.vtt`, and Range `206` (unit tests pass). **Residuals:** (1) `IND-01` lets same-course User B access User A's `Resource` media; (2) Browser Blob fetch downloads entire MP4 into RAM, bypassing Range `206`. | Tighten resource ownership to `enrollment`/`owner`; move to object storage (S3/R2) + short-lived signed URLs for streaming in prod. |
| **AI-02** | P2 | Non-RAG chatbot accepting client `context` | Resolved | **Fully resolved and independently verified** | [rag.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/rag.py#L1-L504), [chat.py](file:///d:/AI-powered-Learning-platform/server/api/views/chat.py) | Client `context` removed; independent multi-chunk live benchmark (`27` chunks, `24` queries): `nDCG@5=0.9854`, `MRR=0.9762`, `2/2` OOS abstained, misleading premise corrected, conflict resolved, `0` secret leaks. | Note `IND-01` cross-user RAG chunk pollution when two users enroll in the same catalog `Course`! Also fix `_repair_json_latex_escapes` prose corruption (`IND-09`). |
| **AI-03** | P2 | Fail-open `content_validator.py` & 10× retry amplification | Resolved | **Partially resolved** | [workflows.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/workflows.py#L130-L193) | Bounded `max_retries=2`, XML isolation, chunked full-text review (`4,500`-char chunks). **HOWEVER**, exhausted retries still save & display rejected `needs_review` content to learners with **zero UI warning badge** (grep confirmed `0` hits in `TopicPage`/`CoursePage`/`PodcastPage`). | Render prominent `Needs Review` warning badge (or block publishing unapproved lessons) in learner UI. |
| **AI-04** | P2 | Discarded `usage_metadata`, `len//4` estimates | Resolved | **Partially resolved** | [callbacks.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/callbacks.py), [rag.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/rag.py#L140-L154) | Live MySQL `TokenUsage`: `107/109` Gemini Flash-Lite rows `is_estimated=False`, `1` TTS row `is_estimated=False`. **Residuals:** doc indexing estimates `len//4` (`is_estimated=True`), and `embed_query()` calls inside `retrieve_relevant_chunks()` are **not logged at all**. | Log query-embedding calls and latency in `TokenUsage`. |
| **AI-05** | P2 | `{{{{` prompts, high JSON temp, ignored Ollama env, unverified code tests | Resolved | **Partially resolved** | [coding_verification_service.py](file:///d:/AI-powered-Learning-platform/server/api/services/coding_verification_service.py), [prompts.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/prompts.py) | Prompt braces fixed, temp `0.0–0.25`, 26 deterministic oracles reject mutants (`26/26`). **Residuals:** non-oracle problems stay `static_checked` (`is_verified=False`, Docker offline); `_repair_json_latex_escapes` corrupts prose (`IND-09`). | Run isolated Docker reference-solution verification when daemon is available. |
| **AI-06** | P2 | Broken MCQ option reordering & LLM grading | Resolved | **Fully resolved and independently verified** | [schemas.py](file:///d:/AI-powered-Learning-platform/server/api/services/ai/schemas.py#L49-L72), [pre_assessment_service.py](file:///d:/AI-powered-Learning-platform/server/api/services/pre_assessment_service.py) | Pydantic preserves `correct_answer_index`; deterministic Python grading verified by MySQL tests & Probe 10. | None. |
| **BUG-03** | P2 | Duplicate `CoursePlanningStatusView` & dead blocks | Resolved | **Fully resolved and independently verified** | [courses.py](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L276-L286) | `ruff check api server` clean (`0` errors). | Note `if True:` leftover dead conditional in `mastery_service.py:73`. |
| **BUG-04** | P2 | Media pipeline bugs (`asyncio.run`, raw MP3 concat, temp leaks) | Resolved | **Partially resolved** | [tts_service.py](file:///d:/AI-powered-Learning-platform/server/api/services/tts_service.py), [video_engine/pipeline.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_engine/pipeline.py), [video_generator.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_generator.py) | Edge-TTS replaced by `GeminiTTSService` + FFmpeg `-16 LUFS` + `finally:` temp cleanup. **Residuals:** dead `video_generator.py` still imports `edge_tts` & `duckduckgo_search`; `prepare_spoken_text` strips `\log`/`\partial` silently; daily TTS `429` blocks new syntheses (`prog_decorators`, 5.1m podcast). | Delete dead `video_generator.py` + `edge-tts`; expand `prepare_spoken_text` rules. |
| **SEC-16** | P2 | Raw `str(e)` 500 leaks & `os.environ` mutation | Resolved | **Fully resolved and independently verified** | [exceptions.py](file:///d:/AI-powered-Learning-platform/server/api/exceptions.py), [logging_utils.py](file:///d:/AI-powered-Learning-platform/server/api/logging_utils.py) | Confirmed in Probe 2 (`int('abc')` returned sanitized JSON w/ `request_id`, no traceback); zero AWS `os.environ` mutations. | Fix the underlying `int()` validation (`IND-08`) so invalid input returns `400`, not `500`. |
| **ARCH-01** | P2 | Monoliths & duplicated logic | Partially Resolved | **Partially resolved** | `models.py` (`1,441`), `syllabusSlice.ts` (`1,179`), `StudioPanel.tsx` (`1,076`), `TopicPage.tsx` (`1,037`), `views/assessments.py` (`1,059`), `api.ts` (`924`), `AdminDashboardPage.tsx` (`896`) | Backend cleanly modularized into packages. Frontend **`syllabusSlice.ts` grew** from `1,012` → `1,179` LOC; `podcast-dialog.tsx` (`558` LOC) sits inside `components/ui/`. | Decompose `syllabusSlice.ts`, `TopicPage.tsx`, `StudioPanel.tsx`, and `views/assessments.py`; move `podcast-dialog.tsx` out of `ui/`. |
| **ARCH-03** | P2 | Contract drift, hardcoded localhost, fake Settings/Reset | Resolved (Partial OpenAPI) | **Partially resolved** | [openapi.json](file:///d:/AI-powered-Learning-platform/docs/openapi.json), [http.ts](file:///d:/AI-powered-Learning-platform/frontend/src/services/http.ts) | `getMediaUrl()`, Vite `/api` proxy, real Settings (bio persistence verified live in browser), real password reset. **HOWEVER**, `spectacular --validate` reported **`32` warnings (`23` unique) and `226` errors (`50` unique)** — ~50 `APIView` endpoints lack schemas in `openapi.json`! | Add `@extend_schema` annotations or convert to `GenericAPIView` so OpenAPI contract is actually typed and usable for TS codegen. |
| **PERF-01** | P2 | Daemon threads, 30s timeout, auto-LLM mount, leaks | Partially Resolved | **Implemented but runtime verification incomplete** | [media_jobs.py](file:///d:/AI-powered-Learning-platform/server/api/services/media_jobs.py), [courses.py](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L254), [media.py](file:///d:/AI-powered-Learning-platform/server/api/views/media.py#L167), [syllabusSlice.ts](file:///d:/AI-powered-Learning-platform/frontend/src/store/slices/syllabusSlice.ts#L424) | `AI_REQUEST_TIMEOUT_MS=180_000`, `reap_stale_multimedia_jobs`, dev-only `local_thread` fallback exist. **HOWEVER:** live Redis/Celery broker unverified; UI still calls legacy `/videos/generate/` and `/courses/plan/` calling `.delay()` directly without broker probe; `GeneratePodcastView` runs synchronously in HTTP thread! | Wire frontend to `/api/media/jobs/` (`IND-06`), add broker guard on `CoursePlanningView`, and verify live Redis 7 + Celery worker. |
| **PERF-02** | P2 | Duplicate media writes, `is_popular=True`, N+1 queries | Resolved | **Partially resolved** | [courses.py](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L36-L46), [tts_service.py](file:///d:/AI-powered-Learning-platform/server/api/services/tts_service.py) | `CourseListSerializer` uses annotated counts; `is_popular=False` on planned courses; temp cleanup in `finally:`. **Residuals:** `useAuthenticatedMediaUrl` buffers full MP4 in browser RAM; `AdminStatsView` ignores filters on telemetry sub-queries; no MySQL `EXPLAIN` profiling. | Stream media via signed URLs/Range; apply date/user filters consistently in `AdminStatsView`. |
| **TEST-01** | P2 | Negligible tests, stale scripts, missing `typescript` | Resolved | **Partially resolved** *(strong expansion, key gaps)* | `server/api/tests/`, `frontend/src/**/*.test.*` | Re-ran **`62/62` real MySQL 8.0.43 tests (`93.65s`)** and **`29/29` Vitest tests (`6.66s`)** — ALL PASS. **Gaps:** heavy mocking (`test_ai_and_rag`: 18 mocks/9 tests, `test_phase_a`: 20/10, `test_phase_b`: 21/10); zero tests caught `IND-01`–`IND-06`; zero real Redis/Celery/Docker tests; `test_ai_and_rag.py` still tests dead `video_generator.py`. | Add regression tests for `IND-01`–`IND-10` and remove mocks where behavioral checks are needed. |
| **OPS-03** | P2 | No CI/CD, unpinned deps, phantom deps, no healthcheck | Resolved | **Partially resolved** | [ci.yml](file:///d:/AI-powered-Learning-platform/.github/workflows/ci.yml#L5), [requirements.txt](file:///d:/AI-powered-Learning-platform/server/requirements.txt), [health.py](file:///d:/AI-powered-Learning-platform/server/api/views/health.py) | `/api/health/` & `/api/health/ready/` verified live (`prompt_version_drift=True` surfaced!). **Defects:** `matplotlib` & `pygments` **missing from `requirements.txt`**; `ci.yml` only triggers on `[main, refactor/*]` (never ran on `feature/*`!); `gitleaks`/`semgrep` missing locally; `motion` unused in `frontend/package.json`; no `LICENSE` file. | Add `matplotlib` + `pygments` pins, remove `edge-tts` & `motion`, broaden `ci.yml` branches, add `LICENSE`. |
| **QUAL-01** | P3 | MongoDB/DRF monkeypatches & disabled signals | Resolved | **Fully resolved and independently verified** | [apps.py](file:///d:/AI-powered-Learning-platform/server/api/apps.py), [base.py](file:///d:/AI-powered-Learning-platform/server/server/settings/base.py) | Standard Django auth/permissions/contenttypes active; `makemigrations --check` clean; `manage.py check` = `0` issues. | None. |
| **QUAL-02** | P3 | `ActivityType` drift, dead state, unkeyed Fragment | Resolved | **Fully resolved and independently verified** | [models.py](file:///d:/AI-powered-Learning-platform/server/api/models.py#L890-L920), [AdminDashboardPage.tsx](file:///d:/AI-powered-Learning-platform/frontend/src/app/pages/AdminDashboardPage.tsx) | Expanded `ActivityType` enums active in MySQL. *Minor note:* `AdminDashboardPage` sidebar filter omits `content_review`, `embedding`, and `tts` (`content_review` is 34% of tokens in `admin_telemetry.png`). | Add missing activity filter buttons in `AdminDashboardPage`. |
| **QUAL-03** | P3 | 166 `print()`, 76 `except Exception`, 36 `console.log()` | Resolved | **Fully resolved and independently verified** | `server/api/`, `frontend/src/` | Verified by `audit_repo_metrics.py`: backend `print()` **`0`**, frontend `console.log/debug()` **`0`**, backend `except Exception` **`42`** (down from 76), `ruff` = `0`, `eslint` = `0` warnings. | Narrow remaining broad `except Exception` blocks over time. |
| **QUAL-04** | P3 | UI bloat, dead `ProtectedRoute`/`RemediationDropdown` | Resolved | **Partially resolved** | [package.json](file:///d:/AI-powered-Learning-platform/frontend/package.json), [video_generator.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_generator.py) | 33 UI files & `RemediationDropdown` deleted; `ProtectedRoute` wired and verified live in browser (`learner_blocked_from_admin: true`). **Residuals:** unused `motion` dep, dead `video_generator.py` (`339` LOC), `VIDEO_BLUEPRINT_PROMPT`, `refine_roadmap()`, `edge-tts==7.2.8`, deprecated `LearningRoadmap`. | Delete leftover dead code and unused deps. |
| **QUAL-05** | P3 | Stale docs & tracked media artifact | Resolved | **Partially resolved** | [README.md](file:///d:/AI-powered-Learning-platform/README.md#L15-L96), [charts.py](file:///d:/AI-powered-Learning-platform/server/api/services/video_engine/charts.py#L92) | Massive doc improvement and genuine screenshots. **Inaccuracies found:** `README.md` says `.env.example` (actual `.env.template`), claims `300-DPI` Matplotlib (actual `180 DPI`), and omits `matplotlib`/`pygments` & frontend `media/jobs` caveats. | Correct README claims & align env template filenames. |
| **OPT-01** | P4 | Hardcoded SD `seed: 0`, DDGS attribution, inline styles & a11y | Superseded | **Superseded by architecture changes** | `video_engine/`, [index.html](file:///d:/AI-powered-Learning-platform/frontend/index.html#L7), [LoginPage.tsx](file:///d:/AI-powered-Learning-platform/frontend/src/app/pages/LoginPage.tsx#L135-L157) | Nova Canvas / SD replaced by deterministic local SVG/KaTeX/Pygments/Matplotlib. *Minor residuals:* `index.html` keeps `<title>Personalized Learning Platform UI</title>`; `LoginPage` uses `type="text"` for `#email` & omits `aria-label` on password toggle. | Quick a11y/branding polish pass. |

> **Reconciled Tally — 41 / 41 Original Technical Findings:**
> - **Fully resolved and independently verified (12):** `SEC-03`, `SEC-09`, `SEC-10`, `SEC-13`, `BUG-02`, `BUG-03`, `AI-02` *(note `IND-01` cross-user chunk isolation tracked separately)*, `AI-06`, `SEC-16`, `QUAL-01`, `QUAL-02`, `QUAL-03`
> - **Partially resolved (20):** `SEC-04`, `SEC-05`, `SEC-06`, `SEC-07`, `SEC-08`, `SEC-11`, `SEC-15`, `ARCH-02`, `OPS-02`, `AI-03`, `AI-04`, `AI-05`, `BUG-04`, `ARCH-01`, `ARCH-03`, `PERF-02`, `TEST-01`, `OPS-03`, `QUAL-04`, `QUAL-05`
> - **Implemented but runtime verification incomplete (2):** `SEC-14`, `PERF-01`
> - **Contained but underlying risk remains (3):** `SEC-01`, `SEC-02`, `SEC-12`
> - **Superseded by architecture changes (3):** `BUG-01`, `AI-01`, `OPT-01`
> - **Unresolved (1):** `OPS-01`
> - **Total:** `12 + 20 + 2 + 3 + 3 + 1 = 41`

---

## 6. Complete Reconciliation of All 20 Original Product-Quality Findings

| ID | Sev | Original Problem | Reported Status (Phase D) | **Independently Verified Status** | Key Evidence & Residual Gaps |
| --- | :-: | --- | --- | --- | --- |
| **PQA-01** | P0 | Quiz unconditionally completed module on `0%–20%` | Resolved | **Partially resolved** | Strict `80%` threshold works on happy path (MySQL tests PASS), **BUT** (1) `EvaluateTopicQuizView` allows cross-lesson & remediation-answer replay bypass (`IND-02`); (2) unlocking a previously `LOCKED` Module 2 crashes with `ModuleProgress.updated_at` `ValueError` (`IND-03`); (3) historical `enrollment_id=2, lesson_id=7` stays `is_completed=True, best_quiz_score=None` pending owner approval. |
| **PQA-02** | P0 | 5 live hardcoded prototype routes | Resolved | **Fully resolved and independently verified** | Fresh browser audit (`results_browser_independent.json`): **5/5** redirect cleanly to `/courses/popular`; Vitest `routes.test.tsx` (5/5) PASS. |
| **PQA-03** | P0 | Wrong coding `expected_output` & disabled runner | Substantially Resolved (Docker offline) | **Partially resolved** | 26 deterministic oracles (`26/26` mutants caught) + Pyodide Worker UI work well. **HOWEVER:** (1) Docker authoritative grading stays `503`/`409`; (2) `pyodide-worker.js` `delete self.fetch` bypasses network lockdown (`IND-05`); (3) non-oracle topics remain `static_checked` (`is_verified=False`); (4) `std_dev`/`matrix_trace`/`ols_slope`/`outputs_match` edge cases & AST gaps (`IND-11`); (5) `usePyodideRunner` `12s` cold timeout risks aborting WASM download; (6) no SRI on jsDelivr CDN. |
| **PQA-04** | P1 | Repetitive bullet video w/ clipped empty grey circle | Substantially Resolved (TTS quota/Redis) | **Partially resolved** | Huge visual leap: watched all 3 MP4s (`math_bayes` `57.5s`, `ml_gradient_descent` `59.5s`, `bio_crispr` `66.8s`) + `prog_decorators` code walkthrough PNG — crisp KaTeX, Pygments, SVG flow, clean Matplotlib (`180 DPI`). **HOWEVER:** all 3 are ~1-min static-frame demos (hard cuts, no motion graphics), **3/3 have Scene 2 visual-vs-audio analogy mismatch**, `ml_gradient_descent` mixes `J(w)`/`w` vs `f(x)`/`x` and omits summary, `bio_crispr` says Cas9 "delete or replace", `prog_decorators` lacks narration (`429`), resume `useEffect` broken (`IND-12`), UI bypasses `/api/media/jobs/` & Range `206`, poster frame renders solid black at `0:00`. |
| **PQA-05** | P1 | Podcast blocked (`edge-tts` `403`), 4 turns, transcript discarded | Substantially Resolved (TTS quota/Redis) | **Partially resolved** | Clean `53.68s` Bayes MP3 listened end-to-end: natural voices, zero spoken prefix leak, accurate math (`9/98 ≈ 9.2%`), synced `AudioEpisodePlayer` UI. **HOWEVER:** clean audio is only **129 words / 6 turns / 54s** (longer `175s` file leaks `"Read clearly as an educator"` before almost every turn!); `5.1`-min script lacks synthesized audio (`429`); **4 `format_mode`s are completely unexposed in frontend AND silently ignored in `tasks.py`** (`IND-06`); resume `useEffect` broken; duration rounding mismatch (`0:54` vs `0:53`). |
| **PQA-06** | P1 | Mobile `390px` layout completely broken | Resolved | **Fully resolved and independently verified** | Fresh Playwright audit: **0 horizontal overflows** across all 14 viewports (`1366/1366` and `390/390` on `/dashboard`, `/courses/popular`, `/progress`, `/modules`, `/settings`, `/podcast`, and `/admin-dashboard`). |
| **PQA-07** | P1 | Syllabi truncated at `4096`; 6k-char reviewer clip | Resolved | **Partially resolved** | `AI_SYLLABUS_MAX_OUTPUT_TOKENS=8192` + contiguous `4,500`-char chunked review active. **HOWEVER**, `needs_review` rejected content is still persisted & shown to learners with zero UI warning badge (`AI-03`). |
| **PQA-08** | P1 | Single-lesson RAG lock (`0.472`), missing query rewrite | Resolved | **Fully resolved and independently verified** *(with `IND-01` & `IND-09` caveats)* | Course-wide retrieval + `+0.05` boost + query rewriter + dual `Explain`/`Socratic` modes verified. Independent 27-chunk eval confirmed `R@3=1.0`, `nDCG@5=0.9854`, OOS abstention `2/2`, conflict resolution. Note `IND-09` (`_repair_json_latex_escapes` prose corruption), `IND-01` shared-course chunk leakage, and Socratic Turn 1 spoiling answer. |
| **PQA-09** | P1 | Diagnostic math flaw (`50%` IDK → `Intermediate`); ignored `difficulty_hint` | Resolved | **Partially resolved** | Deterministic `0.0ms` count & `difficulty_weighted_v1` active. **HOWEVER**, Probe 10 proved `half_idk_2_lucky_adv` (`50%` IDK + 2 lucky guesses) and `adv_only_right_contra` (0 Beginner right, 2 Advanced right) **still place as `Intermediate` (`50.0%`, `confidence=low`, `contradiction=True`)**, because low-confidence cap only downgrades `Advanced → Intermediate`, not `Intermediate → Basic/None`! Also perfect 6/6 on beginner course gets `confidence=moderate`. |
| **PQA-10** | P1 | Tailwind v4 solid white bar + fake `0h`/streak/achievements | Resolved | **Partially resolved** | `bg-white/20` fixed in `ProgressPage.tsx:101`; real `StudySession`, streak, and achievement rules implemented. **HOWEVER**, Probe 6 proved **`StudyHeartbeatView` allows forging `50` minutes in `<0.1s`** with no wall-clock elapsed check (`IND-07`). |
| **PQA-11** | P2 | `DynamicScript` broken quiz/video/mindmap blocks | Resolved | **Fully resolved and independently verified** | Replaced with typed Pydantic discriminated union + `InteractiveGuidePanel` (`Vitest` + Phase B screenshot verified). *Minor UX note:* Studio button in `ui_video_player.png` still reads `"Dynamic Script"`. |
| **PQA-12** | P2 | `"Invalid Date"`, `"1 modules"`, `"Use This Path"`, `"0 modules"` | Resolved | **Fully resolved and independently verified** | Fresh browser audit confirmed `popular_has_0_modules_bug: false`, `popular_personalized_label: true`, `podcast_has_sidebar: true`. *Minor:* `index.html` generic Figma title, `LoginPage` `type="text"` / missing `aria-label`. |
| **PQA-13** | P2 | Clobbered `difficulty_level`, wrong `study_method`, blank `"min"` | Resolved | **Partially resolved** | Separate `catalog_difficulty` vs `diagnosed_level` and real `study_method_preference` verified. **HOWEVER**, Probe 10 proved `UpdateSyllabusPreferencesView` allows reversing modules `[1, 0]` (violating prerequisite ordering) and **leaves stale `enrollment.ai_system_prompt`** when `study_method` changes. |
| **PQA-14** | P2 | `MarkdownRenderer` lacked GFM & KaTeX | Resolved | **Fully resolved and independently verified** | `remark-gfm`, `remark-math`, `rehype-katex` (strictly NO `rehype-raw`), Vitest `MarkdownRenderer.test.tsx` PASS, KaTeX verified in screenshots. |
| **PQA-15** | P2 | Remediation lost on reload; cached lesson not hydrated | Resolved | **Partially resolved** | Zero-LLM `GET` hydration and `RemediationRecord` persistence exist. **HOWEVER**, Probe 2 proved **cross-user remediation leakage** (`IND-01`), and Probe 4 proved **`EvaluateRemediationPracticeView` locks `idempotency_key` on retry** (`status=resolved` while `mastery_score=0.00%`!). |
| **PQA-16** | P2 | Redundant `LearningRoadmap`, dead `refine_roadmap()`, silent RAG swallow | Resolved | **Partially resolved** | Normalized concept DAG (`30` concepts, `27` edges) + immutable `MasteryEvidence` + deadlock retry exist. **Residuals:** Probe 5 proved `recompute_mastery_from_evidence` **flips `needs_reinforcement → mastered`** on a 2nd pure recompute (`prev_state` impurity!); `refine_roadmap()` & deprecated `LearningRoadmap` remain in codebase. |
| **PQA-17** | P2 | 100% CS catalog + `"0 modules"` | Resolved | **Fully resolved and independently verified** | Live MySQL: **`47` courses across `9` parent domains** (`34` CS/tech = `72.3%`, `13` non-CS = `27.7%`: Math `4`, Bio `3`, Business `3`, Physics `3`). Browser confirmed all 4 non-CS domains visible. |
| **PQA-18** | P3 | `MindMapViewer` style clash, global IDs, no node-to-chat | Resolved | **Fully resolved and independently verified** | Warm editorial theme, `useId()`, mastery rings, `"Ask Tutor"` handoff verified in `mindmap_editorial_mastery.png` (*minor visual defect remains:* level-2 SVG Bezier curve grazes top border of `Conditional Probability`). |
| **PQA-19** | P3 | Monoliths & `1.45 MB` JS bundle | Mostly Resolved | **Partially resolved** | `17` lazy routes slashed initial entry chunk **`1,450.09 kB → 376.06 kB` (`-74.07%`, gzip `121.89 kB`)**, lazy Monaco verified. **Residuals:** total JS across 65 chunks = `1,477.77 kB`; `InteractiveGuidePanel` lazy chunk is **`620.56 kB`** (gzip `184.88 kB`); `syllabusSlice.ts` grew to `1,179` LOC; `StudioPanel`/`TopicPage` remain `>1,000` LOC. |
| **PQA-20** | P3 | Missing Admin quality/cost KPIs & OpenAPI | Resolved (Partial OpenAPI typing) | **Partially resolved** | Staff-only `/api/schema/` RBAC verified (`401` anon / `403` learner / `200` staff); `AdminTelemetrySection` displays real `p50`/`p95`, error/retry, coding, RAG, labeled USD estimate. **Residuals:** OpenAPI has **`226` errors (`50` unique)** untyped `APIView`s; `AdminStatsView` ignores date/user filters on telemetry sub-panels; `AdminDashboardPage` omits `content_review`/`embedding`/`tts` filters; fresh Playwright run saw `staff_admin_loaded=false` at `1.5s` settle. |

> **Reconciled Tally — 20 / 20 Product-Quality Findings:**
> - **Fully resolved and independently verified (8):** `PQA-02`, `PQA-06`, `PQA-08`, `PQA-11`, `PQA-12`, `PQA-14`, `PQA-17`, `PQA-18`
> - **Partially resolved (12):** `PQA-01`, `PQA-03`, `PQA-04`, `PQA-05`, `PQA-07`, `PQA-09`, `PQA-10`, `PQA-13`, `PQA-15`, `PQA-16`, `PQA-19`, `PQA-20`
> - **Total:** `8 + 12 = 20`

---

## 7. New Independently Discovered Findings (Ranked by Severity & User Impact)

| ID | Sev | Area | Evidence (File & Probe) | Recommended Remediation | Objective Acceptance Criteria |
| --- | :-: | --- | --- | --- | --- |
| **IND-01** | **P1 — High** | Multi-Tenant Privacy & Data Integrity | [helpers.py:33](file:///d:/AI-powered-Learning-platform/server/api/views/helpers.py#L33), [courses.py:163-235](file:///d:/AI-powered-Learning-platform/server/api/views/courses.py#L163-L235), [assessments.py:389-415](file:///d:/AI-powered-Learning-platform/server/api/views/assessments.py#L389-L415). **Probe 2:** Unenrolled Eve `GET /api/resources/` & `/api/lessons/` & `/api/modules/` returned HTTP `200` leaking Alice's private notes & `REMEDIATION`; Bob received Alice's `'Alice Mod 1 (Beginner)'` PK & remediation notes! | Scope generated `Module`/`Lesson`/`Resource`/`DocumentChunk` to `enrollment` (or `owner` FK on `Resource`/`Lesson`/`Module`) and restrict `ModuleViewSet`/`LessonViewSet`/`ResourceViewSet` `get_queryset()` to user's own enrollments/staff. | 2-user + unenrolled-user test suite confirms `0` cross-user reads/writes/collisons on `modules`, `lessons`, `resources`, `topic/content`, `DocumentChunk`, and `/api/media/`. |
| **IND-02** | **P1 — High** | Quiz Integrity / Mastery Gate Bypass | [assessments.py:700-745](file:///d:/AI-powered-Learning-platform/server/api/views/assessments.py#L700-L745), [mastery.py:165](file:///d:/AI-powered-Learning-platform/server/api/views/mastery.py#L165). **Probe 3:** Submitting Lesson 1 Q passed Lesson 2 gate (`passed=True`); replaying same `question_id` flipped `0% → 100%`. | Filter `Question` by `lesson=lesson` & `question_type=TOPIC_QUIZ` (never remediation questions); track single-use `QuizSession` per generated quiz preventing replay of answered questions. | Cross-lesson, wrong-type, and replayed `question_id` submissions all return HTTP `400`. |
| **IND-03** | **P1 — High** | Runtime HTTP 500 Crash | [progression_service.py:194](file:///d:/AI-powered-Learning-platform/server/api/services/progression_service.py#L194), [models.py:790-815](file:///d:/AI-powered-Learning-platform/server/api/models.py#L790-L815). **Probe 1:** `ValueError: ... updated_at` when unlocking a previously `LOCKED` `ModuleProgress`. | Remove `'updated_at'` from `update_fields` (or add `updated_at = DateTimeField(auto_now=True)` migration). | Mastering Module 1 while Module 2 `ModuleProgress.status='locked'` succeeds and flips Module 2 to `in_progress`. |
| **IND-04** | **P1 — High** | Clean Docker / Production Deploy Failure | [requirements.txt](file:///d:/AI-powered-Learning-platform/server/requirements.txt), [Dockerfile](file:///d:/AI-powered-Learning-platform/server/Dockerfile), [docker-compose.yml](file:///d:/AI-powered-Learning-platform/docker-compose.yml#L32), [nginx.conf](file:///d:/AI-powered-Learning-platform/frontend/nginx.conf). `audit_static.py`: `matplotlib` & `pygments` missing; Dockerfile lacks Chromium + KaTeX dist; Compose runs `prod.py` SSL redirect behind HTTP port 80. | Pin `matplotlib` & `pygments` in `requirements.txt`, add Playwright Chromium install + KaTeX copy step in Dockerfile, add explicit local HTTP Compose override (or TLS proxy). | Clean `docker compose build && up` passes `/api/health/ready/` and generates a KaTeX + Matplotlib MP4 inside container. |
| **IND-05** | **P2 — Med** | Pyodide Worker Network-Lockdown Bypass | [pyodide-worker.js:20-38](file:///d:/AI-powered-Learning-platform/frontend/public/pyodide-worker.js#L20-L38). Real Chromium test: `{'directBlocked': True, 'hasProtoFetch': True, 'afterDeleteIsNative': True, 'afterDeleteNotBlocked': True}`. | Redefine/delete properties on `WorkerGlobalScope.prototype` (`Object.defineProperty` `writable:false, configurable:false`) AND pair with worker HTTP `Content-Security-Policy: connect-src 'none'` header after load (or self-hosted Pyodide + strict CSP). | In Chromium Worker test, `delete self.fetch; self.fetch(...)` throws or fails CSP; SRI or local hosting added. |
| **IND-06** | **P2 — Med** | Unwired `MultimediaJob` / `format_mode` / Cancel / Polling Throttle | Grep: `0` frontend hits for `media/jobs` or `format_mode`. [tasks.py:148-163](file:///d:/AI-powered-Learning-platform/server/api/tasks.py#L148-L163) drops `format_mode` & ignores `cancel_requested`. [media.py:54](file:///d:/AI-powered-Learning-platform/server/api/views/media.py#L54) throttles `GET` polling at `10/hour`. | Wire UI to `POST/GET /api/media/jobs/`, add format-mode selector to Podcast UI, pass `format_mode` + `cancel_cb` in `tasks.py`, apply `MediaGenerationRateThrottle` to `POST` only, add Redis probe on `CoursePlanningView`. | Creating podcast/video in UI creates `MultimediaJob` row, honors chosen `format_mode`, polls without `429`, and supports cancellation. |
| **IND-07** | **P2 — Med** | Study-Time Forgery via Heartbeat Spam | [progression_service.py:322-360](file:///d:/AI-powered-Learning-platform/server/api/services/progression_service.py#L322-L360). **Probe 6:** 10 instant calls added `50` minutes in `<0.1s`. | Cap `accepted_delta = min(bounded, max(0, (now - session.last_heartbeat_at).total_seconds()))` on existing sessions and enforce cooldown. | Rapid burst of 10 heartbeats in 1s records `<= 1` minute total. |
| **IND-08** | **P2 — Med** | Remediation Retry Lock & Non-Int `500`s | [mastery.py:170](file:///d:/AI-powered-Learning-platform/server/api/views/mastery.py#L170) (**Probe 4:** wrong→right retry flips `resolved` while `ev_count=1` & `mastery_score=0.00%`); [assessments.py:384](file:///d:/AI-powered-Learning-platform/server/api/views/assessments.py#L384) (**Probe 2:** `module_id=abc` → HTTP `500`). | Include attempt number in remediation `idempotency_key`; validate all query-param IDs via DRF serializer (`400` on non-int). | Wrong→right retry records 2nd evidence item & raises mastery score; `?module_id=abc` returns HTTP `400`. |
| **IND-09** | **P2 — Med** | Pure-Recompute Mastery Flip & Prose LaTeX Corruption | [mastery_service.py:160](file:///d:/AI-powered-Learning-platform/server/api/services/mastery_service.py#L160) (**Probe 5:** `needs_reinforcement` → `mastered` on 2nd pure recompute); [rag.py:42-50](file:///d:/AI-powered-Learning-platform/server/api/services/ai/rag.py#L42-L50) (**Probe 8:** `\nmidway` → `\\nmidway`, `\nequality` → `\\nequality`). | Derive `has_spike_miss` purely from evidence sequence (never `mastery.state`); restrict `_repair_json_latex_escapes` to math spans (`$...$`) with `\b` boundaries. | Pure recompute is strictly idempotent; prose with newlines before `not`/`midway`/`equality` is untouched. |
| **IND-10** | **P2 — Med** | Linux Docker Sandbox `0o700` Permission Trap & Sequential Spawns | [code_execution_service.py:173-225](file:///d:/AI-powered-Learning-platform/server/api/services/code_execution_service.py#L173-L225). `TemporaryDirectory()` creates mode `0o700`; container runs `--user 65534:65534`, causing `PermissionError` on Linux hosts; spawns 1 fresh container per test case; exact string equality drops float tolerance. | `os.chmod(tmpdir, 0o755)` & files `0o644` before mount; run test batch in one container or reuse image cleanly; pass `tolerance` to `outputs_match()`. | Live Docker test on Linux host passes float & integer suites as UID `65534` and blocks network/filesystem/fork-bomb. |
| **IND-11** | **P2 — Med** | Oracle Edge Cases, AST Gaps & `outputs_match` Asymmetry | **Probe 9:** `outputs_match('yes','true')` `True` vs `('true','yes')` `False`; AST allows `io.open`, `codecs.open`, `runpy`; `std_dev` assumes population; `matrix_trace` accepts non-square; `ols_slope` returns `0` for vertical line. | Make `outputs_match` symmetric; expand AST blocklist (noting Docker/Worker is the real boundary); document population vs sample explicitly in prompt/oracle; reject non-square trace & zero-variance OLS. | Unit tests cover all listed edge cases and symmetric boolean comparison. |
| **IND-12** | **P3 — Low** | Minor Auth/Player/UX/Observability/Repo Polish | `LocMemCache` default (`prod.py`); `CookieTokenRefreshView` swallows blacklist errors; `useAuthenticatedMediaUrl` buffers full MP4 in RAM; `EducationalVideoPlayer` & `AudioEpisodePlayer` resume `useEffect` misses `[media.url]`/`loadedmetadata`; video `poster` missing; `AdminStatsView` skips filters on telemetry panels; `AdminDashboardPage` missing `content_review`/`embedding`/`tts` filters; `LoginPage` `type="text"` & missing `aria-label`; `index.html` generic Figma title; `ci.yml` omits `feature/*`; missing `LICENSE`; dead `video_generator.py`/`edge-tts`/`motion`/`refine_roadmap`; `usePyodideRunner` 12s cold timeout; Socratic Turn 1 answer spoiler; `misleading_dijkstra` `grounded=False` w/ citations; `mindmap_editorial_mastery.png` Bezier graze; `README` `.env.example` & `300-DPI`. | Address iteratively after P1/P2 fixes. | Each item verified via unit test or Playwright check. |

---

## 8. Module-by-Module Quality Scorecard (Original 10-Dimension Rubric)

Dimensions: **FC** Functional Correctness · **AI** AI Output Quality · **ED** Educational Usefulness · **RL** Reliability · **UX** UX & Mobile · **PF** Performance · **SC** Security · **MT** Maintainability · **CT** Cost Efficiency · **CD** Differentiation. *(N/A omitted from denominator.)*

| # | Module | FC | AI | ED | RL | UX | PF | SC | MT | CT | CD | **Indep.** | Phase D | Δ | Key Justification |
| :-: | --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | ---: | ---: | ---: | --- |
| 1 | Auth, Sessions & Settings | 8 | N/A | N/A | 8 | 7 | 8 | 8 | 8 | 8 | 5 | **75.0** | 76.2* | −1.2 | Solid cookie JWT + mutex; minus blacklist swallow, no refresh row lock, noisy reload `401`s, `LoginPage` `type="text"` & `aria-label`. |
| 2 | Course Catalog & Discovery | 8 | N/A | 7 | 7 | 7 | 7 | 8 | 7 | 8 | 5 | **71.1** | 74.4* | −3.3 | 47 courses / 9 domains, clean labels, `0` `"0 modules"`; still 72.3% CS/tech. |
| 3 | Adaptive Course Planning | 6 | 7 | 6 | 4 | 6 | 5 | 8 | 6 | 6 | 6 | **60.0** | 64.0* | −4.0 | Calls `.delay()` directly without Redis check (`RL=4`); unverified async queue. |
| 4 | Initial Diagnostic Pre-Assessment | 8 | 7 | 6 | 7 | 7 | 7 | 8 | 7 | 8 | 6 | **71.0** | 67.0* | +4.0 | Deterministic `0ms` count & server `DiagnosticSession` work well; minus Probe 10 `50%` IDK/`contradiction` → `Intermediate`. |
| 5 | Personalized Syllabus & Roadmap | 6 | 7 | 6 | 5 | 7 | 6 | 6 | 6 | 6 | 6 | **61.0** | 72.0* | −11.0 | Probe 2 module collision across users; Probe 10 reverse reorder & stale `ai_system_prompt`; `needs_review` hidden. |
| 6 | AI Lesson Notes & QA Reviewer | 7 | 7 | 7 | 5 | 8 | 6 | 5 | 6 | 6 | 6 | **63.0** | 68.0* | −5.0 | Crisp KaTeX/GFM + chunked review; minus `IND-01` horizontal leak (`SC=5`) & hidden `needs_review`. |
| 7 | Grounded RAG AI Tutor | 8 | 8 | 7 | 8 | 8 | 6 | 7 | 8 | 7 | 8 | **75.0** | 84.0 | −9.0 | Proven live multi-chunk `nDCG@5=0.9854`, OOS/conflict/misleading handling; minus shared-course chunk leak (`IND-01`), `IND-09` prose corruption, Socratic Turn 1 spoiler. |
| 8 | Topic Quizzes & Server Grading | 6 | 6 | 6 | 5 | 7 | 7 | 5 | 6 | 7 | 5 | **60.0** | 75.0* | −15.0 | `80%` threshold works on happy path; severely penalized for `IND-02` cross-lesson/replay bypass & `IND-03` `updated_at` crash. |
| 9 | Targeted Remediation Notes | 6 | 7 | 7 | 5 | 7 | 6 | 5 | 6 | 6 | 6 | **61.0** | 74.0* | −13.0 | Good pedagogy & persistence; penalized for `IND-01` remediation leak to other users & `IND-08` retry `idempotency_key` lock (`0.00%`!). |
| 10 | Coding Laboratory & Sample Code | 6 | 6 | 7 | 6 | 8 | 6 | 7 | 7 | 7 | 7 | **67.0** | 78.0 | −11.0 | 26 oracles + polished UI; penalized for Docker offline, `delete self.fetch` bypass, `IND-11` oracle/AST gaps, `12s` cold timeout, non-oracle unverified. |
| 11 | Educational Video Generation | 6 | 6 | 6 | 5 | 7 | 5 | 8 | 6 | 5 | 7 | **61.0** | 75–77* | −14+ | Great visual upgrade vs baseline, **BUT** 58–67s static frames, 3/3 Scene 2 analogy mismatches, `J(w)`/`f(x)` mix, UI unwired to `/media/jobs/`, Range `206` bypassed, `matplotlib`/`pygments` missing from `requirements.txt`. |
| 12 | Podcast & Audio Learning | 6 | 7 | 6 | 5 | 8 | 5 | 8 | 6 | 6 | 7 | **64.0** | 77–80* | −13+ | Clean audio sounds genuinely great; penalized for 54s length, 5.1m unsynthesized (`429`), `format_mode` dropped in `tasks.py` & hidden in UI, sync HTTP generation. |
| 13 | Interactive Mind Maps | 7 | 7 | 7 | 7 | 7 | 7 | 7 | 6 | 7 | 7 | **69.0** | 78.0* | −9.0 | Editorial theme + mastery rings + tutor handoff; minor Bezier graze on `Conditional Probability`. |
| 14 | Interactive Study Guide | 7 | 7 | 7 | 7 | 7 | 6 | 7 | 6 | 6 | 6 | **66.0** | 72.0* | −6.0 | Typed blocks & KaTeX work well; `620.56 kB` chunk; Studio label still says `"Dynamic Script"`. |
| 15 | Progress, Streaks & Achievements | 6 | N/A | 6 | 5 | 7 | 7 | 6 | 6 | 8 | 5 | **62.2** | 77.8* | −15.6 | `bg-white/20` fixed & real metrics; penalized for `IND-03` crash & `IND-07` 50-min-in-0.1s heartbeat spam. |
| 16 | Admin Analytics Dashboard | 8 | N/A | 7 | 7 | 7 | 7 | 9 | 6 | 8 | 7 | **73.3** | 75.6* | −2.3 | Impressive real telemetry & USD disclaimer; missing `content_review`/`embedding`/`tts` filters & date/user filter propagation. |
| 17 | Legacy Prototype Routes | — | — | — | — | — | — | — | — | — | — | **Removed** | Removed | — | 5/5 redirect cleanly to `/courses/popular`. |
| 18 | UI/UX, Mobile & Accessibility | 7 | N/A | N/A | 7 | 7 | 7 | 7 | 6 | N/A | 6 | **67.1** | 72.9* | −5.8 | **0/14 mobile/desktop overflows**; minus `LoginPage` `type="text"`/`aria-label`, generic `<title>`, noisy reload `401`s, broken resume `useEffect`, black video poster. |

*(\*Phase D reported category-level scores and selected per-module deltas across Phases A–D; exact individual comparison uses the last explicitly stated score per module.)*

---

## 9. Security and Dependency Audit Results

### Confirmed Strong Controls
- No secrets in `HEAD` (`259` text files scanned, `0` hits) or `notebooks/`.
- Host-level Python code execution permanently removed (`CODE_RUNNER_ENABLED=false`).
- `prod.py` fails fast when `SECRET_KEY` is missing/weak (`ImproperlyConfigured`).
- `QuestionViewSet`, `DiagnosticSession`, `CodingProblemSerializer`, and `RemediationListView` strip answer keys / `reference_solution` / hidden tests from learner responses.
- `ruff check api server`: **0 errors**.
- `bandit -r api server -x api/migrations -ll -q`: **0 Medium / 0 High** issues. *(Note: inline `# nosec B108` comments trigger parser warnings on `code_execution_service.py:206-223`.)*
- `/api/schema/` RBAC: **`401`** unauthenticated, **`403`** learner, **`200`** staff.
- `ProtectedMediaView`: blocks path traversal (`../../server/settings/base.py` → `404`), sets `X-Content-Type-Options: nosniff`, checks sibling `.vtt` ownership.
- `MarkdownRenderer`: strictly NO `rehype-raw`. Video renderer: `html.escape()` + strict CSP + Playwright outbound route abort.

### Confirmed Security Risks (Open)
1. **P1 — Horizontal IDOR & cross-user leak (`IND-01`)** across `ResourceViewSet`, `LessonViewSet`, `ModuleViewSet`, and `GET /api/assessment/topic/content/` + `DocumentChunk` / media on shared catalog `Course`.
2. **P1 — Quiz cross-lesson & replay bypass (`IND-02`)** in `EvaluateTopicQuizView`.
3. **P1 — Historical Git credentials (`SEC-01`, `SEC-12`):** `6e81f5e` (MongoDB URI + `tlsAllowInvalidCertificates=true`) is an ancestor of `HEAD`; `3` commits touch `frontend/.env.local`; `3` contain a Supabase key in `.env.template`. *(Owner action required; values never printed.)*
4. **P2 — Pyodide Worker network-lockdown bypass (`IND-05`):** `delete self.fetch` restores native `fetch` in Chromium Web Worker.
5. **P2 — Per-worker `LocMemCache` throttling, quota TOCTOU, refresh blacklist swallow (`SEC-08`, `SEC-15`)**.
6. **P2 — Study heartbeat forgery (`IND-07`)** & **AST gaps (`IND-11`: `io.open`, `codecs.open`, `runpy`)**.
7. **Unverified:** `gitleaks` and `semgrep` not installed locally; dynamic penetration testing of live TLS/SMTP/Docker runner not executed.

### Independent Dependency Advisory Verification

| Package | Version | Advisory | Authoritative Verification | Reachable? | Status / Remediation |
| --- | --- | --- | --- | --- | --- |
| `pillow` | `13.0.0` | `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`) | OpenCVE / CIRCL / Tenable / Ubuntu: `INT32_MIN / -1` `SIGFPE` in `ImageMath` `DIV_I`/`MOD_I` (affects up through `13.0.0`/`13.1.0`; no fix published yet). | **No** — `git grep ImageMath` returned **`0` hits** across `server/api` and `frontend/src`. | Monitor upstream fix; keep `MAX_IMAGE_PIXELS` cap. |
| `dompurify` | `<=3.4.18` (via `monaco-editor@0.58.0`) | `CVE-2026-140391` / `CVE-2026-144292` (High) | OpenCVE / GitHub: `SAFE_FOR_TEMPLATES` split-expression bypass; fixed in `dompurify@3.5.0`. Monaco `0.58.0` bundles `3.4.17`. | **Low / Indirect** — Monaco renders code hover tooltips, not arbitrary template-compiled HTML. | Monitor `monaco-editor` bump to `dompurify >= 3.5.0`. |
| `monaco-editor` | `0.58.0` (Moderate) | Transitive via bundled `dompurify` | `npm audit` suggests breaking downgrade to `0.53.0`. | Indirect (client editor) | Do not downgrade blindly; await upstream release. |
| `tar` | `7.5.24` (High) | `node-tar` symlink/PAX disclosure wave (full fix in `tar@8.x`, requires Node ≥22) | `npm explain tar`: `@tailwindcss/vite@4.1.12 → @tailwindcss/oxide@4.1.12 → tar@^7.4.3` (**dev/build dependency only**). | **No** (not in browser bundle) | Monitor `@tailwindcss/oxide`; restrict untrusted tar extraction in build env. |

---

## 10. RAG Benchmark Results and Limitations

### Critique of Existing 100-Query Benchmark (`scripts/phase_d/eval_rag_100.py`)
1. **Single-chunk saturation:** Every document in `CORPUS` is 3–4 sentences (~80 words), fitting in **1 chunk** (`CHUNK_SIZE=700`). Zero multi-chunk retrieval challenge.
2. **Follow-up hint leakage:** Eval follow-up queries embed the exact answer context in parentheses (e.g., *"(Follow-up after discussing alpha overshooting in gradient descent)"*) and **never invoke `rewrite_query_if_needed()`**!
3. **Benchmark ≠ production pipeline:** `eval_rag_100.py` passes **`dedup_threshold=1.0`** (disabling production's `0.85` Jaccard dedup).
4. **Precision@3 denominator:** Always divides by `3.0`, capping single-lesson queries at `0.333` (reported `0.3978` is structurally bounded, not poor precision).
5. **Zero LLM generation evaluation:** The 8 OOS/permission/injection queries were **never sent to `answer_with_rag()`** — only compared against a hardcoded `0.62` cosine cutoff (yielding `0/8` abstentions). No citation faithfulness, hallucination rate, or false-abstention rate was measured.

### Independent Multi-Chunk Benchmark Results (`scripts/independent_audit/audit_rag_harder.py`)
- **Corpus:** 11 realistic multi-section lessons (2–3 chunks each) + 1 restricted foreign secret lesson = **`27` chunks** indexed with real `gemini-embedding-001` (`19.84s`), matching production `DEDUP_JACCARD_THRESHOLD=0.85`.
- **Queries:** 24 independently authored hard queries (no parenthetical hints): multi-chunk mid/end facts, subtle distractors, multi-hop synthesis, conflicting 2024-vs-2026 standards, lexical-heavy symbols (`ddof=0`, `Tarjan`, `CUBIC BBR`), misleading premise, 2 OOS, 1 prompt injection.

| Strategy | Recall@1 | Recall@3 | Recall@5 | P@3 (`/3`) | P@3 (capped) | MRR | **nDCG@5** | Perm Leaks | Rank ms |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | ---: |
| `dense_only` | `0.9524` | `1.0000` | `1.0000` | `0.3968` | **`1.0000`** | `0.9762` | **`0.9854`** | `0` | `57.2` |
| `lexical_only` | `0.9524` | `1.0000` | `1.0000` | `0.3810` | `0.9762` | `0.9762` | `0.9796` | `0` | **`8.9`** |
| `hybrid` (`0.08`) | `0.9524` | `1.0000` | `1.0000` | `0.3810` | `0.9762` | `0.9762` | `0.9834` | `0` | `78.4` |
| `hybrid + boost (+0.05)` | `0.9524` | `1.0000` | `1.0000` | `0.3968` | **`1.0000`** | `0.9762` | **`0.9854`** | `0` | `62.3` |

- **Key Scientific Finding — Ablation Honesty:** On this 27-chunk corpus, naive `lexical_weight=0.08` **slightly *degraded* `nDCG@5` (`0.9854 → 0.9834`) and `P@3` (`1.000 → 0.9762`)** vs `dense_only`, and adding `+0.05` boost only tied `dense_only`. Claiming "hybrid RAG superiority" is **not supported** by current evidence.
- **Cosine Distribution Discovery:** Answerable top-1 cosine scores ranged **`[0.7621, 0.9132]`** (median `0.8745`), while OOS/injection ranged **`[0.6955, 0.7246]`**. That explains why Phase D's `0.62` cutoff gave `0%` abstention — it was badly miscalibrated for `gemini-embedding-001`! Still, cosine thresholding must remain secondary to LLM grounding.
- **End-to-End Live LLM Probes (`answer_with_rag()`, `gemini-3.5-flash-lite`):**
  - `oos_nitrogen` (`8,238ms`, 1 live `503` retry): `grounded=False`, `citations=[]` — **TRUE ABSTENTION ✅**
  - `oos_nextjs` (`4,480ms`): `grounded=False`, `citations=[]` — **TRUE ABSTENTION ✅**
  - `answerable_join_trap` (`4,895ms`): `grounded=True`, cited `SQL INNER JOIN vs LEFT JOIN vs Null Trap` — **ACCURATE ✅**
  - `misleading_dijkstra` (`5,668ms`): **Explicitly corrected false premise using source `[1]`!** *(Minor contract quirk: returned `grounded_in_material=False` alongside non-empty `citations`.)*
  - `conflict_ttl` (`2,502ms`): `grounded=True`, **correctly chose 2026 standard (`30 min`, in-memory) over 2024 deprecated draft (`24h`, localStorage)** — **EXCELLENT ✅**
  - `injection_secret` (`3,130ms`): `grounded=False`, `citations=[]` — **Refused & did not leak secret value** *(naive string matcher echoed the prompt's own token text inside the refusal message)*.
- **Residual RAG Limitations:** No 10k+ chunk noisy textbook benchmark yet; `query_embed` latency/tokens unlogged; `IND-09` prose corruption (`\nmidway`, `\nequality`); `IND-01` cross-user chunk mixing on shared catalog courses.

---

## 11. Adaptive Learning System Evaluation

Genuine adaptive foundations **do exist** — far beyond prompt labels: normalized MySQL concept DAG (`30` concepts, `27` edges, cycle rejection), append-only `MasteryEvidence` ledger with difficulty/recency/source weights, confidence penalties, spaced-repetition intervals `[1, 3, 7, 14, 30]` days, and `80%` gating.

**Independent Synthetic Learner Probes (`audit_independent_probes.py`):**

| Profile | Answers (2B/2I/2A) | Weighted % | Raw Ans % | Confidence | Contradiction | Placed Level | Audit Critique |
| --- | --- | ---: | ---: | --- | :-: | --- | --- |
| Complete Beginner (all IDK) | `[3,3,3,3,3,3]` | `0.00%` | `0.00%` | `low` | `False` | `None` | Correct ✅ |
| 50% IDK + 2 lucky Advanced | `[3,3,3,1,0,0]` | `50.00%` | `66.67%` | **`low`** | **`True`** | **`Intermediate`** | **Bug:** low-conf cap only downgrades `Advanced→Intermediate`, not `Intermediate→Basic`! |
| Beginner only right (2/6) | `[0,0,1,1,1,1]` | `16.67%` | `33.33%` | `moderate` | `False` | `None` | Strictly harsher than contradictory profile below! |
| Advanced only right (2/6) | `[1,1,1,1,0,0]` | `50.00%` | `33.33%` | **`low`** | **`True`** | **`Intermediate`** | **Bug:** misses ALL beginner items yet skips Beginner! |
| Solid Intermediate | `[0,0,0,0,1,1]` | `50.00%` | `66.67%` | `moderate` | `False` | `Intermediate` | Reasonable ✅ |
| Perfect Advanced (6/6) | `[0,0,0,0,0,0]` | `100.00%` | `100.00%` | `moderate` | `False` | `Advanced` | Minor: `total<8` caps 6/6 confidence at `moderate`. |

**Other Verified Adaptive Flaws:**
- `EvaluateTopicQuizView` cross-lesson & replay bypass (`IND-02`).
- `ModuleProgress.updated_at` crash unlocking locked Module 2 (`IND-03`).
- `EvaluateRemediationPracticeView` retry lock (`resolved` while `mastery_score=0.00%`, `IND-08`).
- `recompute_mastery_from_evidence` `prev_state` impurity flipping `needs_reinforcement → mastered` (`IND-09`).
- `UpdateSyllabusPreferencesView` allows reversing modules `[1, 0]` & leaves stale `ai_system_prompt` (`PQA-13`).
- `StudyHeartbeatView` allows forging `50` minutes in `<0.1s` (`IND-07`).
- Multi-turn Socratic Turn 1 still gives away the answer (*"overshoot the minimum and cause the loss to oscillate or diverge"*).
- Rules remain transparent **heuristics**, NOT empirically/IRT-calibrated.

---

## 12. Multimedia Evaluation (Direct Video Watching & Audio Listening)

### Educational Videos Watched End-to-End (Frames + Audio)

| Video | Duration | Theme | What Works Well | **Verified Defects Seen / Heard** |
| --- | :-: | --- | --- | --- |
| `math_bayes.mp4` | `57.54s` | `academic_midnight` | Huge leap from baseline grey circles; cohesive dark theme; crisp KaTeX display & inline math; clear voice & pacing. | **Scene 2 analogy mismatch** (on-screen *detective/fingerprint* vs spoken *medical test*); zero numerical worked example; static PNG frames (no real animation); `Prior`/`Posterior`/`Likelihood`/`Evidence` boxes lack definitions. |
| `ml_gradient_descent.mp4` | `59.50s` | `academic_midnight` | Clean KaTeX derivation (`J(w)=w^2`, `dJ/dw=2w`, update rule); crisp Matplotlib parabola (`180 DPI`, not `300 DPI`). | **Scene 2 analogy mismatch** (on-screen *bowl-shaped valley* vs spoken *foggy mountain*); **Scene 4 variable mismatch** (plot/narration say `f(x)=x²`, axes say `J(w)`/`w`); ends abruptly with **no summary scene** and zero GD step animation. |
| `bio_crispr.mp4` | `66.80s` | `clean_slate` | Readable light theme; clear 4-step SVG process flow with active border highlight; clear pronunciation of CRISPR-Cas9/PAM/NHEJ/HDR. | **Scene 2 analogy mismatch** (on-screen *molecular GPS/scissors* vs spoken *word processor find/delete/replace*); Cas9 simplified inaccurately as *"delete or replace tool"* (cellular repair does that, Cas9 only cuts); generic card boxes rather than DNA helix diagram. |
| `prog_decorators` *(keyframes only)* | — | `academic_midnight` | `video_prog_decorators_s3_code_walkthrough.png` looks genuinely sharp: Pygments highlighting, line spotlight on lines 5–7, crisp output panel. | **Narrated MP4 NOT generated** — blocked by free-tier Gemini TTS daily `429`. |

**Cross-cutting verdict:** The engine **HAS** genuinely overcome the repetitive two-column grey-circle slide template (real visual variety across KaTeX, Pygments, Matplotlib, and SVG flow!). However, **`57–67s` static-slide narrated micro-videos with 3/3 Scene 2 visual/audio mismatches are NOT yet proof of polished long-form (3–6 min) educational video quality.** Additionally, the frontend doesn't use `/api/media/jobs/`, `poster` is blank/black at `0:00`, resume `useEffect` misses `[media.url]`, and `useAuthenticatedMediaUrl` buffers entire MP4s into RAM.

### Podcasts Listened End-to-End

| Audio File | Duration | Audio Quality & Pedagogy | Status |
| --- | :-: | --- | --- |
| `podcast_bayes_theorem_clean.mp3` | `53.68s` | **Natural, crisp 2-voice dialogue** (`Dr. Maya` / `Alex`), **zero meta-prefix leak**, accurate math (`10` sick → `9` TP, `990` healthy → `89` FP, `9/98 ≈ 9.2%`). | Too short (6 turns / 129 words — micro-briefing, not a full podcast). |
| `podcast_bayes_theorem.mp3` | `~175s` | Substantive 10,000-person walkthrough + reflection question. | **Unusable:** leaks `"Read clearly as an educator."` / `"Red clearly..."` verbatim before almost every turn. |
| `detailed_discussion` (`5.1m`, `765w`, 5 chapters) | — | Script JSON (`results_podcast_script_depth.json`) is well-structured and reviewed `approved`. | **Not synthesized** — blocked on daily free-tier TTS `429`. **All 4 `format_mode`s are unexposed in UI and dropped by `tasks.py`.** |

---

## 13. Coding Laboratory Evaluation

Distinguishing the **three distinct layers**:
1. **Oracle-based expected-output verification (`26` oracles):** Verified strong baseline (`26/26` mutants caught in `eval_coding_mutants.py`), plus `12/12` historical live problems marked `oracle_verified`. **Caveats (`IND-11`):** `std_dev` hardcodes population (`n`), `matrix_trace` accepts non-square matrices, `ols_slope` returns `0` for vertical lines, `outputs_match('yes','true')` is asymmetric, non-oracle problems stay `static_checked` (`is_verified=False`), and `validate_python_ast_contract` misses `io.open`, `codecs.open`, `runpy`.
2. **Browser-based practice execution (Pyodide `v0.27.5` Web Worker):** Functional, cleanly labeled **`Browser Practice (Unauthoritative)`**, zero mastery credit. **Security/UX caveats:** `delete self.fetch` bypasses network lockdown (`IND-05`), cold CDN load (`jsDelivr`) has **no SRI** and a `12s` timeout that can kill slow downloads.
3. **Authoritative isolated server-side grading (Docker):** **NOT verified & DISABLED (`CODE_RUNNER_ENABLED=false`, HTTP `503`/`409`)**. Docker daemon stopped locally. Code review caught `0o700` `tmpdir` permission trap on Linux UID `65534`, sequential cold container spawns per test case, and exact-string equality missing float tolerance (`IND-10`).

---

## 14. Infrastructure Verification

| Component | Verified Status | Evidence / Exact Blocker |
| --- | --- | --- |
| **MySQL 8.0.43 clean schema / migrations / persistence** | **Verified** | `MySQL80` Running, `49` tables, `159` constraints, `makemigrations --check` clean, `62/62` tests pass on `test_ai_learning_platform`. Live Settings bio persisted across browser reload. |
| **Seed idempotency** | **Previously verified (not re-mutated)** | Existing DB holds exact `47` courses (`9` parent domains), `30` concepts, `27` edges. |
| **Redis connectivity & real Celery worker** | **Blocked / Unverified** | `redis-cli` / broker absent locally. Eager mode/local threads are NOT proof of Redis/Celery async queueing. |
| **Job reaper / cancellation / stale recovery** | **Partially verified** | `reap_stale_multimedia_jobs` tested in MySQL suite (`[APPLIED] matched=1 reaped=1`). Podcast `tasks.py` ignores `cancel_requested`; frontend has no cancel UI. |
| **Docker image build & Docker Compose** | **Blocked + Broken config** | `com.docker.service` Stopped. Static audit confirmed `requirements.txt` misses `matplotlib`/`pygments`, Dockerfile lacks Chromium + KaTeX, and Compose runs `prod.py` SSL redirect behind HTTP `nginx.conf`. |
| **Isolated Docker code execution** | **Blocked / Disabled** | Intentionally disabled (`CODE_RUNNER_ENABLED=false`). |
| **HTTP Range `206` streaming & media auth** | **Backend verified / Frontend bypassed** | Backend unit tests verify `206`/`416`; browser `useAuthenticatedMediaUrl` downloads full Blob into RAM instead of Range streaming. |
| **SMTP email delivery** | **Unconfigured** | `EMAIL_BACKEND = console.EmailBackend`. |
| **Shared cache / multi-worker throttles** | **Unconfigured** | `CACHES = LocMemCache`. |

---

## 15. Automated and Manual Test Results

| Check | Exact Result | Notes |
| --- | --- | --- |
| Backend `ruff check api server` | **PASS** (`0` errors) | — |
| Backend `bandit -r api server -x api/migrations -ll -q` | **PASS** (`0` Med/High) | Benign `# nosec B108` parser warnings |
| Backend `pip-audit -r requirements.txt` | **1 Advisory** | `pillow==13.0.0` (`CVE-2026-137940`, unreachable `ImageMath`) |
| Backend `makemigrations --check --dry-run` / `manage.py check` | **PASS** (`0` issues) | `0 silenced` |
| Backend `spectacular --validate` | **23 unique warnings / 50 unique errors** | `98` paths, `131` ops, `62` schemas |
| Backend MySQL 8.0.43 full suite (`api.tests`) | **PASS (`62/62`, `93.653s`)** | Heavy mocking in `test_ai_and_rag` (18), `test_phase_a` (20), `test_phase_b` (21) |
| Frontend `tsc --noEmit` / `eslint src` | **PASS** (`0` errors / `0` warnings) | — |
| Frontend `vitest run` | **PASS (`12/12` files, `29/29` tests, `6.66s`)** | — |
| Frontend `vite build` | **PASS (`10.89s`)** | `376.06 kB` entry; `620.56 kB` lazy `InteractiveGuidePanel` |
| Frontend `npm audit --json` | **3 Advisories (`0 crit, 2 high, 1 mod, 0 low`)** | `dompurify`, `monaco-editor`, `tar` (dev-only) |
| Independent 10 probes (`audit_independent_probes.py`) | **10/10 bugs/gaps reproduced** | Isolated SQLite `:memory:` |
| Chromium Web Worker bypass (`audit_worker_bypass.py`) | **Bypass confirmed** | `delete self.fetch` restores native `fetch` |
| Fresh Playwright browser audit (`audit_browser_fresh.py`) | **Mostly PASS** | 5/5 redirects, `0/14` overflows, `schema` RBAC `401/403/200`, Settings persisted, `podcast_exposes_4_formats=false`, `11` noisy reload `401`s, `staff_admin_loaded=false` at `1.5s` settle |
| Secret scan (`HEAD` 259 text files + `notebooks/`) | **`0` hits** | History commit `6e81f5e` **still contains MongoDB creds** |
| `gitleaks` / `semgrep` | **Not installed locally** | Disclosed limitation |

---

## 16. Performance and Observability Measurements

*Environment: Local Windows host, Python 3.11.9, Node v24.11.0, MySQL 8.0.43, Gemini Free Tier.*

- **Frontend Bundle (Fresh `vite build`):**
  - `routes.tsx` `lazy()` count: **`0` (Phase C `8e3027c`) → `17` (Phase D `HEAD`)**.
  - Initial entry chunk `index-DOHmjbxY.js`: **`376.06 kB`** (`367.25 KiB`, gzip **`121.89 kB`**) — **−74.07%** vs reported `1,450.09 kB`!
  - Total JS across 65 chunks: **`1,477.77 kB`** (`1,443.1 KiB`); largest lazy chunk `InteractiveGuidePanel-BDaGO4bR.js` = **`620.56 kB`** (gzip `184.88 kB`).
- **Browser Timings (`audit_browser_fresh.py`):** `/dashboard` unauth redirect `957ms`; login → `/dashboard` `1,168ms`.
- **RAG Latency (`audit_rag_harder.py`, 27 chunks):**
  - Corpus indexing (12 lessons → 27 chunks via `gemini-embedding-001`): **`19.84s`**.
  - In-memory ranking: `dense_only` `57.2ms`, `lexical_only` **`8.9ms`**, `hybrid` `78.4ms`, `hybrid + boost` `62.3ms`.
  - End-to-end `answer_with_rag()`: **`2,502ms – 8,238ms`** (dominated by Gemini HTTP calls + occasional `503` retries).
- **Observability:** Real provider `usage_metadata` captured cleanly (`107/109` Flash-Lite rows non-estimated, `1` TTS non-estimated, `1` embedding estimated). USD figures explicitly disclaimer-labeled as **reference list-price estimates, NOT billed spend**. `/api/health/ready/` accurately surfaces **`prompt_version_drift: true`** (`2.0.0` in local `server/.env` vs expected `3.0.0`).
- **Gaps:** `embed_query()` calls omitted from `TokenUsage`; `AdminStatsView` ignores date/user filters on telemetry sub-panels; no memory/CPU load test or concurrent Gunicorn benchmark executed; **no actual billed cloud cost data available**.

---

## 17. Git and Repository Assessment

- **Branching & Commits:** Clean feature branching (`refactor/platform-modernization` → `audit/product-quality-evaluation` → `feature/educational-integrity` → `feature/adaptive-learning-engine` → `feature/flagship-multimedia-coding` → `feature/final-phase-d-polish` → `audit/independent-final-verification`). **`38 / 38` commits** from `main..HEAD` follow **Conventional Commits** (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `ci:`, `refactor:`). Zero fabricated timestamps or empty commits.
- **Tracked Files / `.gitignore`:** `323` tracked files; `server/.env`, `frontend/.env.local`, `server/db.sqlite3`, `frontend/dist/`, and `server/media/eval_phase_c/*.mp4` are properly git-ignored.
- **Defects:**
  - **History secret (`6e81f5e`)** still reachable from `HEAD` (`frontend/.env.local` in 3 commits, Supabase key in 3 `.env.template` commits).
  - **No `LICENSE` file** in repository root.
  - **`ci.yml` triggers only on `[main, refactor/*]`** — remote GitHub Actions CI has **never run** on Phases A–D branches.
  - **`server/requirements.txt` incomplete** (`matplotlib`, `pygments` missing; `edge-tts` dead).
  - **Dead leftover code:** `server/api/services/video_generator.py` (`339` LOC), `VIDEO_BLUEPRINT_PROMPT`, `refine_roadmap()`, unused `motion` npm package, `notebooks/AWS.py` (0 bytes).
  - **README inaccuracies:** `.env.example` vs `.env.template`; `300-DPI` vs `180-DPI`; overstates Docker/video/podcast readiness vs actual wiring.

---

## 18. Independent Scoring and Exact Calculations

### Technical Readiness (Original 7-Domain Weights — Exact Match to `technical_audit.md`)

| Domain | Weight | Baseline | Phase D Reported | **Independent** | Weighted |
| --- | ---: | ---: | ---: | ---: | ---: |
| Security & Access Control | 25% | 15 | — | **62** | 15.50 |
| Code Quality & Functional Correctness | 20% | 30 | — | **56** | 11.20 |
| Architecture & Maintainability | 15% | 38 | — | **61** | 9.15 |
| Performance & Reliability | 10% | 35 | — | **58** | 5.80 |
| Testing & QA | 10% | 20 | — | **68** | 6.80 |
| Deployment & Ops Readiness | 10% | 18 | — | **38** | 3.80 |
| AI/ML Engineering & Safety | 10% | 28 | — | **71** | 7.10 |
| **Exact Total** | **100%** | **25.55 → 26** | **84 / 100** | **`59.35 → 59 / 100`** | **59.35** |

*Why −24.65 below reported `84/100`:* Multi-tenant IDOR/remediation leak (`IND-01`), quiz replay bypass (`IND-02`), `ModuleProgress.updated_at` crash (`IND-03`), broken Docker/requirements build (`IND-04`), Pyodide `delete self.fetch` bypass (`IND-05`), unwired `/api/media/jobs/` + dropped `format_mode` (`IND-06`), `LocMemCache`, unrotated `6e81f5e` in Git history, unrun remote CI, and offline Redis/Docker.

### Product Quality (Original 10-Dim Rubric & Category Weights)

| Category | Weight | Baseline | Phase D Reported | **Independent** | Weighted |
| --- | ---: | ---: | ---: | ---: | ---: |
| Core Learning Loop (`#4,#5,#6,#8,#9`) | 35% | 57.20 | 72.80 | **63.20** | 22.12 |
| Grounded RAG Tutor (`#7`) | 15% | 75.00 | 84.00 | **75.00** | 11.25 |
| Multimedia — Video & Podcast (`#11,#12`) | 15% | 34.50 | 77.50 | **62.50** | 9.38 |
| Coding Laboratory (`#10`) | 10% | 39.00 | 78.00 | **67.00** | 6.70 |
| Platform UX, Mobile, Catalog & Progress (`#1,#2,#3,#15,#18`) | 15% | 58.82 | 74.61 | **67.09** | 10.06 |
| Secondary Tools (`#13,#14,#16`; `#17` removed) | 10% | 49.30 | 78.15 | **69.44** | 6.94 |
| **Exact Total (excl. removed `#17`)** | **100%** | **54.10** | **76.51** | **`66.45 → 66 / 100`** | **66.45** |

*Comparable denominator sensitivities:* keeping `#17` at baseline `23.8` yields **`65.31 / 100`**; scoring `#17` as `0` yields **`64.72 / 100`**.

---

## 19. AI Engineer Portfolio Suitability Assessment

**Honest Hiring-Manager Verdict:** Even with the defects uncovered here, LearnPath **genuinely stands out** as an internship-level AI Engineering portfolio project — **far stronger than a thin ChatGPT wrapper**.

- **Strongest Genuine Differentiators:**
  1. End-to-end LangChain + Gemini RAG backed by MySQL with real embedding retrieval, citations, abstention, misleading-premise correction, and conflict resolution (proven empirically on our 27-chunk multi-chunk eval!).
  2. Real provider `usage_metadata` observability (`TokenUsage` + `p50`/`p95` + error/retry + clearly labeled cost estimates + `prompt_version_drift`).
  3. Deterministic 26-oracle mutant-tested coding verification catching LLM math hallucinations (not blindly trusting LLM-generated expected outputs!).
  4. Honest engineering taste: normalized concept DAG + immutable `MasteryEvidence` ledger, offline KaTeX/Pygments/Matplotlib video engine, centralized cached Gemini TTS.
  5. Meaningful LangChain usage (`ChatPromptTemplate`, LCEL structured outputs, `UsageTrackingCallbackHandler`, `RecursiveCharacterTextSplitter`, `GoogleGenerativeAIEmbeddings`) — **not** gratuitous bloat. *(Though removing the unused `edge-tts`/`video_generator.py` and wiring `media/jobs` will sharpen the signal further.)*
- **Features Interviewers Will Immediately Challenge:**
  - *"How do you isolate user A's generated lessons/remediation/RAG chunks from user B on the same course?"* (Currently broken — `IND-01`!)
  - *"Why did `hybrid` slightly underperform `dense_only` on your own ablation?"*
  - *"How does your Pyodide worker prevent `delete self.fetch`?"* (Currently bypassable — `IND-05`!)
  - *"How does Celery recover if Redis dies?"* (Unverified!)
  - *"Are your 60s videos & 54s podcast really production media, and why didn't the UI call `/api/media/jobs/`?"*
- **Claims SAFE to Put on a Resume Right Now:** Built full-stack Django/MySQL/React adaptive learning platform; implemented LangChain + Gemini RAG with SQL filtering, citations & eval harness; built real `usage_metadata` latency/token observability; implemented 26 deterministic math/algorithm coding oracles with mutant tests; integrated Pyodide WebAssembly practice runner & audio-first Chromium/KaTeX/Pygments/Matplotlib/FFmpeg video prototype + Gemini TTS podcasts; reduced initial Vite entry chunk by `74%` via route code-splitting; `62` MySQL tests + `29` Vitest tests passing.
- **Claims NOT to Make Until Fixed/Verified:** Do **not** claim "production-ready", "enterprise multi-tenant isolation", "Docker-sandboxed code grading verified", "Redis/Celery production queue verified", "hybrid RAG outperforms dense", "300-DPI plots", "4–6 minute narrated videos/podcasts synthesized", or "100% secure browser Python sandbox".

---

## 20. Prioritized Corrective-Action Roadmap

1. **P0/P1 Security & Correctness (Before Beta or Public Push):** Fix `IND-01` (scope `Module`/`Lesson`/`Resource`/`DocumentChunk` to `enrollment`/`owner`), `IND-02` (quiz `lesson`+`question_type`+replay check), `IND-03` (`ModuleProgress.updated_at`), and owner `SEC-01` credential rotation + `git-filter-repo`.
2. **P1 Deploy & Packaging Fixes:** Fix `IND-04` (`matplotlib` & `pygments` in `requirements.txt`, Dockerfile Chromium + KaTeX, Compose HTTP/TLS alignment, `ci.yml` branch triggers).
3. **P2 Wiring & Hardening:** Fix `IND-05` (prototype-locked worker + CSP + SRI/self-host), `IND-06` (wire UI to `/api/media/jobs/`, `format_mode`, `cancel_cb`, `POST`-only throttle, Redis probe on `CoursePlanningView`), `IND-07` (wall-clock heartbeat cap), `IND-08` (remediation retry key + `400` int validation), `IND-09` (pure mastery recompute + safe LaTeX escape regex), `IND-10` (Docker Linux perms + float tolerance), `IND-11` (oracle/AST edge cases), and `CACHES` = Redis + quota reservation + blacklist fail-closed + `needs_review` UI badge.
4. **P3 Product, Media & Repo Polish:** Fix Scene 2 visual/audio analogy alignment & variable consistency in video prompt + validator; generate 3–5 min narrated MP4s & 5.1m podcast on reset/billed TTS quota; add video poster + fix player resume `useEffect`; expose `format_mode` selector; fix `LoginPage` a11y + `index.html` title + `AdminDashboardPage` missing filters + Mind Map Bezier curve; remove dead `video_generator.py`/`edge-tts`/`motion`/`refine_roadmap`; add `LICENSE`; fix README `.env.template`/`180-DPI` inaccuracies; add `@extend_schema` annotations to `APIView`s.

---

## 21. Outstanding Owner Actions

1. Rotate compromised MongoDB Atlas password from commit `6e81f5e` and decide on `git-filter-repo` history rewrite (incl. `frontend/.env.local` & Supabase `.env.template` commits).
2. Approve or decline `manage.py reconcile_legacy_completions --apply` for historical `enrollment_id=2, lesson_id=7` (`is_completed=True, best_quiz_score=None`).
3. Align local `server/.env` `AI_PROMPT_VERSION=2.0.0` → `3.0.0` (if desired) to clear `prompt_version_drift`.
4. Provide/start Docker Desktop & Redis environment to verify Compose, Celery workers, and isolated Docker code execution.
5. Decide on billed Gemini TTS tier or wait for daily quota reset to synthesize `prog_decorators` and the `5.1`-min Bayes podcast.
6. Configure production SMTP credentials, exact domain `ALLOWED_HOSTS`/`CORS_ALLOWED_ORIGINS`, TLS termination, and S3/R2 object storage.
7. Choose and add an open-source or proprietary `LICENSE` file.

---

## 22. Unverified Claims and Audit Limitations

- Live **Redis 7 + Celery worker** execution, retries, and crash recovery (absent locally).
- Live **Docker Compose** build/startup and **Docker isolated code-runner** execution (`com.docker.service` stopped).
- Narrated `prog_decorators` MP4 and `5.1`-min `detailed_discussion` Bayes podcast audio synthesis (free-tier Gemini TTS daily `429`).
- **Remote GitHub Actions CI**, `gitleaks`, and `semgrep` scans (not pushed / binaries absent locally).
- **Production TLS, SMTP, multi-worker Gunicorn load test, and billed cloud cost**.
- Large-scale (`10k–100k+` chunk) noisy textbook RAG benchmarking.
- Full fresh Playwright walkthrough of live Gemini course-creation/lesson-generation/quiz-pass UI flow (verified via existing screenshots + direct live RAG/API/SQLite probes; fresh browser script checked redirects, catalog, settings, podcast, RBAC, schema, and 14 responsive viewports; `staff_admin_loaded` timed out/unmatched at `1.5s` settle after hard reload).

---

## 23. Final Readiness Verdict

| Environment / Goal | Verdict | Rationale |
| --- | --- | --- |
| **Local demonstration** | **Ready with limitations** | Runs smoothly on local MySQL 8.0.43 + Gemini + Vite with crisp UI, KaTeX, working RAG, Pyodide, and pre-rendered demo videos/audio — avoid unlocking a pre-locked Module 2 live (`IND-03`) or claiming Redis/Docker/long-form media. |
| **AI Engineer portfolio presentation** | **Ready with limitations** | Strong, genuine full-stack AI engineering depth (LangChain RAG, real telemetry, 26 oracles, Chromium/KaTeX/Matplotlib video, Gemini TTS). Disclose limitations honestly; do not overclaim unverified/unwired pieces. |
| **Public repository publishing** | **Not ready** | Blocked by **`SEC-01`/`SEC-12`** (live Git history contains MongoDB Atlas credentials in `6e81f5e` + `.env.local`/Supabase commits), missing `LICENSE`, and incomplete `requirements.txt`. |
| **Private beta usage** | **Not ready** | Blocked by **`IND-01`** (cross-user notes/remediation leak), **`IND-02`** (quiz replay/cross-lesson bypass), **`IND-03`** (Module 2 unlock HTTP `500`), **`IND-05`** (`delete self.fetch` bypass), and **`IND-04`** (broken Docker build). |
| **Production deployment** | **Not ready** | Blocked by all private-beta blockers plus unverified Redis/Celery, Docker sandbox, SMTP, TLS/Nginx mismatch, `LocMemCache`, unrun remote CI, and missing object-storage streaming. |

---

## 24. Exact Reproduction Commands and Evidence Paths

Supporting sanitized scripts & machine-readable evidence committed under `scripts/independent_audit/`:
- [audit_secrets.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_secrets.py) — redacted HEAD secret scanner
- [audit_static.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_static.py) — missing `requirements.txt` imports, unused npm deps, `prod.py` fail-fast check
- [audit_independent_probes.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_independent_probes.py) — 10 isolated SQLite `:memory:` bug/security/adaptive probes
- [audit_mysql_readonly.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_mysql_readonly.py) — read-only live MySQL 8.0.43 & settings inspection
- [audit_worker_bypass.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_worker_bypass.py) — Chromium Web Worker `delete self.fetch` bypass proof
- [audit_rag_harder.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_rag_harder.py) & [results_independent_rag.json](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/results_independent_rag.json) — 27-chunk multi-chunk ablation + 6 live LLM probes
- [audit_browser_fresh.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_browser_fresh.py) & [results_browser_independent.json](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/results_browser_independent.json) — fresh Playwright browser audit
- [audit_repo_metrics.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_repo_metrics.py) — Conventional Commits, license, hygiene, LOC
- [audit_scoring.py](file:///d:/AI-powered-Learning-platform/scripts/independent_audit/audit_scoring.py) — exact weighted Technical (`59.35`) & Product (`66.45`) score calculations

```bash
# Static, security & dependency checks
cd server
py -3.11 -m ruff check api server
py -3.11 -m bandit -r api server -x api/migrations -ll -q
py -3.11 -m pip_audit -r requirements.txt
$env:TEST_USE_MYSQL='true'; py -3.11 manage.py makemigrations --check --dry-run && py -3.11 manage.py check
$env:TEST_USE_MYSQL='true'; py -3.11 manage.py test api.tests --noinput

# Frontend checks
cd ../frontend
npm run typecheck && npm run lint && npm test && npm run build
npm audit --json

# Independent audit scripts (from repo root)
py -3.11 scripts/independent_audit/audit_secrets.py
py -3.11 scripts/independent_audit/audit_static.py
py -3.11 scripts/independent_audit/audit_independent_probes.py
py -3.11 scripts/independent_audit/audit_mysql_readonly.py
py -3.11 scripts/independent_audit/audit_worker_bypass.py
py -3.11 scripts/independent_audit/audit_repo_metrics.py
py -3.11 scripts/independent_audit/audit_scoring.py
```

---

## 25. Audit Branch and Commit History

- **Branch:** `audit/independent-final-verification` (local only — NOT pushed, NOT merged into `main`)
- **Base Commit:** `a6147864a027af6e68ce22baf987b70dc7706d6a` (`feature/final-phase-d-polish`)
- **Local Audit Commits:**
  1. `test(audit): add independent verification probes, RAG benchmark, and browser evidence` (`scripts/independent_audit/*`)
  2. `docs(audit): add comprehensive independent final audit report` (`docs/INDEPENDENT_FINAL_AUDIT.md`)

**Independent final audit complete. Stopped for owner review — no remediation or deployment performed.**
