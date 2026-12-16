"""Students roster and grades/publication tests (offline, Brevo no-op)."""


def _create_exam(client, headers, title="Contrôle continu"):
    response = client.post(
        "/api/v1/exams",
        json={
            "title": title,
            "subject": "Maths",
            "questions": [
                {
                    "question_number": 1,
                    "text": "Question 1",
                    "type": "essay",
                    "correct_answer": "Réponse",
                    "max_points": 10,
                },
                {
                    "question_number": 2,
                    "text": "Question 2",
                    "type": "calculation",
                    "correct_answer": "2",
                    "max_points": 10,
                },
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_student_crud_and_favorites(client, teacher_headers):
    created = client.post(
        "/api/v1/students",
        json={"full_name": "Amina Diallo", "email": "amina@example.com", "class_name": "Tle A"},
        headers=teacher_headers,
    )
    assert created.status_code == 201, created.text
    student = created.json()
    assert student["email"] == "amina@example.com"
    assert student["is_favorite"] is False

    duplicate = client.post(
        "/api/v1/students",
        json={"full_name": "Amina", "email": "amina@example.com"},
        headers=teacher_headers,
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/api/v1/students/{student['id']}",
        json={"is_favorite": True, "class_name": "Tle B"},
        headers=teacher_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["is_favorite"] is True
    assert updated.json()["class_name"] == "Tle B"

    filtered = client.get(
        "/api/v1/students", params={"favorites_only": "true"}, headers=teacher_headers
    )
    assert filtered.status_code == 200
    assert any(item["id"] == student["id"] for item in filtered.json()["items"])

    deleted = client.delete(f"/api/v1/students/{student['id']}", headers=teacher_headers)
    assert deleted.status_code == 204


def test_student_bulk_import_and_template(client, teacher_headers):
    payload = {
        "students": [
            {"full_name": "Kofi Mensah", "email": "kofi@example.com", "class_name": "Tle B"},
            {"full_name": "Awa Traoré", "email": "awa@example.com", "class_name": "Tle B"},
            {"full_name": "Kofi Mensah", "email": "KOFI@example.com", "class_name": "Tle B"},
        ]
    }
    response = client.post("/api/v1/students/import", json=payload, headers=teacher_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["created"] == 2
    assert data["skipped"] >= 1

    again = client.post(
        "/api/v1/students/import",
        json={
            "students": [
                {"full_name": "Kofi Mensah", "email": "kofi@example.com", "class_name": "Tle B"}
            ]
        },
        headers=teacher_headers,
    )
    assert again.status_code == 200
    assert again.json()["skipped"] == 1

    template = client.get("/api/v1/students/template.csv", headers=teacher_headers)
    assert template.status_code == 200
    assert "nom,email,classe" in template.text


def test_grade_attribution_and_publication(client, teacher_headers):
    exam = _create_exam(client, teacher_headers)
    student = client.post(
        "/api/v1/students",
        json={"full_name": "Awa Traoré", "email": "awa.grade@example.com"},
        headers=teacher_headers,
    ).json()
    other = client.post(
        "/api/v1/students",
        json={"full_name": "Kofi Mensah", "email": "kofi.grade@example.com"},
        headers=teacher_headers,
    ).json()

    created = client.post(
        "/api/v1/grades",
        json={
            "exam_id": exam["id"],
            "student_id": student["id"],
            "scores": {"1": 8, "2": 9},
        },
        headers=teacher_headers,
    )
    assert created.status_code == 201, created.text
    grade = created.json()
    assert grade["total_score"] == 17
    assert grade["max_score"] == 20
    assert grade["percentage"] == 85
    assert grade["is_published"] is False

    overscore = client.post(
        "/api/v1/grades",
        json={"exam_id": exam["id"], "student_id": student["id"], "total_score": 25},
        headers=teacher_headers,
    )
    assert overscore.status_code == 422

    updated = client.patch(
        f"/api/v1/grades/{grade['id']}",
        json={"scores": {"1": 10, "2": 10}},
        headers=teacher_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["total_score"] == 20

    published = client.post(f"/api/v1/grades/{grade['id']}/publish", headers=teacher_headers)
    assert published.status_code == 200
    assert published.json()["grade"]["is_published"] is True
    assert published.json()["email_sent"] is False

    second = client.post(
        "/api/v1/grades",
        json={"exam_id": exam["id"], "student_id": other["id"], "total_score": 12},
        headers=teacher_headers,
    )
    assert second.status_code == 201
    bulk = client.post(
        "/api/v1/grades/publish-bulk",
        json={"grade_ids": [second.json()["id"]]},
        headers=teacher_headers,
    )
    assert bulk.status_code == 200
    assert bulk.json()["published"] == 1

    listed = client.get("/api/v1/grades", params={"exam_id": exam["id"]}, headers=teacher_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 2

    # Editing a published grade resets it to draft.
    edited = client.patch(
        f"/api/v1/grades/{grade['id']}",
        json={"total_score": 15},
        headers=teacher_headers,
    )
    assert edited.json()["is_published"] is False


def test_grades_are_private_to_owner(client, teacher_headers):
    from tests.conftest import register_user

    _other_user, other_headers = register_user(client, role="teacher")
    exam = _create_exam(client, teacher_headers)
    student = client.post(
        "/api/v1/students",
        json={"full_name": "Privé", "email": "private@example.com"},
        headers=teacher_headers,
    ).json()
    grade = client.post(
        "/api/v1/grades",
        json={"exam_id": exam["id"], "student_id": student["id"], "total_score": 5},
        headers=teacher_headers,
    )
    assert grade.status_code == 201
    forbidden = client.post(f"/api/v1/grades/{grade.json()['id']}/publish", headers=other_headers)
    assert forbidden.status_code == 403


def test_guest_invite_login(client):
    response = client.post("/api/v1/auth/guest", json={"full_name": "Prof Invité"})
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["access_token"]
    assert data["user"]["role"] == "teacher"
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "Prof Invité"
