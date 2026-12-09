"""Exam creation and read/aggregate helpers."""

import logging

from sqlalchemy.orm import Session

from app.config import settings
from app.core.rag import rag_store
from app.core.scoring import grade_distribution, summarize_scores
from app.models.correction import CorrectionResult
from app.models.exam import Exam, Question
from app.schemas.exam import (
    ExamCreateRequest,
    ExamListResponse,
    ExamResponse,
    ExamResultsResponse,
    ExamSummary,
    QuestionOut,
)
from app.schemas.mobile import StudentCorrectionHistory

logger = logging.getLogger(__name__)


def create_exam(db: Session, payload: ExamCreateRequest, created_by: str) -> Exam:
    exam = Exam(
        title=payload.title,
        subject=payload.subject,
        description=payload.description,
        total_points=sum(float(question.max_points) for question in payload.questions),
        created_by=created_by,
    )

    used_numbers: set[int] = set()
    for index, question in enumerate(payload.questions):
        number = question.question_number or (index + 1)
        while number in used_numbers:
            number += 1
        used_numbers.add(number)
        exam.questions.append(
            Question(
                question_number=number,
                text=question.text,
                question_type=question.type.value,
                correct_answer=question.correct_answer,
                max_points=question.max_points,
                keywords=question.keywords or [],
            )
        )

    db.add(exam)
    db.commit()
    db.refresh(exam)

    if settings.RAG_ENABLED:
        try:
            rag_store.add_exam_questions(
                exam.id,
                [
                    {
                        "number": question.question_number,
                        "text": question.text,
                        "type": question.question_type,
                        "max_points": question.max_points,
                    }
                    for question in exam.questions
                ],
            )
        except Exception as exc:  # pragma: no cover - optional dependency
            logger.warning("Could not index exam %s in RAG: %s", exam.id, exc)

    return exam


def question_to_out(question: Question) -> QuestionOut:
    return QuestionOut(
        id=question.id,
        question_number=question.question_number,
        text=question.text,
        type=question.question_type,
        max_points=question.max_points,
        keywords=question.keywords,
    )


def exam_to_response(exam: Exam) -> ExamResponse:
    questions = list(exam.questions)
    return ExamResponse(
        id=exam.id,
        title=exam.title,
        subject=exam.subject,
        description=exam.description,
        total_points=exam.total_points,
        question_count=len(questions),
        created_by=exam.created_by,
        created_at=exam.created_at.isoformat() if exam.created_at else None,
        questions=[question_to_out(question) for question in questions],
    )


def exam_to_summary(exam: Exam) -> ExamSummary:
    return ExamSummary(
        id=exam.id,
        title=exam.title,
        subject=exam.subject,
        description=exam.description,
        total_points=exam.total_points,
        created_by=exam.created_by,
        created_at=exam.created_at.isoformat() if exam.created_at else None,
    )


def exam_list_response(
    db: Session,
    *,
    subject: str | None,
    created_by: str | None,
    limit: int,
    offset: int,
) -> ExamListResponse:
    query = db.query(Exam)
    if subject:
        query = query.filter(Exam.subject.ilike(f"%{subject}%"))
    if created_by:
        query = query.filter(Exam.created_by == created_by)
    total = query.count()
    exams = query.order_by(Exam.created_at.desc()).offset(offset).limit(limit).all()
    return ExamListResponse(
        items=[exam_to_summary(exam) for exam in exams],
        total=total,
        limit=limit,
        offset=offset,
    )


def compute_exam_results(db: Session, exam_id: str) -> ExamResultsResponse:
    rows = (
        db.query(CorrectionResult.percentage)
        .filter(
            CorrectionResult.exam_id == exam_id,
            CorrectionResult.status == "completed",
        )
        .all()
    )
    scores = [float(row[0]) for row in rows if row[0] is not None]
    summary = summarize_scores(scores)
    return ExamResultsResponse(
        exam_id=exam_id,
        total_copies=len(rows),
        average_score=summary["average"],
        highest_score=summary["highest"],
        lowest_score=summary["lowest"],
        stats=grade_distribution(scores),
    )


def student_history(
    db: Session,
    student_id: str,
    limit: int,
    teacher_id: str | None = None,
) -> list[StudentCorrectionHistory]:
    from app.core.scoring import grade_for

    query = (
        db.query(CorrectionResult, Exam.title)
        .join(Exam, Exam.id == CorrectionResult.exam_id)
        .filter(
            CorrectionResult.student_id == student_id,
            CorrectionResult.status == "completed",
        )
    )
    if teacher_id:
        query = query.filter(Exam.created_by == teacher_id)

    rows = query.order_by(CorrectionResult.created_at.desc()).limit(limit).all()
    history: list[StudentCorrectionHistory] = []
    for correction, exam_title in rows:
        percentage = float(correction.percentage or 0.0)
        feedback = correction.feedback
        history.append(
            StudentCorrectionHistory(
                correction_id=correction.id,
                exam_id=correction.exam_id,
                exam_title=exam_title,
                total_score=float(correction.total_score or 0.0),
                max_score=float(correction.max_score or 0.0),
                percentage=percentage,
                grade=grade_for(percentage),
                feedback=(feedback[:200] + "..." if feedback and len(feedback) > 200 else feedback),
                corrected_at=correction.created_at.isoformat() if correction.created_at else None,
            )
        )
    return history
