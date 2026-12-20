from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from tests.conftest import auth_headers


def test_health_reports_configuration(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "sqlite"
    assert body["groq_configured"] is False


def test_login_rejects_wrong_password(client: TestClient) -> None:
    response = client.post("/api/auth/login", json={"email": "student@scholartube.edu", "password": "wrong-password"})
    assert response.status_code == 401


def test_register_then_me(client: TestClient) -> None:
    email = f"new-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        "/api/auth/register",
        json={"name": "New Student", "email": email.upper(), "password": "Password123", "role": "student"},
    )
    assert response.status_code == 201, response.text
    session = response.json()
    assert session["user"]["email"] == email

    me = client.get("/api/auth/me", headers=auth_headers(session))
    assert me.status_code == 200
    assert me.json()["email"] == email

    duplicate = client.post(
        "/api/auth/register",
        json={"name": "Again", "email": email, "password": "Password123", "role": "student"},
    )
    assert duplicate.status_code == 409


def test_register_cannot_create_admin(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={"name": "Sneaky", "email": "sneaky@example.com", "password": "Password123", "role": "admin"},
    )
    assert response.status_code == 422


def test_protected_routes_require_token(client: TestClient) -> None:
    for method, path in [
        ("get", "/api/auth/me"),
        ("get", "/api/marketplace/courses"),
        ("get", "/api/videos"),
        ("post", "/api/transcripts"),
        ("post", "/api/summaries"),
        ("post", "/api/study-artifacts"),
    ]:
        response = client.request(method.upper(), path, json={})
        assert response.status_code == 401, (method, path, response.status_code)


def test_catalog_lists_seeded_courses(client: TestClient, student: dict) -> None:
    response = client.get("/api/marketplace/courses", headers=auth_headers(student))
    assert response.status_code == 200
    courses = response.json()
    assert len(courses) >= 3
    assert all(course["lesson_count"] > 0 for course in courses)

    filtered = client.get("/api/marketplace/courses", params={"q": "python"}, headers=auth_headers(student))
    assert filtered.status_code == 200
    assert all("python" in (c["title"] + c["subtitle"] + c["category"]).lower() for c in filtered.json())


def test_student_cannot_act_for_another_user(client: TestClient, student: dict, admin: dict) -> None:
    response = client.get(
        "/api/marketplace/courses",
        params={"user_id": admin["user"]["id"]},
        headers=auth_headers(student),
    )
    assert response.status_code == 403


def test_enroll_and_complete_lesson_updates_progress(client: TestClient, student: dict) -> None:
    headers = auth_headers(student)
    user_id = student["user"]["id"]
    courses = client.get("/api/marketplace/courses", headers=headers).json()
    course = next(c for c in courses if not c["enrolled"])

    enrollment = client.post("/api/marketplace/enrollments", json={"user_id": user_id, "course_id": course["id"]}, headers=headers)
    assert enrollment.status_code == 201, enrollment.text

    again = client.post("/api/marketplace/enrollments", json={"user_id": user_id, "course_id": course["id"]}, headers=headers)
    assert again.status_code == 201
    assert again.json()["id"] == enrollment.json()["id"]

    detail = client.get(f"/api/marketplace/courses/{course['id']}", headers=headers).json()
    assert detail["enrolled"] is True
    lessons = [lesson for section in detail["sections"] for lesson in section["lessons"]]

    progress = client.post(
        "/api/marketplace/progress",
        json={"user_id": user_id, "lesson_id": lessons[0]["id"], "completed": True},
        headers=headers,
    )
    assert progress.status_code == 200, progress.text
    body = progress.json()
    assert body["status"] == "completed"
    assert body["completed_at"] is not None
    assert body["course_progress_percent"] == round(1 / len(lessons) * 100, 2)


def test_lesson_study_state_is_empty_before_generation(client: TestClient, student: dict) -> None:
    headers = auth_headers(student)
    course_id = client.get("/api/marketplace/courses", headers=headers).json()[0]["id"]
    detail = client.get(f"/api/marketplace/courses/{course_id}", headers=headers).json()
    lesson_id = detail["sections"][0]["lessons"][0]["id"]

    response = client.get(f"/api/marketplace/lessons/{lesson_id}/study-state", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"lesson_id": lesson_id, "summary": None, "key_concepts": None, "flashcards": None}


def test_unknown_course_returns_404(client: TestClient, student: dict) -> None:
    response = client.get("/api/marketplace/courses/does-not-exist", headers=auth_headers(student))
    assert response.status_code == 404
