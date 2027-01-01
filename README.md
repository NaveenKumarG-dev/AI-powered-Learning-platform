# LearnPath — AI-Powered Learning Platform

LearnPath is a full-stack, personalized learning platform built with **Django 5.2 / DRF**, **MySQL 8.x**, **Celery + Redis**, **LangChain + Google Gemini**, and **React 18 / TypeScript / Vite**. It replaces static, one-size-fits-all curricula with diagnostic knowledge assessments, personalized syllabi, lesson note generation, interactive scripts, grounded RAG tutoring with citations, quizzes with server-side grading, remediation notes, mind maps, coding labs, and optional podcast/video generation.

> **Engineering Note:** This repository recently underwent a security, database, AI-orchestration, and architecture modernization on branch `refactor/platform-modernization`. See [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) for the complete 41-finding remediation tracker, verification evidence, and honest release-readiness status.

---

## Key Capabilities

- **Adaptive Course Planning & Onboarding:** Splits broad topics into structured, non-overlapping sub-topics via Celery background tasks (`POST /api/courses/plan/`).
- **Server-Authoritative Diagnostic Pre-Assessment:** Generates level-calibrated questions stored inside `DiagnosticSession` records. Correct answers are never sent to the client or trusted from client payloads.
- **Personalized Roadmaps & Syllabi:** Adapts module depth, descriptions, and pacing to the learner's diagnosed level and preferred study style (`real_world`, `theory_depth`, `project_based`, or `custom`).
- **Grounded RAG AI Tutor:** Chunks authoritative lesson content with LangChain `RecursiveCharacterTextSplitter`, embeds it with `GoogleGenerativeAIEmbeddings`, persists vectors in MySQL `DocumentChunk` rows with SHA-256 deduplication, applies SQL-level enrollment access filtering before cosine ranking, and returns answers with source citations.
- **Fail-Closed AI Content Review:** Multi-stage generate → review → feedback-guided retry workflows (`approved` / `needs_review`) bounded by configurable retry limits.
- **Deterministic Assessments & Remediation:** Objective quizzes are graded exclusively on the backend against persisted `Question` records; missed concepts feed targeted remediation note generation.
- **Observability & Quotas:** LangChain callbacks record real provider-reported `usage_metadata` token counts, model/provider attribution, latency, retries, and errors in `TokenUsage`, alongside per-user daily token quotas.
- **Multimedia & Interactive Studio:** Optional Edge-TTS + FFmpeg podcast synthesis, Playwright + FFmpeg slide-video rendering (HTML-escaped with CSP and SSRF guards), mind maps, and dynamic learning scripts.
- **Hardened Coding Lab (Disabled by Default):** AI coding problem generation with test cases works out of the box; arbitrary code execution is **disabled by default** (`CODE_RUNNER_ENABLED=false`, returning HTTP `503`) until an isolated Docker/gVisor runner is enabled.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend API** | Python 3.11, Django 5.2, Django REST Framework 3.16, SimpleJWT (in-memory access + `HttpOnly` rotating refresh cookie), Gunicorn |
| **Database** | MySQL 8.x (`django.db.backends.mysql`, `mysqlclient`, `BigAutoField` PKs + UUID PKs on tasks/submissions) |
| **Async Workers** | Celery 5.6 + Redis 7 (durable task status, ownership scoping, timeouts, retries) |
| **AI Orchestration** | LangChain (`langchain`, `langchain-core`, `langchain-text-splitters`, `langchain-google-genai`), Google Gemini (`google-genai`), Pydantic v2 structured outputs, NumPy cosine retrieval |
| **Frontend** | React 18, TypeScript, Vite 6, Redux Toolkit, React Router 7, Tailwind CSS 4, Monaco Editor, Vitest + React Testing Library, ESLint |
| **Media Pipeline** | Edge-TTS, Playwright (Chromium), Pillow (with `MAX_IMAGE_PIXELS` cap), FFmpeg / FFprobe |
| **CI & Deployment** | Docker Compose (`mysql:8.0`, `redis:7-alpine`, Gunicorn, Celery worker, `nginx:1.27-alpine`), GitHub Actions, Dependabot |

---

## System Architecture

```mermaid
flowchart LR
    Browser["React 18 + Vite SPA<br/>(In-memory JWT + HttpOnly Cookie)"]
    Nginx["Nginx Reverse Proxy<br/>(/api -> server:8000)"]
    API["Django 5.2 + DRF (Gunicorn)<br/>RBAC, Throttles, Structured Logs"]
    MySQL[("MySQL 8.x<br/>Relational Schema + DocumentChunk")]
    Redis[("Redis 7<br/>Celery Broker & Cache")]
    Worker["Celery Worker<br/>Video, Course Plan, RAG Index"]
    Gemini["Google Gemini API<br/>(via LangChain)"]
    Media["Protected Media Store<br/>(/api/media/...)"]

    Browser -->|HTTPS / Same-Origin| Nginx
    Nginx --> API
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
- `client.py` — `ChatGoogleGenerativeAI` and `GoogleGenerativeAIEmbeddings` factories, bounded exponential backoff retries, per-user daily quota enforcement, and deterministic test-injection hooks (`set_test_llm`, `set_test_embeddings`).
- `prompts.py` — Versioned (`2.0.0`) `ChatPromptTemplate` library with XML delimiter isolation (`<untrusted_input>`, `<lesson_context>`, `<retrieved_sources>`, `<review_candidate>`) against prompt injection.
- `schemas.py` — Pydantic v2 structured-output schemas (including answer-index-preserving option normalization for diagnostic MCQs).
- `workflows.py` — Fail-closed `run_validated_workflow()` loop (generate → structured QA review → feedback-guided retry → `approved` or `needs_review`).
- `callbacks.py` — `UsageTrackingCallbackHandler` capturing real `AIMessage.usage_metadata` token counts, latency, retries, and errors into MySQL `TokenUsage`.
- `rag.py` — MySQL-backed retrieval-augmented generation with incremental SHA-256 chunk deduplication and SQL course/lesson access filtering.
- `eval.py` — Offline evaluation harness computing `Recall@K`, `MRR`, and lexical grounding overlap (`python manage.py eval_ai`).

```mermaid
flowchart TD
    Ingest["Authoritative Lesson Content (MySQL)"] --> Split["RecursiveCharacterTextSplitter<br/>(700 chars / 120 overlap)"]
    Split --> Hash["SHA-256 Dedup Check"]
    Hash -->|Changed/New| Embed["GoogleGenerativeAIEmbeddings<br/>(gemini-embedding-001)"]
    Embed --> Store[("MySQL DocumentChunk<br/>(course_id, lesson_id, embedding JSON)")]

    Query["Learner Question + enrollment_id"] --> Quota["Daily Token Quota Check"]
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

LearnPath uses **MySQL 8.x** (`utf8mb4` / `utf8mb4_unicode_ci`) with Django's standard auth, permissions, contenttypes, and `token_blacklist` apps restored:

- **Primary Keys:** `BigAutoField` integer PKs across domain tables (`User`, `Course`, `Module`, `Lesson`, `Enrollment`, `Question`, `QuizAttempt`, `Resource`, `DiagnosticSession`, `DocumentChunk`, `PasswordResetToken`, `TokenUsage`, etc.) and UUID PKs preserved on async/execution entities (`VideoTask`, `CoursePlanningTask`, `CodeSubmission`, `CodeExecutionTask`).
- **Integrity:** Composite uniqueness constraints (`uniq_enrollment_user_course`, `uniq_module_course_order`, `uniq_lesson_module_order`, `uniq_lesson_progress`, `uniq_chunk_lesson_idx_model`, `uniq_quiz_answer_attempt_q`, `uniq_user_achievement`) and progress range `CHECK` constraints (`0..100`).
- **Legacy MongoDB Export Import:** For authorized archival migrations, `server/api/management/commands/import_mongodb_export.py` provides a non-destructive, idempotent JSON/JSONL importer mapping legacy ObjectIds to MySQL integer IDs with `--dry-run` support.

---

## Prerequisites

- **Python** 3.11+
- **Node.js** 20+ and npm
- **MySQL** 8.0+ (or Docker Compose)
- **Redis** 7+ (required for Celery background tasks: course planning, video generation, async RAG indexing)
- **FFmpeg / FFprobe** (required for audio/video media synthesis)
- **Playwright Chromium** (`playwright install chromium`, only needed for slide-video rendering)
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
| `GEMINI_MODEL`, `GEMINI_CODING_MODEL`, `GEMINI_REVIEW_MODEL`, `GEMINI_EMBEDDING_MODEL` | Configurable Gemini model IDs | Defaults: `gemini-2.5-flash`, `gemini-embedding-001` |
| `AI_DAILY_TOKEN_QUOTA_PER_USER` | Per-learner 24h token ceiling | `250000` |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Redis URLs for Celery | `redis://127.0.0.1:6379/0` & `/1` |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `ALLOWED_HOSTS` | Explicit origin/host allowlists | Never wildcard in production |
| `CODE_RUNNER_ENABLED`, `CODE_RUNNER_BACKEND` | Code execution control | **`false` / `disabled`** by default |
| `ENABLE_DDGS_IMAGE_SEARCH` | External image lookup for videos | **`false`** by default |

Frontend (`frontend/.env`):

| Variable | Purpose | Default |
| --- | --- | --- |
| `VITE_API_URL` | Backend API base URL | `http://localhost:8000/api` in dev, `/api` in prod |

---

## Setup & Running

### Option A — Docker Compose (Recommended Full Stack)

```bash
export DB_PASSWORD="your-strong-db-password"
export MYSQL_ROOT_PASSWORD="your-strong-root-password"
# Ensure server/.env contains SECRET_KEY, ALLOWED_HOSTS, CORS_ALLOWED_ORIGINS, and GOOGLE_API_KEY
docker compose up --build
```

- Frontend (Nginx + `/api/` reverse proxy): `http://localhost:5173`
- Backend API (Gunicorn): `http://localhost:8000/api`
- Health / Readiness probes: `http://localhost:8000/api/health/` and `/api/health/ready/`

### Option B — Local Development

```bash
# Backend
cd server
python -m venv .venv
.venv\Scripts\activate   # or: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_courses
python manage.py runserver 8000
```

In a second terminal (for background jobs — requires Redis):

```bash
cd server
celery -A server worker --loglevel=info --concurrency=2
```

In a third terminal (Frontend):

```bash
cd frontend
npm ci
npm run dev
```

*(For quick offline local inspection without MySQL, `DJANGO_ENV=development USE_SQLITE_FOR_DEV=true` enables SQLite fallback.)*

---

## Testing & Verification

```bash
# Backend tests (SQLite in-memory; set TEST_USE_MYSQL=true for MySQL 8.0)
cd server
DJANGO_ENV=test TEST_USE_MYSQL=false python manage.py makemigrations --check --dry-run
DJANGO_ENV=test TEST_USE_MYSQL=false python manage.py check
DJANGO_ENV=test TEST_USE_MYSQL=false python manage.py test api.tests -v 2

# Offline RAG evaluation harness (deterministic synthetic corpus & embeddings)
DJANGO_ENV=test TEST_USE_MYSQL=false python manage.py eval_ai

# Frontend quality gates
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
```

*(Routine tests and CI use deterministic LangChain fakes so zero paid Gemini API calls are incurred.)*

---

## Security Considerations

- **Secrets:** Zero hardcoded credentials in source code. Previously committed MongoDB Atlas credentials in Git history (commit `6e81f5e`) must be treated as compromised — rotate them on Atlas and approve a history rewrite (`git-filter-repo`) before making the repository public.
- **Auth & Sessions:** Access JWTs live in memory; rotating refresh tokens live in `HttpOnly` `SameSite=Lax` cookies (`Secure=True` in production) with single-flight refresh mutexing and server-side token blacklisting on logout.
- **Authorization:** Default DRF permission is `IsAuthenticated`; object-level ownership checks protect enrollments, chat histories, media tasks, coding submissions, and admin stats (`IsAdminUser`).
- **Code Execution:** Host-level Python execution has been completely removed. Execution endpoints return HTTP `503` unless a hardened isolated Docker runner is explicitly configured.
- **Media & SSRF:** Media is served via `/api/media/<path>` with traversal guards and auth; video slide HTML escapes all dynamic content, applies CSP, and blocks external network loads during Playwright rendering.

---

## Known Limitations

- Code execution (`CODE_RUNNER_ENABLED=false`) is intentionally disabled by default until a dedicated isolated runner container/runtime (e.g., Docker + gVisor/seccomp) is deployed and verified.
- Live **MySQL 8.0**, **Redis/Celery**, **Docker Compose**, and **Google Gemini API** end-to-end tests require operator-supplied credentials/daemons and are documented separately from mocked/SQLite verification in [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md).
- Curriculum cloning from another learner's public path is not yet supported on the backend (the UI now states this accurately).
- Password-reset email delivery uses Django's configured email backend; configure SMTP credentials in production to deliver reset links externally.
- Vector retrieval runs vectorized NumPy cosine similarity over MySQL `DocumentChunk` rows, which is well-suited for small-to-medium course catalogs without extra infrastructure; larger catalogs should introduce a dedicated vector index.

---

## Documentation

- [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) — Consolidated audit remediation report (all 41 findings, architecture & migration reports, test evidence, and release recommendation).
