"""Correction pipeline helpers shared by single, batch and legacy endpoints."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.scoring import grade_for
from app.mcp.server import mcp_server
from app.models.correction import CorrectionResult
from app.models.exam import Exam, Question
from app.schemas.correction import MCPCorrectionResult
from app.schemas.mobile import MobileCorrectionResponse


def utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def build_exam_context(exam: Exam, questions: list[Question]) -> dict[str, Any]:
    declared_total = float(exam.total_points or 0)
    computed_total = sum(float(question.max_points) for question in questions)
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "subject": exam.subject,
        "max_score": declared_total if declared_total > 0 else computed_total,
        "questions": [
            {
                "number": question.question_number,
                "text": question.text,
                "type": question.question_type,
                "max_points": float(question.max_points),
                "correct_answer": question.correct_answer or "",
                "keywords": list(question.keywords or []),
            }
            for question in questions
        ],
        "relevant_documents": [],
        "timestamp": utc_iso(),
    }


def run_pipeline(
    *,
    correction_id: str,
    exam_id: str,
    student_id: str,
    student_name: str,
    extracted_text: str,
    exam_context: dict[str, Any],
) -> MCPCorrectionResult:
    return mcp_server.process_correction(
        correction_id=correction_id,
        exam_id=exam_id,
        student_id=student_id,
        student_name=student_name,
        extracted_text=extracted_text,
        exam_context=exam_context,
    )


async def run_single_correction(
    db: Session,
    exam: Exam,
    *,
    student_id: str,
    student_name: str,
    extracted_text: str,
) -> MobileCorrectionResponse:
    questions = (
        db.query(Question)
        .filter(Question.exam_id == exam.id)
        .order_by(Question.question_number)
        .all()
    )
    if not questions:
        raise ValueError("Aucune question n'est définie pour cet examen")

    context = build_exam_context(exam, questions)
    result = await asyncio.to_thread(
        run_pipeline,
        correction_id=uuid.uuid4().hex,
        exam_id=exam.id,
        student_id=student_id,
        student_name=student_name,
        extracted_text=extracted_text,
        exam_context=context,
    )
    persist_result(
        db,
        result,
        extracted_text=extracted_text,
        exam_context=context,
    )
    db.commit()
    return to_mobile_response(result)


def persist_result(
    db: Session,
    result: MCPCorrectionResult,
    *,
    extracted_text: str,
    exam_context: dict[str, Any],
    batch_id: str | None = None,
    status: str = "completed",
) -> CorrectionResult:
    row = CorrectionResult(
        id=result.correction_id,
        batch_id=batch_id,
        exam_id=result.exam_id,
        student_id=result.student_id,
        student_name=result.student_name,
        extracted_text=(extracted_text or "")[:5000],
        exam_context=exam_context,
        corrections=[correction.model_dump() for correction in result.corrections],
        total_score=result.total_score,
        max_score=result.max_score,
        percentage=result.percentage,
        feedback=result.feedback,
        status=status,
        processing_time=result.processing_time,
    )
    db.add(row)
    return row


def apply_result(row: CorrectionResult, result: MCPCorrectionResult) -> None:
    row.corrections = [correction.model_dump() for correction in result.corrections]
    row.total_score = result.total_score
    row.max_score = result.max_score
    row.percentage = result.percentage
    row.feedback = result.feedback
    row.processing_time = result.processing_time
    row.status = "completed"
    row.error_message = None


def to_mobile_response(result: MCPCorrectionResult) -> MobileCorrectionResponse:
    strengths: list[str] = []
    improvements: list[str] = []
    corrections: list[dict[str, Any]] = []

    for correction in result.corrections:
        ratio = (
            correction.points_awarded / correction.max_points if correction.max_points > 0 else 0.0
        )
        if ratio >= 0.8:
            strengths.append(f"Question {correction.question_number}: {correction.feedback[:120]}")
        elif ratio <= 0.5:
            improvements.append(
                f"Question {correction.question_number}: {correction.feedback[:120]}"
            )

        corrections.append(
            {
                "question_number": correction.question_number,
                "question_text": (
                    correction.question_text[:100] + "..."
                    if len(correction.question_text) > 100
                    else correction.question_text
                ),
                "student_answer": (
                    correction.student_answer[:200] + "..."
                    if len(correction.student_answer) > 200
                    else correction.student_answer
                ),
                "points_awarded": correction.points_awarded,
                "max_points": correction.max_points,
                "feedback": correction.feedback,
            }
        )

    return MobileCorrectionResponse(
        success=True,
        correction_id=result.correction_id,
        exam_id=result.exam_id,
        student_id=result.student_id,
        student_name=result.student_name,
        total_score=result.total_score,
        max_score=result.max_score,
        percentage=result.percentage,
        grade=grade_for(result.percentage),
        corrections=corrections,
        overall_feedback=result.feedback,
        strengths=strengths[:3],
        areas_to_improve=improvements[:3],
        timestamp=utc_iso(),
        processing_time=result.processing_time,
    )
