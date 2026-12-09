def _single_payload(exam_id: str, student_id: str, text: str) -> dict:
    return {
        "exam_id": exam_id,
        "student_id": student_id,
        "student_name": "Copie Test",
        "extracted_text": text,
    }


def test_single_correction_returns_mobile_shape(
    client, teacher_headers, sample_exam, correction_text
):
    response = client.post(
        "/api/v1/corrections/single",
        json=_single_payload(sample_exam["id"], "external-student-1", correction_text),
        headers=teacher_headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["success"] is True
    assert len(data["corrections"]) == 2
    assert data["max_score"] == sample_exam["total_points"]
    assert 0 <= data["percentage"] <= 100
    assert data["grade"] in {"A", "B", "C", "D", "F"}
    assert data["overall_feedback"]
    assert isinstance(data["strengths"], list)
    assert isinstance(data["areas_to_improve"], list)


def test_student_cannot_submit_correction(client, student_headers, sample_exam, correction_text):
    response = client.post(
        "/api/v1/corrections/single",
        json=_single_payload(sample_exam["id"], "external-student-1", correction_text),
        headers=student_headers,
    )
    assert response.status_code == 403


def test_correction_requires_owned_exam(client, sample_exam, correction_text):
    from tests.conftest import register_user

    _, other_headers = register_user(client, role="teacher", email="corrector@example.com")
    response = client.post(
        "/api/v1/corrections/single",
        json=_single_payload(sample_exam["id"], "external-student-2", correction_text),
        headers=other_headers,
    )
    assert response.status_code == 403


def test_history_is_visible_to_owning_teacher(
    client, teacher_headers, sample_exam, correction_text
):
    client.post(
        "/api/v1/corrections/single",
        json=_single_payload(sample_exam["id"], "history-student", correction_text),
        headers=teacher_headers,
    )
    response = client.get("/api/v1/corrections/history/history-student", headers=teacher_headers)
    assert response.status_code == 200
    history = response.json()
    assert history and history[0]["exam_id"] == sample_exam["id"]


def test_student_history_is_self_only(
    client, teacher_headers, student_headers, student_id, sample_exam, correction_text
):
    client.post(
        "/api/v1/corrections/single",
        json=_single_payload(sample_exam["id"], student_id, correction_text),
        headers=teacher_headers,
    )
    own = client.get(f"/api/v1/corrections/history/{student_id}", headers=student_headers)
    assert own.status_code == 200
    assert own.json()

    forbidden = client.get("/api/v1/corrections/history/someone-else", headers=student_headers)
    assert forbidden.status_code == 403


def test_exam_results_statistics(client, teacher_headers, sample_exam, correction_text):
    client.post(
        "/api/v1/corrections/single",
        json=_single_payload(sample_exam["id"], "stats-student", correction_text),
        headers=teacher_headers,
    )
    response = client.get(f"/api/v1/exams/{sample_exam['id']}/results", headers=teacher_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_copies"] >= 1
    assert 0 <= data["average_score"] <= 100
    assert set(data["stats"]) == {"A", "B", "C", "D", "F"}
