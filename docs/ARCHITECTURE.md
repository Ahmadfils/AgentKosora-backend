# Architecture

## Goals

- A **secure, testable API** for the AgentKosora Android app (teacher scans a copy → text → per-question AI evaluation → score/feedback/history).
- **Graceful degradation**: no Gemini key or a failed LLM call must not break corrections or tests.
- **Small operational surface**: one Docker service, PostgreSQL (Supabase) or SQLite, no mandatory queue/cache.
- **Clear extension points** for a job queue, more document formats and richer RAG.

## Components

```
HTTP (FastAPI)
 ├── api/routes/        auth, scans, exams, corrections, legacy aliases
 ├── api/deps.py        JWT user resolution, role gates, ownership checks
 ├── services/          correction_service, batch_service, exam_service
 ├── mcp/               MCPServer + 4 agents
 ├── core/              llm (Gemini facade + heuristics), ocr, text, scoring,
 │                      security, rag (optional), logging middleware
 ├── schemas/           Pydantic v2 I/O models
 ├── models/            SQLAlchemy 2.0 models
 └── db/                engine, SessionLocal, get_db, init_db
```

Dependency direction is one-way: `api → services → mcp/core → models/db`. Services never import routers; core never imports services.

## Request flows

### Authentication

1. `POST /api/v1/auth/register` hashes the password with Argon2 (`pwdlib`) and returns a JWT.
2. Tokens carry `sub` (user id), `role`, `iat`, `exp`; PyJWT validates them.
3. `get_current_user` loads the user and rejects inactive accounts. `require_roles(...)` gates routes; ownership is checked in the service/route layer (`ensure_exam_owner`).

### Scan (OCR)

`UploadFile` → chunked read with `MAX_UPLOAD_SIZE` → magic-byte/extension validation (`filetype`) → blocking OCR in `asyncio.to_thread` → text capped to 5 000 chars in the response. Tesseract/Poppler failures map to 503; invalid files to 400. Text is not persisted by the scan endpoint (the client sends it back to a correction endpoint).

### Single correction

```mermaid
sequenceDiagram
    participant App as Android app
    participant API as FastAPI
    participant SVC as correction_service
    participant MCP as MCPServer
    participant G as Gemini (or heuristic)
    participant DB as PostgreSQL

    App->>API: POST /corrections/single (JWT, exam_id, text)
    API->>DB: load exam + questions (ownership check)
    API->>SVC: run_single_correction()
    SVC->>MCP: process_correction(exam_context, text)
    MCP->>MCP: parse questions + segment answers by markers
    par per question (thread pool, capped by LLM_MAX_CONCURRENCY)
        MCP->>G: evaluate answer (JSON)
        G-->>MCP: points, feedback, confidence
    end
    MCP->>MCP: consistency clamp/blend + overall feedback
    SVC->>DB: insert CorrectionResult (JSON corrections)
    API-->>App: MobileCorrectionResponse (score, grade, feedback)
```

Key details:

- **Answer segmentation** uses explicit `Question N` markers first, then numbered lines (`1)`, `2.` …). Without markers the whole text is treated as one answer.
- **Max score** comes from the exam's declared total (`sum(max_points)` at creation), not from the parsed question count, so a missed parse cannot inflate the percentage.
- **Heuristic fallback** blends keyword coverage (answer key + question keywords) with answer length. It is deterministic and always computed; the consistency agent blends LLM points toward the heuristic when confidence is below `LLM_MIN_CONFIDENCE`.
- **Prompt safety**: student text is delimited (`<<<DEBUT_REPONSE … FIN_REPONSE>>>`) and the model is instructed to ignore instructions inside it; input lengths are capped.

### Batch correction

1. Request creates a `CorrectionBatch` and one `pending` `CorrectionResult` per copy, then commits.
2. Only the **batch id** is passed to `BackgroundTasks`; the worker opens its own `SessionLocal` in a plain `def` (threadpool) — no request-scoped session is reused.
3. Copies are processed **sequentially** with a commit per item; one failure is recorded and does not abort the rest.
4. On startup, batches stuck in `pending/processing` beyond `BATCH_STALE_MINUTES` are marked failed (Render restarts/spin-downs kill in-process work). Failed copies can be retried via `POST /corrections/batches/{id}/retry`.

## Data model

```mermaid
erDiagram
    USERS ||--o{ EXAMS : "creates (created_by)"
    EXAMS ||--o{ QUESTIONS : contains
    EXAMS ||--o{ CORRECTION_BATCHES : batches
    EXAMS ||--o{ CORRECTION_RESULTS : results
    CORRECTION_BATCHES ||--o{ CORRECTION_RESULTS : groups

    USERS {
        string id PK
        string email UK
        string hashed_password
        string role
        bool is_active
        datetime created_at
    }
    EXAMS {
        string id PK
        string title
        string subject
        float total_points
        string created_by FK
        datetime created_at
    }
    QUESTIONS {
        string id PK
        string exam_id FK
        int question_number
        text text
        text correct_answer
        float max_points
        json keywords
    }
    CORRECTION_BATCHES {
        string id PK
        string exam_id FK
        string created_by
        string status
        int total
        int processed
        int failed
    }
    CORRECTION_RESULTS {
        string id PK
        string exam_id FK
        string batch_id FK
        string student_id
        json corrections
        float total_score
        float max_score
        float percentage
        string status
    }
```

All ids are 36-char strings (UUID hex), generated by the application (Alembic does not manage Python-side defaults). Timestamps are naive UTC; API responses use ISO-8601. Indexes cover `(exam_id, status)`, `(student_id, created_at)`, foreign keys and `users.email` (unique).

JSON columns store Python objects directly — never `json.dumps` — avoiding the double-encoding bug in the original code.

## Design decisions

| Decision | Rationale / trade-off |
|---|---|
| **Synchronous LLM facade**, called via `asyncio.to_thread` | One Gemini client/pool is never shared across event loops; the batch worker reuses the same code path. Concurrency is bounded by a threading semaphore. |
| **Per-question thread pool** inside the MCP server | Parallel evaluations without threading the DB session across threads; the session is only used before/after the pipeline. |
| **In-process batch worker + reaper** | Zero extra infrastructure for a single Render instance; restart safety via stale-job detection. Celery/ARQ is the documented scale-out path. |
| **SQLite dev / PostgreSQL prod** | Fast tests and local start; production uses Supabase. The engine switches to `NullPool` automatically for the transaction pooler (port 6543). |
| **Heuristic fallback** | Corrections, tests and CI work offline; LLM outages degrade gracefully instead of returning 500s. |
| **Optional RAG (disabled)** | Keeps the image small and startup fast; questions are relational and authoritative. ChromaDB can be enabled with `requirements-rag.txt`. |
| **Legacy `/api/v1/mobile/*` aliases** | Preserve the original response shapes for early clients without keeping the broken implementation. Unauthenticated `/mobile/*` exists only behind `LEGACY_COMPAT=true`. |
| **`OAuth2PasswordBearer` + `/auth/token`** | Swagger “Authorize” works while JSON login remains convenient for mobile. |

## Security model

- Argon2 password hashing; JWT secret validated in production (length + placeholder rejection).
- Role-based access (`student`, `teacher`, `admin`) plus per-exam ownership; students can only read their own history.
- Registration cannot self-assign `admin`; admins are provisioned out of band.
- Uploads are size- and type-validated (magic bytes), processed in threads, and capped in dimensions/pages.
- No secrets in source; `SecretStr` configuration; CORS restricted by allow-list; generic 500s in production; request IDs for correlation.

## Performance notes

- Single history query joins exams (no N+1 title lookups).
- Indexes support exam results and student history; pagination is bounded (max 100).
- GZip compresses JSON responses above `GZIP_MIN_SIZE`.
- OCR downscales large images and caps PDF pages; PDFs render at 200 dpi.
- LLM calls are capped by `LLM_MAX_CONCURRENCY`; corrections store only capped text/JSON.

## Extension roadmap

- Replace in-process batches with Celery/ARQ + Redis when scaling horizontally.
- Add an exam-paper import flow using `LLMClient.extract_exam_questions` (already implemented) to create exams from a scanned subject.
- Enable richer RAG (rubrics, past corrected copies) with embeddings and per-tenant collections.
- Add teacher dashboards (analytics endpoints already expose aggregates) and push notifications.
