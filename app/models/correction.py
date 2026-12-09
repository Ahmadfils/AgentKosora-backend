"""Stored correction results."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class CorrectionResult(Base):
    __tablename__ = "correction_results"
    __table_args__ = (
        Index("ix_correction_results_exam_status", "exam_id", "status"),
        Index("ix_correction_results_student_created", "student_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: uuid.uuid4().hex)
    batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("correction_batches.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    exam_id: Mapped[str] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), index=True, nullable=False
    )
    student_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    student_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    exam_context: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    corrections: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)

    total_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_time: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
