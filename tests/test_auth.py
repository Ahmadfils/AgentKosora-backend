def test_me_returns_teacher_profile(client, teacher, teacher_headers):
    response = client.get("/api/v1/auth/me", headers=teacher_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["email"] == "teacher@example.com"
    assert payload["role"] == "teacher"
    assert payload["id"] == teacher[0]["user"]["id"]


def test_login_returns_token(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@example.com", "password": "StrongPass123!"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    assert payload["user"]["role"] == "teacher"


def test_token_endpoint_supports_oauth2_form(client):
    response = client.post(
        "/api/v1/auth/token",
        data={"username": "teacher@example.com", "password": "StrongPass123!"},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_rejects_bad_password(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_registration_cannot_create_admin(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin-wannabe@example.com",
            "password": "StrongPass123!",
            "full_name": "Admin Wannabe",
            "role": "admin",
        },
    )
    assert response.status_code == 422


def test_duplicate_email_is_rejected(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "teacher@example.com",
            "password": "StrongPass123!",
            "full_name": "Duplicate",
            "role": "teacher",
        },
    )
    assert response.status_code == 409


def test_protected_endpoint_requires_token(client):
    response = client.get("/api/v1/exams")
    assert response.status_code == 401
