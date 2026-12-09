"""Exam schemas (create, read, list, stats)."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class QuestionType(StrEnum):
    ESSAY = "essay"
    MULTIPLE_CHOICE = "multiple_choice"
    TRUE_FALSE = "true_false"
    SHORT_ANSWER = "short_answer"
    CALCULATION = "calculation"


class QuestionCreate(BaseModel):
    question_number: int | None = Field(default=None, ge=1, le=999)
    text: str = Field(min_length=1, max_length=5000)
    type: QuestionType = QuestionType.ESSAY
    correct_answer: str = Field(default="", max_length=5000)
    max_points: float = Field(default=1.0, gt=0, le=100)
    keywords: list[str] | None = Field(default=None, max_length=50)


class ExamCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    subject: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    questions: list[QuestionCreate] = Field(min_length=1, max_length=200)
    # Accepted for legacy mobile clients; the authenticated user always wins.
    teacher_id: str | None = None


class QuestionOut(BaseModel):
    id: str
    question_number: int
    text: str
    type: str
    max_points: float
    keywords: list[str] | None = None


class ExamResponse(BaseModel):
    id: str
    title: str
    subject: str
    description: str | None = None
    total_points: float
    question_count: int
    created_by: str
    created_at: str | None = None
    questions: list[QuestionOut] = Field(default_factory=list)


class ExamSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    subject: str
    description: str | None = None
    total_points: float
    created_by: str
    created_at: str | None = None


class ExamListResponse(BaseModel):
    items: list[ExamSummary]
    total: int
    limit: int
    offset: int


class ExamResultsResponse(BaseModel):
    exam_id: str
    total_copies: int
    average_score: float
    highest_score: float
    lowest_score: float
    stats: dict[str, int] = Field(default_factory=dict)


class ExamStats(BaseModel):
    """Internal convenience container for aggregate computations."""

    scores: list[float]
    stats: dict[str, Any] = Field(default_factory=dict)
