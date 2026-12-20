from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

# Point the app at a throwaway SQLite file before any app module is imported,
# because settings and the engine are created at import time.
_DB_DIR = tempfile.mkdtemp(prefix="scholartube-tests-")
os.environ["SQLITE_PATH"] = str(Path(_DB_DIR) / "test.db")
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-1234567890"
for name in ("DATABASE_URL", "DB_HOST", "DB_USER", "DB_PASSWORD", "DB_DATABASE", "GROQ_API_KEY", "OPENAI_API_KEY"):
    os.environ[name] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.seed import DEMO_PASSWORD  # noqa: E402


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture()
def student(client: TestClient) -> dict:
    return login(client, "student@scholartube.edu")


@pytest.fixture()
def admin(client: TestClient) -> dict:
    return login(client, "admin@scholartube.edu")


def auth_headers(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}
