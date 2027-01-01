# LearnPath — Adaptive AI-Powered Learning Platform

LearnPath is a full-stack, mastery-driven learning platform built with **Django 5.2 / DRF**, **MySQL 8.x**, **LangChain + Google Gemini**, **Playwright + KaTeX + Matplotlib + FFmpeg**, **Pyodide WebAssembly**, and **React 18 / TypeScript / Vite**.

> **Status:** Undergoing **Phase E — Independent Audit Remediation and Engineering Hardening** on branch `fix/independent-audit-remediation` following the independent final audit ([docs/INDEPENDENT_FINAL_AUDIT.md](docs/INDEPENDENT_FINAL_AUDIT.md), which scored the pre-Phase-E branch at `59.35/100` technical readiness and `66.45/100` product quality). **Deployment is strictly on hold** pending owner review and independent regression re-audit. See [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) for full historical and Phase E status. Original baseline audits are preserved unmodified in [docs/audits/technical_audit.md](docs/audits/technical_audit.md) and [docs/PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md](docs/PRODUCT_QUALITY_AND_ARCHITECTURE_AUDIT.md).

---

## Key Capabilities

- **Concept Graph & Mastery Engine (`PQA-16`):** Normalized MySQL concept DAG (`Concept`, `ConceptPrerequisite`, `CourseConcept`, `LessonConcept`) with cycle rejection, append-only immutable `MasteryEvidence` ledger, and atomic InnoDB row-locked `LearnerConceptMastery` recomputation (`bulk_create(..., ignore_conflicts=True)` + `SELECT ... FOR UPDATE`). States: `not_assessed → attempted → developing → proficient → mastered | needs_reinforcement` with recency decay, difficulty weighting, source-quality weights, contradiction detection, and spaced-repetition intervals `[1, 3, 7, 14, 30]` days. *Heuristics are deterministic and explainable — LLMs cannot directly award mastery.*
- **Diagnostic Pre-Assessment & Progression Gating (`PQA-01`, `PQA-09`):** Deterministic question-count selection, difficulty-weighted scoring including `"I'm not sure"` in the denominator, confidence levels (`low`/`moderate`/`high`), and strict `80%` lesson mastery gating with retry + remediation (no completion-on-failure).
- **Personalized Syllabi & Fail-Closed Review (`PQA-07`, `PQA-13`):** Preserves diagnosed learner difficulty separately from catalog difficulty; hierarchical `run_validated_workflow()` review loop across full lesson text (no 6,000-char silent clipping).
- **Hybrid Conversational RAG & Dual-Mode AI Tutor (`PQA-08`):** MySQL-stored `gemini-embedding-001` embeddings (SHA-256 deduplicated), SQL enrollment access filtering before NumPy cosine + lexical overlap ranking, current-lesson boost (`+0.05`), conversation-aware query rewriting, visible `index_status`, and selectable **`Explain`** / **`Socratic`** tutoring modes with verified citations.
- **Audio-First Educational Video Engine (`PQA-04`):** Replaces repetitive bullet slides with 10 typed educational scene layouts (`title_intro`, `concept_definition`, `equation_derivation`, `math_plot`, `process_flow`, `comparison_split`, `code_walkthrough`, `worked_example`, `knowledge_check`, `summary_takeaways`), offline local KaTeX vector equations (display + inline), Pygments line-spotlight IDE rendering, AST-safe **180-DPI** Matplotlib plots (zero `eval()`), strict CSP, semantic visual-vs-narration & notation consistency validation, centralized Gemini TTS synthesis, WebVTT captions, chapters, synced transcript, and automated blank/overflow/A-V-sync QA checks. *Long-form educational depth remains subject to Gemini TTS daily quota.*
- **Chaptered Multi-Speaker Podcasts (`PQA-05`):** Centralized `GeminiTTSService` (4-model fallback chain, SHA-256 disk cache, FFmpeg `-16 LUFS` loudness normalization, exact `ffprobe` timestamps) supporting 4 pedagogical formats (`quick_concept`, `detailed_discussion`, `guided_revision`, `misconception_focus`) and consolidated `AudioEpisodePlayer` with speaker-badged click-to-seek transcripts and playback speed (`0.75×–2×`).
- **Dual-Layer Coding Laboratory (`PQA-03`):**
  - *Practice:* Isolated **Pyodide `v0.27.5` Web Worker** (`fetch`/`XMLHttpRequest`/`WebSocket`/`EventSource`/`importScripts` locked down after load, hard `worker.terminate()` timeouts) explicitly labeled **`Browser Practice (Unauthoritative)`**.
  - *Verification:* Static AST safety validator + **26 independent deterministic math/algorithm oracles** (mutant-tested) with bounded regeneration and hidden `reference_solution`.
  - *Authoritative Grading:* Host-level Python execution is **permanently removed**; server-side submission grading remains **disabled (`503`/`409`)** until an isolated Docker daemon is running locally.
- **Interactive Study Guide & Editorial Mind Maps (`PQA-11`, `PQA-18`):** Typed interactive blocks (worked examples, concept checks, hints, reflections) and mastery-colored SVG/HTML mind maps with node-to-tutor navigation.
- **Observability, Contracts & Security (`PQA-19`, `PQA-20`):** Enrollment-scoped multi-user isolation across modules/lessons/resources/RAG chunks/questions, single-use server-side `QuizSession` binding, atomic DB quota reservations, fail-closed JWT refresh revocation, route-level `React.lazy` code splitting (`1.45 MB → 376 kB` initial JS chunk), lazy Monaco editor, short-lived HMAC signed HTTP `206 Partial Content` Range streaming in `ProtectedMediaView` (no JWTs in URLs, no full-file Blob RAM buffering), staff-only OpenAPI 3.0 schema (`/api/schema/`, [docs/openapi.json](docs/openapi.json)), stale-job reaper command (`reap_stale_multimedia_jobs`), prompt-drift telemetry in `/api/health/ready/`, and real MySQL `p50`/`p95` latency, error/retry rates, and clearly-labeled estimated USD in `AdminDashboardPage`.

---

## Application Screenshots

Captured locally against live React + Vite, Django 5.2, MySQL 8.0.43, Google Gemini, Gemini TTS, Chromium, and Pyodide Web Worker:

| Educational Video Player (MP4 + WebVTT + QA) | Multi-Speaker Podcast Player (Synced Transcript) |
| :---: | :---: |
| ![Redesigned Video Player](assets/screenshots/phase_c/ui_video_player.png) | ![Consolidated Audio Episode Player](assets/screenshots/phase_c/ui_podcast_player.png) |

| Coding Lab (Oracle Verified + Pyodide Worker) | Mobile 390px Coding Lab (0 Overflow) |
| :---: | :---: |
| ![Coding Lab Workspace](assets/screenshots/phase_c/ui_coding_workspace.png) | ![Mobile Coding Lab](assets/screenshots/phase_c/ui_mobile_390_coding.png) |

| KaTeX Equation Derivation Scene | Matplotlib 180-DPI Plot Scene |
| :---: | :---: |
| ![Bayes Equation Derivation](assets/screenshots/phase_c/video_math_bayes_s3_equation_derivation.png) | ![Gradient Descent Math Plot](assets/screenshots/phase_c/video_ml_gradient_descent_s4_math_plot.png) |

| Pygments Code Spotlight Scene | SVG Process Flow Scene (CRISPR-Cas9) |
| :---: | :---: |
| ![Python Decorators Code Walkthrough](assets/screenshots/phase_c/video_prog_decorators_s3_code_walkthrough.png) | ![CRISPR Process Flow](assets/screenshots/phase_c/video_bio_crispr_s3_process_flow.png) |

---

## System Architecture

```mermaid
flowchart LR
    Browser["React 18 + Vite SPA (Lazy Routes)<br/>In-Memory JWT + Pyodide Worker"]
    Proxy["Vite /api Proxy (dev)<br/>or Nginx Reverse Proxy (prod)"]
    API["Django 5.2 + DRF API<br/>OpenAPI 3.0, RBAC, CSRF Origin, Range 206"]
    MySQL[("MySQL 8.x<br/>Relational Schema, Concept DAG,<br/>DocumentChunk, MultimediaJob")]
    Queue["Celery + Redis (prod/Docker)<br/>or dev-only local_thread"]
    Gemini["Google Gemini API<br/>(LangChain + google-genai TTS)"]
    Media["Protected Media Store<br/>(/api/media/..., Ownership + Sibling VTT)"]

    Browser -->|Same-Origin /api| Proxy
    Proxy --> API
    API --> MySQL
    API --> Queue
    API -->|LCEL Chains + Telemetry| Gemini
    API --> Media
    Queue --> MySQL
    Queue --> Gemini
    Queue --> Media
```

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend API** | Python 3.11, Django `5.2.20`, DRF `3.18.3`, `drf-spectacular 0.29.0`, SimpleJWT `5.5.1` (in-memory access + `HttpOnly` rotating refresh cookie), Gunicorn |
| **Database** | MySQL 8.x (`mysqlclient==2.2.8`, `utf8mb4`), 47 seeded multi-domain catalog courses, 30 concepts, 27 prerequisite edges |
| **AI & Speech** | LangChain (`1.7.1`), `langchain-google-genai (4.2.1)`, `google-genai (1.66.0)`, Pydantic v2 (`2.12.5`), `gemini-embedding-001`, centralized `GeminiTTSService` (4-model fallback) |
| **Multimedia** | Playwright Chromium, offline KaTeX (`node_modules/katex/dist/`), Pygments, Matplotlib 180-DPI (AST-safe), FFmpeg / FFprobe `8.0.1` |
| **Frontend** | React 18, TypeScript 5.8, Vite `6.4.6`, Redux Toolkit, React Router 7, Tailwind CSS 4, lazy Monaco Editor, Pyodide `v0.27.5` Web Worker, Vitest |
| **Async / Infra** | Celery `5.6.2` + Redis `7.4.0` client, Docker Compose configs preserved *(deployment on hold)* |

---

## Local Development Setup

### Prerequisites
- Python `3.11+`, Node.js `20+`, MySQL `8.x`, FFmpeg/FFprobe on `PATH`, Playwright Chromium (`playwright install chromium`).
- Optional: Docker Desktop (for local Redis broker and isolated coding-sandbox container verification).

### Backend (`server/`)
```bash
cd server
pip install -r requirements.txt
# Copy .env.template to .env and configure DB_*, SECRET_KEY, GOOGLE_API_KEY
# (or use docker-compose.local.yml for local HTTP Docker stack when Docker is running)
python manage.py migrate
python manage.py seed_courses
python manage.py seed_concept_graph
python manage.py runserver 127.0.0.1:8000
```

### Frontend (`frontend/`)
```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

---

## Verification Commands

```bash
# Backend (MySQL 8.x)
cd server
python -m ruff check api server
python -m bandit -r api server -x api/migrations -ll -q
python manage.py makemigrations --check --dry-run
python manage.py check
python manage.py test api.tests --noinput

# Frontend
cd frontend
npx tsc --noEmit
npm run lint
npx vitest run
npm run build
```

Reproducible evaluation scripts live under `scripts/phase_c/` and `scripts/phase_d/` (including the 26-oracle mutant suite, 100-query multi-domain RAG benchmark, and Playwright browser E2E checks).

---

## Known Limitations (Honest Status)

- **Not yet deployed:** Deployment, pushes to remote, and merges to `main` remain strictly on hold pending independent final audit.
- **Docker daemon offline locally:** Authoritative backend Python grading (`POST /api/coding/submissions/`) stays disabled (`CODE_RUNNER_ENABLED=false`, returns `503`/`409`).
- **Redis broker offline locally:** Live Celery worker execution has not been verified against an active Redis broker; local development falls back strictly under `DEBUG=True` / `MEDIA_ALLOW_LOCAL_THREAD=True` and is labeled `local_thread`.
- **Gemini free-tier TTS daily quota:** Batch video/audio synthesis is bounded by free-tier daily `429` limits across the 4 TTS models.
- **Upstream advisories:** `pillow==13.0.0` (`CVE-2026-137940`, no newer release on PyPI yet) and 3 transitive frontend advisories (`dompurify`, `monaco-editor`, `tar`; major-version breaking changes avoided).
- **RAG evaluation caveat:** Prior 100-query saturation (`Recall@1 = 1.0`) reflected a small 13-lesson corpus; see Phase E empirical held-out ablation results in [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md).
- **CI status:** Local Git commits and workflows (`.github/workflows/ci.yml`) do not imply remote GitHub Actions have executed until pushed by the owner.
- **License:** No `LICENSE` file has been selected yet; license options (MIT, Apache-2.0, Proprietary) await owner decision before public release.
- **Owner-controlled items:** Historical MongoDB (`6e81f5e`, `dc98337`) and Supabase (`4087c2b`, `74324eb`) credential exposure in Git history (`SEC-01`, `SEC-12`), quarantined legacy rows review (`manage.py report_quarantined_content`), `reconcile_legacy_completions --apply` for historical `enrollment_id=2, lesson_id=7`, SMTP delivery configuration, and local `server/.env` `AI_PROMPT_VERSION=2.0.0` override (surfaced via `/api/health/ready/` `prompt_version_drift`).
