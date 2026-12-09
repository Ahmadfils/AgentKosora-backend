def test_create_exam_computes_total(client, teacher_headers):
    payload = {
        "title": "Physique - Mécanique",
        "subject": "Physique",
        "questions": [
            {
                "text": "Énoncez la deuxième loi de Newton.",
                "correct_answer": "F = ma",
                "max_points": 2.5,
                "keywords": ["newton", "force"],
            },
            {
                "text": "Définissez l'accélération.",
                "correct_answer": "Variation de la vitesse par unité de temps.",
                "max_points": 1.5,
            },
        ],
    }
    response = client.post("/api/v1/exams", json=payload, headers=teacher_headers)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["total_points"] == 4.0
    assert data["question_count"] == 2
    assert all("correct_answer" not in question for question in data["questions"])


def test_get_exam_details(client, teacher_headers, sample_exam):
    response = client.get(f"/api/v1/exams/{sample_exam['id']}", headers=teacher_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == sample_exam["title"]
    assert len(data["questions"]) == 2
    assert data["questions"][0]["question_number"] == 1


def test_list_exams(client, teacher_headers, sample_exam):
    response = client.get(
        "/api/v1/exams", params={"subject": "Maths", "limit": 10}, headers=teacher_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert any(item["id"] == sample_exam["id"] for item in data["items"])


def test_unknown_exam_returns_404(client, teacher_headers):
    response = client.get("/api/v1/exams/missing-exam", headers=teacher_headers)
    assert response.status_code == 404


def test_other_teacher_cannot_delete_exam(client, sample_exam):
    from tests.conftest import register_user

    _, other_headers = register_user(client, role="teacher", email="other-teacher@example.com")
    response = client.delete(f"/api/v1/exams/{sample_exam['id']}", headers=other_headers)
    assert response.status_code == 403


def test_student_cannot_create_or_delete_exam(client, student_headers, sample_exam):
    payload = {
        "title": "Interdit",
        "subject": "Test",
        "questions": [{"text": "Q1", "max_points": 1}],
    }
    assert client.post("/api/v1/exams", json=payload, headers=student_headers).status_code == 403
    assert (
        client.delete(f"/api/v1/exams/{sample_exam['id']}", headers=student_headers).status_code
        == 403
    )


def test_owner_can_delete_exam(client, teacher_headers):
    payload = {
        "title": "À supprimer",
        "subject": "Test",
        "questions": [{"text": "Question unique", "max_points": 1}],
    }
    created = client.post("/api/v1/exams", json=payload, headers=teacher_headers)
    exam_id = created.json()["id"]
    assert client.delete(f"/api/v1/exams/{exam_id}", headers=teacher_headers).status_code == 204
    assert client.get(f"/api/v1/exams/{exam_id}", headers=teacher_headers).status_code == 404


def test_deleting_exam_cascades_related_rows(client, teacher_headers):
    from app.db.session import SessionLocal
    from app.models.correction import CorrectionResult
    from app.models.exam import Question

    payload = {
        "title": "Cascade",
        "subject": "Test",
        "questions": [{"text": "Question cascade", "max_points": 1, "correct_answer": "x"}],
    }
    exam = client.post("/api/v1/exams", json=payload, headers=teacher_headers).json()
    client.post(
        "/api/v1/corrections/single",
        json={
            "exam_id": exam["id"],
            "student_id": "cascade-student",
            "student_name": "Cascade",
            "extracted_text": "Question 1 : x",
        },
        headers=teacher_headers,
    )
    assert client.delete(f"/api/v1/exams/{exam['id']}", headers=teacher_headers).status_code == 204

    db = SessionLocal()
    try:
        assert db.query(Question).filter(Question.exam_id == exam["id"]).count() == 0
        assert (
            db.query(CorrectionResult).filter(CorrectionResult.exam_id == exam["id"]).count() == 0
        )
    finally:
        db.close()
