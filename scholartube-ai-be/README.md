# ScholarTube Edu Backend

FastAPI service for ScholarTube Edu.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

AI provider defaults:

- `AI_PROVIDER=groq`
- `GROQ_MODEL=openai/gpt-oss-20b`
- `OPENAI_MODEL=gpt-5-mini`

Auth endpoints:

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`

Demo password for seeded users: `Demo@12345`

Tables and demo marketplace data are created on startup through SQLAlchemy metadata. For production, add Alembic migrations before changing schemas.

## Database

The app reads PostgreSQL credentials from:

```env
DB_HOST=
DB_PORT=
DB_USER=
DB_PASSWORD=
DB_DATABASE=
```

Without those values, it falls back to SQLite for local development.
