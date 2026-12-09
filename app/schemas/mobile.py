"""Mobile-facing response schemas.

These shapes are preserved from the original backend so the Android client can
adopt them without changes.
"""

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.exam import QuestionType


class MobileCorrectionRequest(BaseModel):
    exam_id: str = Field(min_length=1, max_length=36)
    student_id: str = Field(min_length=1, max_length=36)
    student_name: str = Field(min_length=1, max_length=255)
    extracted_text: str = Field(min_length=1, max_length=100_000)
    metadata: dict[str, Any] | None = None


class ScanResponse(BaseModel):
    scan_id: str
    success: bool
    extracted_text: str
    text_length: int
    question_count: int
    exam_info: dict[str, Any] | None = None
    timestamp: str


class MobileCorrectionResponse(BaseModel):
    success: bool
    correction_id: str
    exam_id: str
    student_id: str
    student_name: str

    total_score: float
    max_score: float
    percentage: float
    grade: str

    corrections: list[dict[str, Any]] = Field(default_factory=list)
    overall_feedback: str = ""
    strengths: list[str] = Field(default_factory=list)
    areas_to_improve: list[str] = Field(default_factory=list)

    timestamp: str
    processing_time: float | None = None


class StudentCopyRequest(BaseModel):
    student_id: str | None = Field(default=None, max_length=36)
    student_name: str = Field(min_length=1, max_length=255)
    extracted_text: str = Field(min_length=1, max_length=100_000)


class BulkCorrectionRequest(BaseModel):
    exam_id: str = Field(min_length=1, max_length=36)
    student_copies: list[StudentCopyRequest] = Field(min_length=1, max_length=200)


class StudentCorrectionHistory(BaseModel):
    correction_id: str
    exam_id: str
    exam_title: str
    total_score: float
    max_score: float
    percentage: float
    grade: str
    feedback: str | None = None
    corrected_at: str | None = None


class BatchEnqueueResponse(BaseModel):
    success: bool = True
    batch_id: str
    message: str
    status: str
    timestamp: str


class BatchResultItem(BaseModel):
    correction_id: str
    student_id: str
    student_name: str | None = None
    status: str
    total_score: float | None = None
    max_score: float | None = None
    percentage: float | None = None
    error_message: str | None = None


class BatchStatusResponse(BaseModel):
    batch_id: str
    exam_id: str
    status: str
    total: int
    processed: int
    failed: int
    error_message: str | None = None
    results: list[BatchResultItem] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None


# Re-exported for convenience in legacy clients.
__all__ = ["QuestionType"]
