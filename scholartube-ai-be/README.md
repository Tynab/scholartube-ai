# scholartube-ai-be

FastAPI backend for ScholarTube Edu: authentication, course marketplace, lesson progress, YouTube transcripts and AI study material (summary, key concepts, flashcards, quiz, outline) through LangChain with Groq or OpenAI.

## Run

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

Migrations run on startup. In local environments demo users and courses are seeded too (password `Demo@12345`, accounts listed in [`database/README.md`](database/README.md)).

## Configuration

See [`.env.example`](.env.example) for every setting. The main ones:

| Variable | Default | Notes |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | Any value other than `development`, `dev`, `local` or `test` requires a strong `SECRET_KEY` and turns demo data off. |
| `SECRET_KEY` | placeholder | Signs access tokens. Use 32+ random characters outside development. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Token lifetime. `POST /api/auth/logout` revokes all of a user's tokens. |
| `SEED_DEMO_DATA` | on locally, off elsewhere | Demo accounts share the public password `Demo@12345`. |
| `DB_AUTO_MIGRATE` | `true` | Apply Alembic migrations on startup. |
| `BACKEND_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated frontend origins. |
| `LOGIN_MAX_ATTEMPTS`, `LOGIN_WINDOW_MINUTES` | `10`, `15` | Failed sign-ins allowed per email and IP. |
| `AI_REQUESTS_PER_HOUR` | `30` | AI generations per user per hour (admins are exempt). |
| `AI_PROVIDER` | `groq` | `groq` or `openai`. |
| `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_ALLOWED_MODELS` | empty, `openai/gpt-oss-20b`, empty | Clients may only use the default model plus the allowed list. |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_ALLOWED_MODELS` | empty, `gpt-5-mini`, empty | Same for OpenAI. |
| `AI_MAX_MAP_CALLS`, `AI_MAX_CONCURRENCY`, `AI_REQUEST_TIMEOUT_SECONDS` | `12`, `4`, `90` | Bound the LLM work for long videos. |
| `YOUTUBE_PROXY_URL` | empty | Proxy for transcript requests; YouTube often blocks cloud server IPs. |
| `DATABASE_URL` / `DB_*` / `SQLITE_PATH` | SQLite file | PostgreSQL when `DATABASE_URL` or `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` are set. |

## Access rules

- Self-registration creates a **student**. Admins change roles with `POST /api/admin/users/{id}/role`.
- A lesson's video, study material and AI tools are open to enrolled students, the course instructor and admins. Preview lessons are open to every signed-in user.
- Enrollment is free; connect a payment provider in `create_enrollment` before charging for courses.
- Transcript, video and free-form AI endpoints are for instructors and admins.

## API overview

All routes are under `/api`. Everything except `/health`, `/auth/register` and `/auth/login` needs an `Authorization: Bearer <token>` header.

- `GET /health`, `GET /system/status`
- `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`
- `GET /admin/users`, `POST /admin/users/{id}/role` (admin)
- `GET /marketplace/courses?limit=&offset=&q=&category=`, `GET /marketplace/courses/{id}`
- `POST /marketplace/enrollments`, `POST /marketplace/progress`
- `GET /marketplace/lessons/{id}/study-state?language=vi`
- `POST /marketplace/lessons/{id}/summary`, `POST /marketplace/lessons/{id}/artifacts`
- `GET /videos`, `GET /videos/{id}`, `POST /transcripts`, `POST /summaries`, `POST /study-artifacts` (instructor, admin)

AI errors: `400` provider not configured, `422` model not allowed, `429` hourly limit reached, `502` provider failure or invalid AI output.

Long transcripts are merged into at most `AI_MAX_MAP_CALLS` parts, so a 6-hour lecture costs about as many calls as a 25-minute one, and key concepts and flashcards cover the whole video.

## Development

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

Tests use a temporary SQLite database (CI also runs them on PostgreSQL through `TEST_DATABASE_URL`) and never call an AI provider or YouTube.

## Database

Migrations live in `migrations/` (Alembic). See [`database/README.md`](database/README.md) for upgrading, adding migrations and loading demo data.
