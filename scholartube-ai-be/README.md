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

Tables and demo marketplace data are created on startup. Demo password for seeded users: `Demo@12345` (accounts are listed in [`database/README.md`](database/README.md)).

## Configuration

See [`.env.example`](.env.example). The main settings:

| Variable | Default | Notes |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | Any value other than `development`, `dev`, `local` or `test` requires a strong `SECRET_KEY`. |
| `SECRET_KEY` | placeholder | Signs access tokens. Use 32+ random characters outside development. |
| `BACKEND_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated frontend origins. |
| `AI_PROVIDER` | `groq` | `groq` or `openai`. |
| `GROQ_API_KEY`, `GROQ_MODEL` | empty, `openai/gpt-oss-20b` | Needed for Groq. |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | empty, `gpt-5-mini` | Needed for OpenAI. |
| `DATABASE_URL` | empty | Full SQLAlchemy URL. Wins over `DB_*`. |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE`, `DB_SSL_MODE` | empty | PostgreSQL connection. |
| `SQLITE_PATH` | `./scholartube.db` | Used when no PostgreSQL settings are given. |

## API overview

All routes are under `/api`. Everything except `/health`, `/auth/register` and `/auth/login` needs an `Authorization: Bearer <token>` header.

- `GET /health`
- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `GET /marketplace/courses`, `GET /marketplace/courses/{id}`
- `POST /marketplace/enrollments`, `POST /marketplace/progress`
- `GET /marketplace/lessons/{id}/study-state`
- `POST /marketplace/lessons/{id}/summary`, `POST /marketplace/lessons/{id}/artifacts`
- `GET /videos`, `GET /videos/{id}`, `POST /transcripts`, `POST /summaries`, `POST /study-artifacts`

AI errors return `400` when the provider is not configured and `502` when the provider request fails.

## Development

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

Tests use a temporary SQLite database and do not call any AI provider.

## Database

`database/schema.sql` and `database/sample_data.sql` are PostgreSQL scripts; see [`database/README.md`](database/README.md). For production, add Alembic migrations before changing the schema.
