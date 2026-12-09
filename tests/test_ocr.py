import asyncio
import io

import pytest
from starlette.datastructures import Headers, UploadFile

from app.config import settings
from app.core.ocr import (
    InvalidUploadError,
    OCRUnavailableError,
    _read_limited,
    extract_text_from_bytes,
)


def test_unsupported_file_type_is_rejected():
    with pytest.raises(InvalidUploadError):
        extract_text_from_bytes(b"plain text content", "notes.txt")


def test_empty_upload_is_rejected():
    with pytest.raises(InvalidUploadError):
        extract_text_from_bytes(b"", "empty.png")


def test_read_limited_enforces_max_size(monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE", 10)
    upload = UploadFile(file=io.BytesIO(b"x" * 100), filename="big.png", headers=Headers({}))
    with pytest.raises(InvalidUploadError):
        asyncio.run(_read_limited(upload))


def test_scan_endpoint_returns_extracted_text(client, teacher_headers, monkeypatch):
    async def fake_extract(file):
        return "Question 1 : Une réponse suffisamment longue pour être acceptée."

    monkeypatch.setattr("app.api.routes.scans.extract_text_from_upload", fake_extract)
    response = client.post(
        "/api/v1/scans/ocr",
        files={"file": ("copy.png", b"fake-bytes", "image/png")},
        headers=teacher_headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["success"] is True
    assert data["question_count"] >= 1
    assert data["text_length"] > 10


def test_scan_endpoint_rejects_insufficient_text(client, teacher_headers, monkeypatch):
    async def fake_extract(file):
        return "court"

    monkeypatch.setattr("app.api.routes.scans.extract_text_from_upload", fake_extract)
    response = client.post(
        "/api/v1/scans/ocr",
        files={"file": ("copy.png", b"fake-bytes", "image/png")},
        headers=teacher_headers,
    )
    assert response.status_code == 400


def test_scan_endpoint_reports_missing_tesseract(client, teacher_headers, monkeypatch):
    async def fake_extract(file):
        raise OCRUnavailableError("Tesseract introuvable")

    monkeypatch.setattr("app.api.routes.scans.extract_text_from_upload", fake_extract)
    response = client.post(
        "/api/v1/scans/ocr",
        files={"file": ("copy.png", b"fake-bytes", "image/png")},
        headers=teacher_headers,
    )
    assert response.status_code == 503


def test_scan_requires_authentication(client):
    response = client.post(
        "/api/v1/scans/ocr",
        files={"file": ("copy.png", b"fake-bytes", "image/png")},
    )
    assert response.status_code == 401
