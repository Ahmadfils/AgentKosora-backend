"""Grade attribution and publishing schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GradeUpsertRequest(BaseModel):
    exam_id: str = Field(min_length=1, max_length=36)
    student_id: str = Field(min_length=1, max_length=36)
    # Per-question points keyed by question number ("1", "2", ...).
    scores: dict[str, float] | None = None
    total_score: float | None = Field(default=None, ge=0)


class GradeUpdateRequest(BaseModel):
    scores: dict[str, float] | None = None
    total_score: float | None = Field(default=None, ge=0)


class GradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    exam_id: str
    student_id: str
    student_name: str | None = None
    student_email: str | None = None
    scores: dict[str, float] | None = None
    total_score: float
    max_score: float
    percentage: float
    is_published: bool
    published_at: datetime | None = None
    email_sent_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class GradeListResponse(BaseModel):
    items: list[GradeOut]
    total: int


class PublishRequest(BaseModel):
    grade_ids: list[str] = Field(min_length=1, max_length=500)


class PublishResultItem(BaseModel):
    grade: GradeOut
    email_sent: bool


class PublishResponse(BaseModel):
    published: int
    emails_sent: int
    results: list[PublishResultItem]
