"""Shared pytest fixtures.

Environment is configured before importing the application so the SQLite test
database and test secrets are picked up by settings.
"""

import os
import tempfile
import uuid
from pathlib import Path

import pytest

TEST_DB_PATH = Path(tempfile.gettempdir()) / "agentkosora_test.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": f"sqlite:///{TEST_DB_PATH.as_posix()}",
        "AUTO_CREATE_TABLES": "true",
        "JWT_SECRET_KEY": "test-secret-key-with-at-least-32-characters",
        "GEMINI_API_KEY": "",
        "RAG_ENABLED": "false",
        "LEGACY_COMPAT": "false",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.db.base import Base, import_models  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    import_models()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


@pytest.fixture(scope="session")
def client(_database):
    with TestClient(app) as test_client:
        yield test_client


def register_user(
    client: TestClient,
    *,
    role: str = "teacher",
    email: str | None = None,
    full_name: str = "Test User",
) -> tuple[dict, dict[str, str]]:
    email = email or f"{role}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPass123!",
            "full_name": full_name,
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


@pytest.fixture(scope="session")
def teacher(client) -> tuple[dict, dict[str, str]]:
    return register_user(client, role="teacher", email="teacher@example.com", full_name="Prof Test")


@pytest.fixture(scope="session")
def teacher_headers(teacher) -> dict[str, str]:
    return teacher[1]


@pytest.fixture(scope="session")
def teacher_id(teacher) -> str:
    return teacher[0]["user"]["id"]


@pytest.fixture(scope="session")
def student(client) -> tuple[dict, dict[str, str]]:
    return register_user(
        client, role="student", email="student@example.com", full_name="Étudiant Test"
    )


@pytest.fixture(scope="session")
def student_headers(student) -> dict[str, str]:
    return student[1]


@pytest.fixture(scope="session")
def student_id(student) -> str:
    return student[0]["user"]["id"]


@pytest.fixture(scope="session")
def sample_exam(client, teacher_headers) -> dict:
    payload = {
        "title": "Mathématiques - Algèbre",
        "subject": "Maths",
        "description": "Épreuve de test",
        "questions": [
            {
                "question_number": 1,
                "text": "Expliquez la notion de fonction affine.",
                "type": "essay",
                "correct_answer": (
                    "Une fonction affine s'écrit ax + b avec a et b réels, "
                    "a est le coefficient directeur."
                ),
                "max_points": 2.0,
                "keywords": ["affine", "ax", "coefficient", "ordonnée"],
            },
            {
                "question_number": 2,
                "text": "Calculez la dérivée de f(x) = x^2.",
                "type": "calculation",
                "correct_answer": "La dérivée est 2x.",
                "max_points": 1.0,
                "keywords": ["2x", "dérivée"],
            },
        ],
    }
    response = client.post("/api/v1/exams", json=payload, headers=teacher_headers)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture(scope="session")
def correction_text() -> str:
    return (
        "Question 1 : Une fonction affine s'écrit ax + b avec un coefficient directeur "
        "et une ordonnée à l'origine.\n"
        "Question 2 : La dérivée de x^2 est 2x."
    )
