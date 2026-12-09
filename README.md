# AgentKosora Backend

AI-powered correction backend for the **AgentKosora** Android app. Teachers scan exam copies, the API extracts text (OCR), evaluates each answer against the exam's answer key with Gemini, and returns scores, grades, feedback and statistics.

[![CI](https://github.com/Ahmadfils/AgentKosora-backend/actions/workflows/ci.yml/badge.svg)](https://github.com/Ahmadfils/AgentKosora-backend/actions/workflows/ci.yml)

> **Security notice:** earlier commits contained a real Gemini API key and a Supabase database password in `app/config.py` and `.env.example`. They have been removed from the working tree, but they remain in git history. **Rotate both credentials now** (Google AI Studio and Supabase dashboard). See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#security-checklist).

## Features

- **Local JWT authentication** (register / login / me) with roles `student`, `teacher`, `admin` and resource ownership checks.
- **OCR pipeline** for images and PDFs (Tesseract with English + French, Poppler) with upload validation, size limits and clear 503 errors when system binaries are missing.
- **AI evaluation pipeline** (MCP-style agents): question parser → per-question evaluator → consistency pass → feedback generator.
- **Graceful degradation**: with no Gemini key (or on API failure) the API uses a deterministic heuristic evaluator — tests and local development need no network.
- **Single and batch corrections** persisted in PostgreSQL/SQLite, with batch progress, retry and a stale-job reaper for restarts.
- **Statistics**: class average, best/worst score, A–F distribution.
- **Optional RAG** (ChromaDB) behind `RAG_ENABLED`; the relational database is always authoritative.
- **Production-ready**: Alembic migrations, Docker image, Render blueprint, GitHub Actions CI/CD, health/readiness probes, structured logging, request IDs.

## Architecture

```mermaid
flowchart LR
    A[Android app] -->|HTTPS + Bearer JWT| B[FastAPI /api/v1]
    B --> C{Routers}
    C --> D[Auth]
    C --> E[Exams]
    C --> F[OCR scans]
    C --> G[Corrections & batches]
    G --> H[Correction service]
    H --> I[MCP server]
    I --> J[Question parser]
    I --> K[Answer evaluator]
    I --> L[Consistency agent]
    I --> M[Feedback agent]
    K -->|JSON| N[(Gemini API)]
    K -.->|fallback| O[Heuristic evaluator]
    H --> P[(PostgreSQL / SQLite)]
    F --> Q[(Tesseract + Poppler)]
    E --> P
    G --> P
```

Layering: `api/` (HTTP) → `services/` (use cases) → `mcp/` + `core/` (AI, OCR, scoring) → `models/` (SQLAlchemy) → `db/`. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for sequence/ER diagrams and design decisions.

## Quickstart

```bash
# 1. Python 3.12+
python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash
# source .venv/bin/activate        # Linux/macOS

pip install -r requirements-dev.txt
cp .env.example .env               # optional: edit secrets / set GEMINI_API_KEY

# 2. Run
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs. The app starts with SQLite (`agentkosora.db`) and no Gemini key (heuristic mode).

```bash
# 3. Create an account and get a token
curl -s -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"prof@example.com","password":"StrongPass123!","full_name":"Prof","role":"teacher"}'
```

### Docker

```bash
docker build -t agentkosora-backend .
docker run --rm -p 8000:8000 --env-file .env agentkosora-backend
```

The image includes `tesseract-ocr`, `tesseract-ocr-fra` and `poppler-utils`. Run **one worker** (the default) because batch jobs run in-process; see [Scaling](#scaling).

## Configuration

Copy [`.env.example`](.env.example); every variable can also be provided as an environment variable.

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `development` | `development`, `test`, `production` (strict validation in prod) |
| `DATABASE_URL` | `sqlite:///./agentkosora.db` | SQLAlchemy URL (Supabase/Postgres in production) |
| `AUTO_CREATE_TABLES` | `true` | Dev/test only; forced off in production (use Alembic) |
| `JWT_SECRET_KEY` | dev placeholder | **Required in production**; 32+ random characters |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Token lifetime |
| `GEMINI_API_KEY` | empty | Empty disables the LLM (heuristic mode) |
| `LLM_MODEL` | `gemini-2.5-flash` | Any model available to your key |
| `LLM_MAX_CONCURRENCY` | `4` | Parallel question evaluations / LLM calls |
| `LLM_MIN_CONFIDENCE` | `0.5` | Below this, blends with the heuristic score |
| `OCR_LANGUAGES` | `fra+eng` | Tesseract languages |
| `MAX_UPLOAD_SIZE` | `10485760` | Upload cap in bytes |
| `MAX_PDF_PAGES` | `10` | Converted PDF pages |
| `RAG_ENABLED` | `false` | Optional ChromaDB retrieval (`requirements-rag.txt`) |
| `ALLOWED_ORIGINS` | localhost dev hosts | CORS for browser clients (not needed by Android) |
| `LEGACY_COMPAT` | `false` | Mounts unauthenticated `/mobile/*` demo aliases |
| `BATCH_STALE_MINUTES` | `15` | Reaper threshold for interrupted batches |

## API

Full reference with examples: [docs/API.md](docs/API.md). Interactive docs: `/docs`.

| Method | Path | Auth |
|---|---|---|
| GET | `/healthz`, `/readyz` | – |
| POST | `/api/v1/auth/register`, `/login`, `/token` | – |
| GET | `/api/v1/auth/me` | user |
| POST | `/api/v1/scans/ocr` | user |
| POST/GET | `/api/v1/exams` | teacher/admin (create) |
| GET/DELETE | `/api/v1/exams/{id}` | user / owner-or-admin |
| GET | `/api/v1/exams/{id}/results` | owner/admin |
| POST | `/api/v1/corrections/single` | teacher/admin owner |
| POST | `/api/v1/corrections/batch` | teacher/admin owner |
| GET | `/api/v1/corrections/batches/{id}` | owner/admin |
| POST | `/api/v1/corrections/batches/{id}/retry` | owner/admin |
| GET | `/api/v1/corrections/history/{student_id}` | self / teacher / admin |
| POST | `/correction/auto` | user (legacy stateless rubric) |
| * | `/api/v1/mobile/*` | user (legacy-shaped aliases) |

Correction responses preserve the original Android-facing shape (`grade`, `strengths`, `areas_to_improve`, `overall_feedback`, ISO `timestamp`).

## Tests

```bash
pytest -q
ruff check . && ruff format --check .
```

The suite is fully offline: SQLite, no Gemini key, no Tesseract binary, LSTM/LLM calls stubbed or replaced by heuristics. It covers auth/roles, exam ownership, OCR errors, heuristic/LLM evaluation, batch processing, legacy contracts, scoring and migrations are validated separately.

## Project structure

```
app/
  api/            HTTP routers, dependencies (JWT, roles), legacy aliases
  core/           LLM facade, OCR, text parsing, scoring, security, RAG, logging
  db/             engine/session, declarative base
  models/         User, Exam, Question, CorrectionResult, CorrectionBatch
  mcp/            agent orchestrator + 4 agents
  services/       correction/batch/exam use cases
  schemas/        Pydantic v2 request/response models
migrations/       Alembic
tests/            pytest suite (offline)
docs/             architecture, API, deployment
```

## Scaling & limitations

- Batch corrections run **in-process** via Starlette background tasks. This is intentional for a single Render instance; a startup reaper marks interrupted jobs as failed and exposes retry. For horizontal scaling, move the worker to Celery/ARQ with a shared queue.
- RAG is optional and disabled by default; exam questions are read from PostgreSQL.
- OCR quality depends on image quality and installed Tesseract language packs.
- LLM output is parsed defensively and always degrades to heuristics; model names must be available to your API key.

## CI/CD

- `.github/workflows/ci.yml`: Ruff, pytest, Docker build, plus a PostgreSQL job running `alembic upgrade head` and `alembic check` to catch model drift.
- `.github/workflows/cd.yml`: publishes the image to GHCR (`:sha`, `:latest`) on `main` and optionally triggers a Render deploy hook (`RENDER_DEPLOY_HOOK_URL` secret).

Deployment instructions: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
