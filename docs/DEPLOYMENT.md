# Deployment Guide

## 1. Security checklist (do this first)

The repository history contains a leaked **Gemini API key** and **Supabase database password** (previously hard-coded in `app/config.py` and `.env.example`). Removing them from the working tree is not enough.

1. **Rotate the Gemini API key** in Google AI Studio.
2. **Rotate the Supabase database password** (Project → Settings → Database → Reset password).
3. Update Render/GitHub secrets and any local `.env` with the new values.
4. Confirm nothing sensitive is tracked:

   ```bash
   git grep -iE "AIza|postgresql://postgres|sb_publishable"
   ```

5. Optional (coordinated with your team): purge history with `git filter-repo`/BFG and force-push. This rewrites history for everyone and is not required once credentials are rotated.
6. Keep `LEGACY_COMPAT=false`, `AUTO_CREATE_TABLES=false`, and a 32+ character `JWT_SECRET_KEY` in production.

## 2. Environment variables

See [.env.example](../.env.example). Production minimum:

```bash
ENVIRONMENT=production
DEBUG=false
DATABASE_URL=postgresql://postgres.<ref>:<url-encoded-password>@aws-1-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require
AUTO_CREATE_TABLES=false
JWT_SECRET_KEY=<random 32+ chars>       # Render: generateValue
GEMINI_API_KEY=<rotated key>            # empty = heuristic mode
LLM_MODEL=gemini-2.5-flash
LEGACY_COMPAT=false
RAG_ENABLED=false
ALLOWED_ORIGINS=                        # browser origins only; Android needs none
```

Notes:

- **URL-encode the DB password** (`@ ! $ # : /` etc. must be escaped):

  ```bash
  python -c "from urllib.parse import quote; print(quote('my$ecret!', safe=''))"
  ```

- In shells/Compose wrap values containing `$` or `!` in **single quotes**, otherwise they are interpolated.
- Supabase: use the **direct/session** connection (port `5432`) for Alembic. The app can use the **transaction pooler** (port `6543`); the engine automatically switches to `NullPool` for it. Always include `sslmode=require`.
- `ENVIRONMENT=production` rejects placeholder/short JWTs and forces `AUTO_CREATE_TABLES=false`.

## 3. Database migrations

```bash
export DATABASE_URL='postgresql://...'   # direct/session connection
alembic upgrade head
alembic check                            # should print "No new upgrade operations detected."
```

- The initial revision creates `users`, `exams`, `questions`, `correction_batches`, `correction_results` and indexes.
- Never use `create_all` in production; it is for dev/test only.
- For new model changes: `alembic revision --autogenerate -m "..."`, review the file, then `upgrade head`.
- Local development can keep `AUTO_CREATE_TABLES=true` with SQLite.

## 4. Run with Docker

```bash
docker build -t agentkosora-backend .
docker run --rm -p 8000:8000 --env-file .env agentkosora-backend
```

- The image installs `tesseract-ocr`, `tesseract-ocr-eng`, `tesseract-ocr-fra` and `poppler-utils`.
- Health check: `GET /healthz`; readiness: `GET /readyz` (database, LLM, OCR, RAG, agent count).
- Run **one worker** (default). In-process batch jobs rely on a single process; scale out with a queue first (see below).

## 5. Render

### Blueprint (recommended)

1. Push the repository to GitHub.
2. Render → **New → Blueprint** → select the repo (uses [`render.yaml`](../render.yaml)).
3. Fill in the `sync: false` variables: `DATABASE_URL`, `GEMINI_API_KEY`, optionally `ALLOWED_ORIGINS`. Render generates `JWT_SECRET_KEY`.
4. First deploy: apply migrations once (Render Shell on the service):

   ```bash
   alembic upgrade head
   ```

   If your Render plan supports pre-deploy commands, add to the service:

   ```yaml
   preDeployCommand: alembic upgrade head
   ```

5. Copy the service **Deploy Hook** URL and add it as the GitHub secret `RENDER_DEPLOY_HOOK_URL` (Settings → Secrets → Actions).
6. Verify `https://<service>.onrender.com/healthz` and `/readyz`.

### Manual

- Create a **Web Service** with runtime **Docker**, Dockerfile at `./Dockerfile`, health check `/healthz`.
- Add the environment variables from section 2.
- Set the start command only if you override it: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

## 6. CI/CD

- **CI** (`.github/workflows/ci.yml`): Ruff check/format, pytest (offline), Docker build, and a PostgreSQL service job that runs `alembic upgrade head` + `alembic check` to catch model drift.
- **CD** (`.github/workflows/cd.yml`, on `main`): builds and publishes `ghcr.io/<owner>/<repo>:{sha,latest}` and, if `RENDER_DEPLOY_HOOK_URL` is set, calls it. Render then rebuilds/redeploys from the same Dockerfile and commit; the GHCR image is useful for other hosts or pinned rollbacks.
- Required secrets: `RENDER_DEPLOY_HOOK_URL` (optional). `GITHUB_TOKEN` is provided automatically.
- If GHCR packages are private, make them public or add registry credentials where you run the image.

## 7. Admin bootstrap

Registration only allows `student` and `teacher`. Create the first admin from a shell with the production environment:

```bash
python - <<'PY'
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.user import User

email = "admin@example.com"
password = "ChangeMeStrongPass123!"   # change it, do not commit it

db = SessionLocal()
user = db.query(User).filter(User.email == email).first()
if user:
    user.role = "admin"
    user.hashed_password = hash_password(password)
else:
    db.add(User(email=email, full_name="Administrator",
                hashed_password=hash_password(password),
                role="admin", is_active=True))
db.commit()
print("Admin ready:", email)
PY
```

Alternatively: `UPDATE users SET role='admin' WHERE email='...';` (the password must still be set through `hash_password`).

## 8. Health checks and monitoring

- `GET /healthz` — constant liveness (used by Docker/Render).
- `GET /readyz` — `SELECT 1` against the DB plus capability flags:
  - `llm.enabled` / `llm.client_ready`
  - `ocr.available` + languages
  - `rag.enabled` / `rag.ready`
- Logs: structured by default in production (`LOG_JSON=true`); every response includes `X-Request-ID` and `X-Process-Time`. Use the request id to correlate errors.
- Watch Gemini quota and batch durations; failed copies are recorded per row with `error_message`.

## 9. Rollback

- Render: **Deploys** tab → redeploy a previous successful deploy.
- Database: migrations are additive; restore a Supabase backup if a migration must be reverted, or run `alembic downgrade -1` (review it first).
- GHCR images are tagged with the commit SHA for pinned rollbacks.

## 10. Scaling

The batch worker is in-process by design. Before running multiple instances:

1. Move `run_batch` to Celery/ARQ (Redis) or a separate worker process.
2. Keep the `correction_batches` / `correction_results` state machine (the reaper and retry endpoint still apply).
3. Use the Supabase transaction pooler with `NullPool` (automatic) and keep Alembic on the session/direct port.

## 11. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `503` on `/scans/ocr` | Tesseract/Poppler missing or bad `TESSERACT_PATH`. In Docker the packages are installed; check the container. |
| `400 Texte insuffisant extrait` | Image too blurry/dark or the OCR language pack is missing. |
| `/readyz` shows `llm.enabled=false` | `GEMINI_API_KEY` empty; set it (heuristic mode still works). |
| LLM calls fail | Model retired/not available or quota exceeded. Set `LLM_MODEL` to an available model; corrections fall back to heuristics. |
| DB connection errors | SSL not enabled, password not URL-encoded, or wrong pooler port. Use `?sslmode=require`; port 5432 for Alembic. |
| `alembic check` drift | Edit/generate a migration; never rely on `create_all` in prod. |
| Batch stuck in `processing` | The process restarted; the reaper marks it failed after `BATCH_STALE_MINUTES`, then use the retry endpoint. |
| `401` after deploy | Tokens invalidated by a new `JWT_SECRET_KEY`; users must log in again. |
| `422` on corrections | Exam has no questions, or payload validation failed (see `detail`). |
| Android cannot connect | Use `https://` and a reachable host; Android does not need CORS. Cleartext HTTP is blocked by default on modern Android unless configured. |

## 12. Extensions (students, grades, invites, Brevo, Firebase)

### Invite / guest login

`POST /api/v1/auth/guest` provisions an ephemeral teacher account so the Android app
can connect without email signup. Set `INVITE_CODE` to require a shared code
(`{"full_name": "...", "invite_code": "..."}`); leave it empty for open invites.

### Students & grades API

- `GET/POST/PATCH/DELETE /api/v1/students`, `POST /api/v1/students/import` (JSON bulk)
  and `GET /api/v1/students/template.csv` (downloadable model).
- `GET/POST/PATCH /api/v1/grades`, `POST /api/v1/grades/{id}/publish`,
  `POST /api/v1/grades/publish-bulk` and `POST /api/v1/grades/exam/{exam_id}/publish-all`.
- Editing a published grade resets it to draft so it can be republished deliberately.
- Run `alembic upgrade head` to apply revision `0002_students_grades`.

### Brevo (email notifications)

1. Create a Brevo API key (Settings → SMTP & API → API keys) and verify a sender.
2. Set `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME`.
3. When a grade is published the API emails the student and stores `email_sent_at`.
   Without a key, publishing still works and `email_sent` is `false`.
4. `/readyz` reports `email.brevo_enabled`.

### Supabase (PostgreSQL)

- Create a Supabase project, copy the connection string, URL-encode the password.
- Use port `5432` (session) or `6543` (transaction pooler) with `?sslmode=require`.
- Migrations: `DATABASE_URL='...' alembic upgrade head` (direct connection).
- Keep `AUTO_CREATE_TABLES=false` and `ENVIRONMENT=production` on Render.

### Firebase (optional push / distribution)

- Console → Add Android app with package `com.agentkosora.app`, download
  `google-services.json` into `app/` (not committed).
- Add the Google Services Gradle plugin only when you enable FCM:
  `id("com.google.gms.google-services") version "4.4.2" apply false` at the root and
  `id("com.google.gms.google-services")` in `app/build.gradle.kts`.
- Create a Firebase project for App Distribution / Hosting; `firebase.json` at the
  repository root is pre-configured for Firebase Hosting of the docs folder.
- Backend placeholders `FIREBASE_PROJECT_ID` / `FIREBASE_CREDENTIALS_JSON` are
  documented in `.env.example` for future push-sending integrations.

### Android build configuration

- Backend URL is injected at build time:

  ```bash
  ./gradlew assembleDebug -Pagentkosora.backendUrl=https://agentkosora-backend.onrender.com
  ```

  Without the property it defaults to `http://10.0.2.2:8000` (emulator → host).
- Users can change the server URL at runtime in **Moi → Paramètres**.
- Release env template: copy `.env.production.example` to `.env` on the server.
