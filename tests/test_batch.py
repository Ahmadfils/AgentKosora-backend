import time


def _wait_for_batch(client, batch_id: str, headers: dict, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/corrections/batches/{batch_id}", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        if data["status"] not in {"pending", "processing"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Batch {batch_id} did not finish in time")


def test_batch_correction_completes(client, teacher_headers, sample_exam, correction_text):
    payload = {
        "exam_id": sample_exam["id"],
        "student_copies": [
            {"student_name": "Alice", "extracted_text": correction_text},
            {
                "student_name": "Bob",
                "student_id": "bob-external",
                "extracted_text": correction_text,
            },
        ],
    }
    response = client.post("/api/v1/corrections/batch", json=payload, headers=teacher_headers)
    assert response.status_code == 200, response.text
    batch_id = response.json()["batch_id"]

    status = _wait_for_batch(client, batch_id, teacher_headers)
    assert status["total"] == 2
    assert status["processed"] == 2
    assert status["failed"] == 0
    assert status["status"] == "completed"
    assert len(status["results"]) == 2
    assert all(result["status"] == "completed" for result in status["results"])


def test_batch_retry_rejects_running_batch(client, teacher_headers, sample_exam, correction_text):
    response = client.post(
        "/api/v1/corrections/batch",
        json={
            "exam_id": sample_exam["id"],
            "student_copies": [{"student_name": "Solo", "extracted_text": correction_text}],
        },
        headers=teacher_headers,
    )
    batch_id = response.json()["batch_id"]
    _wait_for_batch(client, batch_id, teacher_headers)

    retry = client.post(f"/api/v1/corrections/batches/{batch_id}/retry", headers=teacher_headers)
    assert retry.status_code == 409


def test_other_teacher_cannot_read_batch(client, teacher_headers, sample_exam, correction_text):
    from tests.conftest import register_user

    response = client.post(
        "/api/v1/corrections/batch",
        json={
            "exam_id": sample_exam["id"],
            "student_copies": [{"student_name": "Solo", "extracted_text": correction_text}],
        },
        headers=teacher_headers,
    )
    batch_id = response.json()["batch_id"]
    _wait_for_batch(client, batch_id, teacher_headers)

    _, other_headers = register_user(client, role="teacher", email="batch-spy@example.com")
    forbidden = client.get(f"/api/v1/corrections/batches/{batch_id}", headers=other_headers)
    assert forbidden.status_code == 403
