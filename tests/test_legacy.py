def test_legacy_paths_are_not_mounted_without_flag(client, sample_exam, teacher_headers):
    response = client.get(f"/mobile/exam/{sample_exam['id']}", headers=teacher_headers)
    assert response.status_code == 404


def test_v1_legacy_aliases_require_auth(client, sample_exam):
    response = client.get(f"/api/v1/mobile/exam/{sample_exam['id']}")
    assert response.status_code == 401


def test_v1_legacy_single_correction_shape(client, teacher_headers, sample_exam, correction_text):
    response = client.post(
        "/api/v1/mobile/correct/single",
        json={
            "exam_id": sample_exam["id"],
            "student_id": "legacy-student",
            "student_name": "Legacy",
            "extracted_text": correction_text,
        },
        headers=teacher_headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    expected_keys = {
        "success",
        "correction_id",
        "exam_id",
        "student_id",
        "student_name",
        "total_score",
        "max_score",
        "percentage",
        "grade",
        "corrections",
        "overall_feedback",
        "strengths",
        "areas_to_improve",
        "timestamp",
        "processing_time",
    }
    assert expected_keys.issubset(data)


def test_correction_auto_requires_auth(client):
    response = client.post(
        "/correction/auto",
        json={"subject": "Maths", "rubric": "affine ax b", "student_text": "ax + b"},
    )
    assert response.status_code == 401


def test_correction_auto_returns_score(client, teacher_headers):
    response = client.post(
        "/correction/auto",
        json={
            "subject": "Mathématiques",
            "rubric": "Une fonction affine s'écrit ax + b avec un coefficient directeur",
            "student_text": "Une fonction affine s'écrit ax + b, le coefficient directeur est a.",
        },
        headers=teacher_headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["max_score"] == 20.0
    assert 0 <= data["score"] <= 20
    assert data["source"] == "heuristic"
