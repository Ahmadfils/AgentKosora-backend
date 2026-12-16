# API Reference

Base URL: `http://localhost:8000` (local) or your Render URL. Interactive OpenAPI: [`/docs`](/docs).

All request/response bodies are JSON unless stated. Timestamps are ISO-8601. Send the JWT as:

```
Authorization: Bearer <access_token>
```

Errors are `{"detail": "..."}`. Unhandled errors return HTTP 500 with `{"detail", "request_id"}`; the same id is in the `X-Request-ID` response header.

## Endpoint summary

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/healthz` | – | Liveness |
| GET | `/readyz` | – | DB + AI/OCR/RAG capabilities |
| POST | `/api/v1/auth/register` | – | Create account (`student` or `teacher`) |
| POST | `/api/v1/auth/login` | – | JSON login |
| POST | `/api/v1/auth/token` | – | OAuth2 form login (Swagger) |
| GET | `/api/v1/auth/me` | user | Current profile |
| POST | `/api/v1/scans/ocr` | user | Image/PDF → text |
| POST | `/api/v1/exams` | teacher/admin | Create exam + questions |
| GET | `/api/v1/exams` | user | List exams (`subject`, `created_by`, `limit`, `offset`) |
| GET | `/api/v1/exams/{id}` | user | Exam detail |
| DELETE | `/api/v1/exams/{id}` | owner/admin | Delete exam |
| GET | `/api/v1/exams/{id}/results` | owner/admin | Class statistics |
| POST | `/api/v1/corrections/single` | teacher/admin owner | Correct one copy |
| POST | `/api/v1/corrections/batch` | teacher/admin owner | Enqueue a batch |
| GET | `/api/v1/corrections/batches/{id}` | owner/admin | Batch progress/results |
| POST | `/api/v1/corrections/batches/{id}/retry` | owner/admin | Retry failed copies |
| GET | `/api/v1/corrections/history/{student_id}` | self/teacher/admin | Student history |
| POST | `/correction/auto` | user | Legacy stateless rubric scoring (0–20) |
| * | `/api/v1/mobile/*` | user | Legacy-shaped aliases (see below) |

Role rules: students cannot create exams or run corrections; teachers can only access exams they created (admins any); a student can only read their own history.

## Authentication

```bash
# Register (returns a token immediately)
curl -s -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"prof@example.com","password":"StrongPass123!","full_name":"Ahmad Abasi","role":"teacher"}'

# Login
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"prof@example.com","password":"StrongPass123!"}'

# Swagger/OAuth2 form variant
curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=prof@example.com&password=StrongPass123!"
```

Response:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user": {
    "id": "39ea6a5b63c0466cb59b6cf402eda849",
    "email": "prof@example.com",
    "full_name": "Ahmad Abasi",
    "role": "teacher",
    "is_active": true,
    "created_at": "2026-12-09T16:00:00"
  }
}
```

```bash
curl -s http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer $TOKEN"
```

## Exams

```bash
curl -s -X POST http://localhost:8000/api/v1/exams \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "title": "Mathématiques - Algèbre",
    "subject": "Maths",
    "description": "Contrôle continu",
    "questions": [
      {
        "question_number": 1,
        "text": "Expliquez la notion de fonction affine.",
        "type": "essay",
        "correct_answer": "Une fonction affine s'écrit ax + b, a est le coefficient directeur.",
        "max_points": 2,
        "keywords": ["affine", "ax", "coefficient"]
      },
      {
        "question_number": 2,
        "text": "Calculez la dérivée de f(x) = x^2.",
        "type": "calculation",
        "correct_answer": "2x",
        "max_points": 1
      }
    ]
  }'
```

Response (201) — **answer keys are never returned**:

```json
{
  "id": "02ba4bd855f54d628ba47efcb2d19758",
  "title": "Mathématiques - Algèbre",
  "subject": "Maths",
  "description": "Contrôle continu",
  "total_points": 3.0,
  "question_count": 2,
  "created_by": "39ea6a5b63c0466cb59b6cf402eda849",
  "created_at": "2026-12-09T16:07:22.994945",
  "questions": [
    {"id": "...", "question_number": 1, "text": "...", "type": "essay", "max_points": 2.0, "keywords": ["affine","ax","coefficient"]},
    {"id": "...", "question_number": 2, "text": "...", "type": "calculation", "max_points": 1.0, "keywords": []}
  ]
}
```

List/detail/results:

```bash
curl -s "http://localhost:8000/api/v1/exams?subject=Maths&limit=20" -H "Authorization: Bearer $TOKEN"
curl -s "http://localhost:8000/api/v1/exams/$EXAM_ID" -H "Authorization: Bearer $TOKEN"
curl -s "http://localhost:8000/api/v1/exams/$EXAM_ID/results" -H "Authorization: Bearer $TOKEN"
```

Results response:

```json
{
  "exam_id": "02ba4bd8...",
  "total_copies": 24,
  "average_score": 71.5,
  "highest_score": 95.0,
  "lowest_score": 32.0,
  "stats": {"A": 3, "B": 8, "C": 7, "D": 4, "F": 2}
}
```

## OCR scan

`multipart/form-data`, field `file` (PDF/PNG/JPEG), optional `exam_id` query parameter.

```bash
curl -s -X POST "http://localhost:8000/api/v1/scans/ocr?exam_id=$EXAM_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@copy.png"
```

```json
{
  "scan_id": "9f1c...",
  "success": true,
  "extracted_text": "Question 1 : ...",
  "text_length": 1840,
  "question_count": 4,
  "exam_info": {"id": "...", "title": "Mathématiques - Algèbre", "subject": "Maths", "total_points": 3.0},
  "timestamp": "2026-12-09T16:10:00+00:00"
}
```

Errors: 400 for unsupported/empty/oversized uploads or too-short text, 503 when Tesseract/Poppler are missing.

## Corrections

### Single copy

```bash
curl -s -X POST http://localhost:8000/api/v1/corrections/single \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "exam_id": "02ba4bd855f54d628ba47efcb2d19758",
    "student_id": "student-042",
    "student_name": "Awa Diallo",
    "extracted_text": "Question 1 : Une fonction affine s écrit ax + b avec un coefficient directeur.\nQuestion 2 : La dérivée est 2x."
  }'
```

```json
{
  "success": true,
  "correction_id": "d3f1...",
  "exam_id": "02ba4bd8...",
  "student_id": "student-042",
  "student_name": "Awa Diallo",
  "total_score": 2.5,
  "max_score": 3.0,
  "percentage": 83.33,
  "grade": "B",
  "corrections": [
    {
      "question_number": 1,
      "question_text": "Expliquez la notion de fonction affine.",
      "student_answer": "Une fonction affine s écrit ax + b ...",
      "points_awarded": 1.75,
      "max_points": 2.0,
      "feedback": "Réponse pertinente..."
    }
  ],
  "overall_feedback": "Bon travail dans l'ensemble...",
  "strengths": ["Question 1: ..."],
  "areas_to_improve": ["Question 2: ..."],
  "timestamp": "2026-12-09T16:12:00+00:00",
  "processing_time": 1.8
}
```

Grade scale: `A ≥ 85`, `B ≥ 70`, `C ≥ 55`, `D ≥ 40`, otherwise `F`.

### Batch

```bash
curl -s -X POST http://localhost:8000/api/v1/corrections/batch \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "exam_id": "02ba4bd8...",
    "student_copies": [
      {"student_name":"Awa Diallo","extracted_text":"Question 1 : ..."},
      {"student_id":"student-043","student_name":"Ibrahim Sow","extracted_text":"Question 1 : ..."}
    ]
  }'
```

```json
{"success":true,"batch_id":"feea...","message":"Correction de 2 copies lancée en arrière-plan","status":"processing","timestamp":"..."}
```

Poll:

```bash
curl -s http://localhost:8000/api/v1/corrections/batches/feea... -H "Authorization: Bearer $TOKEN"
```

```json
{
  "batch_id": "feea...",
  "exam_id": "02ba4bd8...",
  "status": "completed",
  "total": 2,
  "processed": 2,
  "failed": 0,
  "error_message": null,
  "results": [
    {"correction_id":"...","student_id":"...","student_name":"Awa Diallo","status":"completed","total_score":2.5,"max_score":3.0,"percentage":83.33,"error_message":null}
  ],
  "created_at": "...",
  "updated_at": "..."
}
```

Retry failed copies: `POST /api/v1/corrections/batches/{id}/retry` → 409 if the batch is still running or nothing failed.

### History

```bash
curl -s "http://localhost:8000/api/v1/corrections/history/student-042?limit=20" \
  -H "Authorization: Bearer $TOKEN"
```

Returns a list of `{correction_id, exam_id, exam_title, total_score, max_score, percentage, grade, feedback, corrected_at}`.

## Legacy endpoints

- `POST /correction/auto` — rubric-only scoring without a stored exam (max 20):

```json
{"subject":"Maths","rubric":"ax + b, coefficient directeur","student_text":"Une fonction affine s'écrit ax + b..."}
```

- `/api/v1/mobile/*` mirrors the original routes and shapes:
  - `POST /scan/ocr`, `POST /exam/create`, `GET /exam/{id}`
  - `POST /correct/single`, `POST /correct/bulk`, `GET /batch/{id}`
  - `GET /history/{student_id}`, `GET /results/{exam_id}`

With `LEGACY_COMPAT=true` the same routes are also exposed unauthenticated at `/mobile/*` for local demos. Do not enable this in production.

## Android integration notes

- Configure a single base URL (`BuildConfig`/remote config) and an OkHttp auth interceptor that adds `Authorization: Bearer <token>`.
- Flow: `POST /scans/ocr` (multipart) → user validates text → `POST /corrections/single` → render `corrections`, `grade`, `strengths`, `areas_to_improve`.
- For classes: `POST /corrections/batch` then poll `GET /corrections/batches/{id}` every 1–2 s until `status != pending|processing`.
- Persist the token securely (Keystore/EncryptedSharedPreferences); handle 401 by sending the user to login.
- The app should continue to work offline for local MLKit OCR; only correction needs the network.

## Students, grades, invites and email (v1.1)

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/api/v1/auth/guest` | – | Invite-mode teacher account (`full_name`, optional `invite_code`) |
| GET | `/api/v1/students` | user | List own students (`search`, `favorites_only`) |
| POST | `/api/v1/students` | user | Create a student (`full_name`, `email`, `class_name`) |
| POST | `/api/v1/students/import` | user | Bulk upsert from `{"students": [...]}` (Excel/CSV parsed by client) |
| GET | `/api/v1/students/template.csv` | user | Downloadable roster template |
| PATCH | `/api/v1/students/{id}` | owner | Update profile fields or `is_favorite` |
| DELETE | `/api/v1/students/{id}` | owner | Remove a student and their grades |
| GET | `/api/v1/grades` | user | Filter by `exam_id` / `student_id` (students see published only) |
| POST | `/api/v1/grades` | teacher | Upsert a grade (`scores` per question or `total_score`) |
| PATCH | `/api/v1/grades/{id}` | owner | Update points (resets to draft) |
| DELETE | `/api/v1/grades/{id}` | owner | Delete a grade |
| POST | `/api/v1/grades/{id}/publish` | owner | Publish one grade, email student via Brevo if configured |
| POST | `/api/v1/grades/publish-bulk` | teacher | Publish many grades (`grade_ids`) |
| POST | `/api/v1/grades/exam/{exam_id}/publish-all` | owner | Publish all draft grades for an exam |

`GET /readyz` now also includes `email.brevo_enabled`.
