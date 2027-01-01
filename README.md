# LearnPath — AI-Powered Learning Platform

LearnPath is a full-stack, personalized learning platform built with **Django 5.2 / DRF**, **MySQL 8.x**, **Celery + Redis**, **LangChain + Google Gemini**, and **React 18 / TypeScript / Vite**. It replaces static, one-size-fits-all curricula with diagnostic knowledge assessments, personalized syllabi, lesson note generation, interactive scripts, grounded RAG tutoring with citations, quizzes with deterministic server-side grading, remediation notes, mind maps, coding labs, and optional podcast/video generation.

> **Engineering Note:** This repository underwent a security, database, AI-orchestration, and architecture modernization (plus Phase 2 local integration verification) on branch `refactor/platform-modernization`. Deployment is currently **on hold**. See [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) for the complete 41-finding tracker, live local verification evidence, scanner outputs, and honest release-readiness status (**80 / 100 — `READY FOR LOCAL DEMONSTRATION`**).

---

## Key Capabilities

- **Adaptive Course Planning & Onboarding:** Splits broad topics into structured, non-overlapping sub-topics via Celery background tasks (`POST /api/courses/plan/`).
- **Server-Authoritative Diagnostic Pre-Assessment:** Generates level-calibrated questions stored inside `DiagnosticSession` records. Correct answers are never sent to the client or trusted from client payloads.
- **Personalized Roadmaps & Syllabi:** Adapts module depth, descriptions, and pacing to the learner's diagnosed level and preferred study style (`real_world`, `theory_depth`, `project_based`, or `custom`).
- **Grounded RAG AI Tutor:** Chunks authoritative lesson content with LangChain `RecursiveCharacterTextSplitter`, embeds it with `GoogleGenerativeAIEmbeddings` (`gemini-embedding-001`, 3072-dim), persists vectors in MySQL `DocumentChunk` rows with SHA-256 deduplication, applies SQL-level enrollment access filtering before cosine ranking, and returns answers with source citations.
- **Fail-Closed AI Content Review:** Multi-stage generate → review → feedback-guided retry workflows (`approved` / `needs_review`) bounded by configurable retry limits.
- **Deterministic Assessments & Remediation:** Objective quizzes are graded exclusively on the backend against persisted `Question` records; missed concepts feed targeted remediation note generation.
- **Observability & Quotas:** LangChain callbacks record real provider-reported `usage_metadata` token counts, model/provider attribution, latency, retries, and errors in `TokenUsage`, alongside InnoDB row-locked per-user daily token quotas.
- **Multimedia & Interactive Studio:** Playwright + FFmpeg slide-video rendering (HTML-escaped with CSP and SSRF guards), FFmpeg audio concatenation, mind maps, and dynamic learning scripts. *(Note: `edge-tts==7.2.8` currently receives HTTP `403` from Microsoft ReadAloud — see Known Limitations.)*
- **Hardened Coding Lab (Disabled by Default):** AI coding problem generation with sample/hidden test cases works live (`is_verified=False` until executed in a sandbox); arbitrary code execution is **disabled by default** (`CODE_RUNNER_ENABLED=false`, returning HTTP `503`) until an isolated Docker/gVisor runner is enabled and verified.

---

## Application Screenshots

Captured live from headless Chromium against local React + Vite (`/api` proxy) + Django + MySQL 8.0.43 + Google Gemini (`gemini-3.5-flash-lite` / `gemini-embedding-001`):

| Dashboard & Popular Courses | Personalized Course Overview |
| :---: | :---: |
| ![Learner Dashboard](assets/screenshots/dashboard.png) | ![Personalized Linear Regression Course](assets/screenshots/course_overview.png) |

| Grounded RAG AI Tutor (with Citation Chip) | Deterministic Quiz Grading & Remediation |
| :---: | :---: |
| ![RAG Chat with Citation](assets/screenshots/topic_rag_chat.png) | ![Quiz Result and Weak Area Remediation](assets/screenshots/quiz_result.png) |

| Coding Lab (Disabled Sandbox `503` UX) | Admin Dashboard (Real Gemini Telemetry) |
| :---: | :---: |
| ![Coding Lab Disabled Sandbox](assets/screenshots/coding_lab_disabled.png) | ![Admin Dashboard Token Telemetry](assets/screenshots/admin_dashboard.png) |

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend API** | Python 3.11, Django `5.2.20`, Django REST Framework `3.18.3`, SimpleJWT `5.5.1` (in-memory access + `HttpOnly` rotating refresh cookie + CSRF origin checks), Gunicorn |
| **Database** | MySQL 8.x (`django.db.backends.mysql`, `mysqlclient==2.2.8`, `utf8mb4` / `utf8mb4_unicode_ci`, `BigAutoField` PKs + UUID PKs on async tasks/submissions) |
| **Async Workers** | Celery `5.6.2` + Redis `7.4.0` client (durable task status, ownership scoping, timeouts, retries) |
| **AI Orchestration** | LangChain (`langchain==1.7.1`, `langchain-core==1.9.8`, `langchain-text-splitters==1.2.0`, `langchain-google-genai==4.2.1`), Google Gemini (`google-genai==1.66.0`), Pydantic v2 (`2.12.5`), NumPy (`2.4.4`) cosine retrieval |
| **Frontend** | React 18, TypeScript 5.8, Vite 6.4.6 (with same-origin `/api` dev proxy), Redux Toolkit, React Router 7, Tailwind CSS 4, Monaco Editor, Vitest + React Testing Library, ESLint 9 |
| **Media Pipeline** | Playwright (Chromium), Pillow `13.0.0` (with `MAX_IMAGE_PIXELS` cap), FFmpeg / FFprobe, Edge-TTS *(external `403` blocked — see Limitations)* |
| **CI & Deployment** | Docker Compose (`mysql:8.0`, `redis:7-alpine`, Gunicorn, Celery worker, `nginx:1.27-alpine`), GitHub Actions, Dependabot *(deployment on hold)* |

---

## System Architecture

```mermaid
flowchart LR
    Browser["React 18 + Vite SPA<br/>(In-memory JWT + HttpOnly Cookie)"]
    Proxy["Vite /api Proxy (dev)<br/>or Nginx Reverse Proxy (prod)"]
    API["Django 5.2 + DRF API<br/>RBAC, CSRF Origin, Throttles, JSON Logs"]
    MySQL[("MySQL 8.x<br/>Relational Schema + DocumentChunk")]
    Redis[("Redis 7<br/>Celery Broker & Cache")]
    Worker["Celery Worker<br/>Video, Course Plan, RAG Index"]
    Gemini["Google Gemini API<br/>(via LangChain)"]
    Media["Protected Media Store<br/>(/api/media/..., Ownership Authz)"]

    Browser -->|Same-Origin /api| Proxy
    Proxy --> API
    API --> MySQL
    API --> Redis
    API -->|LCEL Chains & Callbacks| Gemini
    API --> Media
    Redis --> Worker
    Worker --> MySQL
    Worker --> Gemini
    Worker --> Media
```

---

## LangChain + Google Gemini + RAG Pipeline

All AI features live inside `server/api/services/ai/` behind a single centralized orchestration layer:

- `config.py` — Environment-driven model IDs (`GEMINI_MODEL`, `GEMINI_CODING_MODEL`, `GEMINI_REVIEW_MODEL`, `GEMINI_EMBEDDING_MODEL`), timeouts, retry limits, and daily token quota.
- `client.py` — `ChatGoogleGenerativeAI` and `GoogleGenerativeAIEmbeddings` factories, bounded exponential backoff retries, InnoDB row-locked per-user daily quota enforcement, and deterministic test-injection hooks (`set_test_llm`, `set_test_embeddings`).
- `prompts.py` — Versioned (`2.0.0`) `ChatPromptTemplate` library with XML delimiter isolation (`<untrusted_input>`, `<lesson_context>`, `<retrieved_sources>`, `<review_candidate>`) against prompt injection.
- `schemas.py` — Pydantic v2 structured-output schemas using post-decode `@model_validator` bounds (avoiding Gemini FSM schema-complexity `400` errors), answer-index-preserving option normalization for diagnostic MCQs, and slide-layout normalization.
- `workflows.py` — Fail-closed `run_validated_workflow()` loop (generate → structured QA review → feedback-guided retry → `approved` or `needs_review`).
- `callbacks.py` — `UsageTrackingCallbackHandler` capturing real `AIMessage.usage_metadata` token counts, latency, retries, and errors into MySQL `TokenUsage`.
- `rag.py` — MySQL-backed retrieval-augmented generation with incremental SHA-256 chunk deduplication and SQL course/lesson access filtering.
- `eval.py` — Offline evaluation harness computing `Recall@K`, `MRR`, and lexical grounding overlap (`python manage.py eval_ai`).

```mermaid
flowchart TD
    Ingest["Authoritative Lesson Content (MySQL)"] --> Split["RecursiveCharacterTextSplitter<br/>(700 chars / 120 overlap)"]
    Split --> Hash["SHA-256 Dedup Check"]
    Hash -->|Changed/New| Embed["GoogleGenerativeAIEmbeddings<br/>(gemini-embedding-001, 3072-dim)"]
    Embed --> Store[("MySQL DocumentChunk<br/>(course_id, lesson_id, embedding JSON)")]

    Query["Learner Question + enrollment_id"] --> Quota["Row-Locked Daily Token Quota Check"]
    Quota --> Scope["SQL Access Filter<br/>(enrolled course_id / lesson_id)"]
    Store --> Scope
    Scope --> Rank["NumPy Vectorized Cosine Ranking<br/>(top_k=4, min_sim=0.15)"]
    Rank --> Prompt["RAG_TUTOR_PROMPT (XML-delimited)"]
    Prompt --> LLM["ChatGoogleGenerativeAI<br/>with_structured_output(GroundedAnswerOutput)"]
    LLM --> CB["UsageTrackingCallbackHandler<br/>(Real token usage + latency -> TokenUsage)"]
    LLM --> Resp["Answer + Verified Source Citations"]
```

---

## Database Architecture

LearnPath uses **MySQL 8.x** (`utf8mb4` / `utf8mb4_unicode_ci`) with Django's standard auth, permissions, contenttypes, and `token_blacklist` apps restored (verified locally on **MySQL 8.0.43** with **39 tables** and **35 constraints**):

- **Primary Keys:** `BigAutoField` integer PKs across domain tables (`User`, `Course`, `Module`, `Lesson`, `Enrollment`, `Question`, `QuizAttempt`, `Resource`, `DiagnosticSession`, `DocumentChunk`, `PasswordResetToken`, `TokenUsage`, etc.) and UUID PKs preserved on async/execution entities (`VideoTask`, `CoursePlanningTask`, `CodeSubmission`, `CodeExecutionTask`).
- **Integrity:** Composite uniqueness constraints (`uniq_enrollment_user_course`, `uniq_module_course_order`, `uniq_lesson_module_order`, `uniq_lesson_progress`, `uniq_chunk_lesson_idx_model`, `uniq_quiz_answer_attempt_q`, `uniq_user_achievement`) and progress range `CHECK` constraints (`0..100`).
- **Legacy MongoDB Export Import:** For authorized archival migrations, `server/api/management/commands/import_mongodb_export.py` provides a non-destructive, idempotent JSON/JSONL importer mapping legacy ObjectIds to MySQL integer IDs with `--dry-run` support (verified on synthetic export against MySQL 8.0.43).

---

## Prerequisites

- **Python** 3.11+
- **Node.js** 20+ and npm
- **MySQL** 8.0+ (or Docker Compose)
- **Redis** 7+ (required for live Celery background tasks: course planning, video generation, async RAG indexing)
- **FFmpeg / FFprobe** (required for audio/video media synthesis)
- **Playwright Chromium** (`playwright install chromium`, needed for slide-video rendering)
- **Google Gemini API key** (`GOOGLE_API_KEY`) for live AI features

---

## Environment Variables

Copy templates and configure local secrets (never commit `.env` files):

```bash
cp server/.env.template server/.env
cp frontend/.env.template frontend/.env
```

Key backend variables (`server/.env`):

| Variable | Purpose | Default / Notes |
| --- | --- | --- |
| `DJANGO_ENV` | `development`, `production`, or `test` | Production requires strong `SECRET_KEY` (≥50 chars) & MySQL |
| `SECRET_KEY` | Django cryptographic secret | Fail-fast rejected if missing/weak in production |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | MySQL 8.x connection | Defaults to `127.0.0.1:3306` |
| `GOOGLE_API_KEY` | Server-side Google Gemini API key | Required for live AI calls |
| `GEMINI_MODEL`, `GEMINI_CODING_MODEL`, `GEMINI_REVIEW_MODEL`, `GEMINI_EMBEDDING_MODEL` | Configurable Gemini model IDs | Defaults: **`gemini-3.5-flash-lite`**, `gemini-embedding-001` *(updated after live API deprecated `gemini-2.5-flash` for new users)* |
| `AI_DAILY_TOKEN_QUOTA_PER_USER` | Per-learner 24h token ceiling | `250000` (enforced via `select_for_update()`) |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Redis URLs for Celery | `redis://127.0.0.1:6379/0` & `/1` |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `ALLOWED_HOSTS` | Explicit origin/host allowlists | Never wildcard in production |
| `CODE_RUNNER_ENABLED`, `CODE_RUNNER_BACKEND` | Code execution control | **`false` / `disabled`** by default |
| `ENABLE_DDGS_IMAGE_SEARCH` | External image lookup for videos | **`false`** by default |

Frontend (`frontend/.env`):

| Variable | Purpose | Default |
| --- | --- | --- |
| `VITE_API_URL` | Backend API base URL | **`/api`** (same-origin via Vite dev proxy in dev and Nginx in prod so `HttpOnly` `SameSite=Lax` cookies work cleanly) |

> **Tip:** Make sure no stale `frontend/.env.local` overrides `VITE_API_URL` with `http://localhost:8000/api`, which breaks same-origin `HttpOnly` cookies when browsing `http://127.0.0.1:5173`.

---

## Setup & Running (Local)

### Option A — Local Development

```bash
# Backend
cd server
python -m venv .venv
.venv\Scripts\activate   # or: source .venv/bin/activate
pip install -r requirements.txt
# Set DJANGO_ENV=development and MySQL + Gemini env vars in server/.env
python manage.py migrate
python manage.py seed_courses
python manage.py runserver 127.0.0.1:8000
```

In a second terminal (for background jobs — requires Redis):

```bash
cd server
celery -A server worker --loglevel=info --concurrency=2
```

In a third terminal (Frontend — Vite proxies `/api` to `http://127.0.0.1:8000`):

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

### Option B — Docker Compose (Preserved for Future Use; Deployment On Hold)

```bash
export DB_PASSWORD="your-strong-db-password"
export MYSQL_ROOT_PASSWORD="your-strong-root-password"
# Ensure server/.env contains SECRET_KEY, ALLOWED_HOSTS, CORS_ALLOWED_ORIGINS, and GOOGLE_API_KEY
docker compose up --build
```

- Frontend (Nginx + `/api/` reverse proxy): `http://localhost:5173`
- Backend API (Gunicorn): `http://localhost:8000/api`
- Health / Readiness probes: `http://localhost:8000/api/health/` and `/api/health/ready/`

*(For quick offline inspection without MySQL, `DJANGO_ENV=development USE_SQLITE_FOR_DEV=true` enables SQLite fallback.)*

---

## Testing & Verification

```bash
# Backend tests against real MySQL 8.x (set TEST_USE_MYSQL=false for SQLite fallback)
cd server
DJANGO_ENV=test TEST_USE_MYSQL=true python manage.py makemigrations --check --dry-run
DJANGO_ENV=test TEST_USE_MYSQL=true python manage.py check
DJANGO_ENV=test TEST_USE_MYSQL=true python manage.py test api.tests -v 2

# Backend static & supply-chain scans
ruff check api server
bandit -r api server -x api/migrations -ll
pip-audit -r requirements.txt

# Offline RAG evaluation harness (deterministic synthetic corpus & embeddings)
DJANGO_ENV=test TEST_USE_MYSQL=false python manage.py eval_ai

# Frontend quality gates
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
npm audit
```

*(Routine unit tests and CI use deterministic LangChain fakes so zero paid Gemini API calls are incurred.)*

---

## Security Considerations

- **Secrets:** Zero hardcoded credentials in source code (`TOTAL_HITS=0` in working-tree scan). Previously committed MongoDB Atlas credentials in Git history (commit `6e81f5e`) must be treated as compromised — rotate them on Atlas and approve a history rewrite (`git-filter-repo`) before publishing or merging.
- **Auth & Sessions:** Access JWTs live in memory; rotating refresh tokens live in `HttpOnly` `SameSite=Lax` cookies (`Secure=True` in production) with `Sec-Fetch-Site` / `Origin` CSRF checks, single-flight refresh mutexing, and server-side token blacklisting on logout.
- **Authorization:** Default DRF permission is `IsAuthenticated`; object-level ownership checks protect enrollments, chat histories, media files (`ProtectedMediaView`), media/planning tasks, coding submissions, and admin stats (`IsAdminUser`, paginated).
- **Code Execution:** Host-level Python execution has been completely removed. Execution endpoints return HTTP `503` unless a hardened isolated Docker runner is explicitly configured.
- **Media & SSRF:** Media is served via `/api/media/<path>` with traversal and ownership guards; video slide HTML escapes all dynamic content, applies CSP, and blocks external network loads during Playwright rendering.
- **Known Residual Advisories:** Backend `pip-audit` reduced from **164 advisories / 7 packages → 1 advisory** (`pillow==13.0.0`, `CVE-2026-137940`, no fix version yet; `ImageMath` is unused). Frontend `npm audit` reduced from **23 → 3 advisories** (`dompurify` bundled in `monaco-editor`, and build-time `tar` via `@tailwindcss/oxide`).

---

## Known Limitations

- **Deployment on hold:** Docker Compose image builds, production TLS/HSTS, SMTP password-reset delivery, and GitHub Actions remote CI runs have not been executed yet.
- **Code execution disabled (`CODE_RUNNER_ENABLED=false`):** Returns HTTP `503` until a dedicated isolated runner container/runtime (e.g., Docker + gVisor/seccomp) is deployed and security-tested. Coding problem reference solutions remain unverified (`is_verified=False`).
- **Podcast TTS (`edge-tts==7.2.8`):** Microsoft ReadAloud WebSocket currently returns `WSServerHandshakeError: 403 Invalid response status` in this environment. FFmpeg audio concat and Playwright + FFmpeg slide-video rendering work locally, but live Edge-TTS synthesis is blocked pending a supported TTS provider switch (e.g., Gemini TTS models).
- **Live Redis broker:** Celery task execution was verified locally in `CELERY_TASK_ALWAYS_EAGER=True` mode; a live Redis daemon was not installed locally.
- **UX polish items discovered in E2E:** Revisiting a previously generated topic after fresh login requires clicking **Generate Content** to load the cached lesson from MySQL (`cached: True`, zero extra LLM call); `MarkdownRenderer` displays inline LaTeX delimiters (`$Y$`) literally rather than via KaTeX; seeded popular catalog cards display `"0 modules"` prior to enrollment; `vite build` emits a `1.27 MB` single JS chunk (code-splitting recommended later).
- **Vector scaling:** Vector retrieval runs vectorized NumPy cosine similarity over MySQL `DocumentChunk` rows, suitable for small-to-medium course catalogs without extra infrastructure; larger catalogs should introduce a dedicated vector index.

---

## Documentation

- [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) — Single consolidated audit remediation and Phase 2 local integration report (all 41 findings, exact evidence separating mocked/SQLite/live MySQL/live Gemini/Playwright E2E, scanner results, and release recommendation).
