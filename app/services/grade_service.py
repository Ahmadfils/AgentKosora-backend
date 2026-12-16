"""Grade attribution and publishing services."""

from sqlalchemy.orm import Session

from app.core.email import send_grade_published_email
from app.db.base import utcnow
from app.models.exam import Exam, Question
from app.models.grade import Grade
from app.models.student import Student
from app.schemas.grade import GradeOut


def compute_max_score(db: Session, exam: Exam) -> float:
    total = (
        db.query(Question)
        .filter(Question.exam_id == exam.id)
        .with_entities(Question.max_points)
        .all()
    )
    computed = sum(float(row[0] or 0.0) for row in total)
    if computed > 0:
        return computed
    return float(exam.total_points or 0.0)


def _normalize_scores(scores: dict[str, float] | None) -> dict[str, float] | None:
    if scores is None:
        return None
    return {str(key): round(float(value), 2) for key, value in scores.items()}


def _apply_points(
    grade: Grade,
    *,
    scores: dict[str, float] | None,
    total_score: float | None,
    max_score: float,
) -> None:
    normalized = _normalize_scores(scores)
    if normalized is not None:
        grade.scores = normalized
        computed = sum(normalized.values())
    elif total_score is not None:
        computed = float(total_score)
    elif grade.scores:
        computed = sum(float(value) for value in grade.scores.values())
    else:
        computed = float(grade.total_score or 0.0)

    if computed < 0:
        raise ValueError("Le score ne peut pas être négatif")
    if max_score > 0 and computed > max_score + 1e-6:
        raise ValueError(f"Le score ({computed:g}) dépasse le barème ({max_score:g})")

    grade.total_score = round(computed, 2)
    grade.max_score = round(max_score, 2)
    grade.percentage = round((grade.total_score / max_score) * 100.0, 2) if max_score > 0 else 0.0
    # Any score change requires a fresh publication.
    grade.is_published = False
    grade.published_at = None
    grade.email_sent_at = None


def upsert_grade(
    db: Session,
    *,
    owner_id: str,
    exam: Exam,
    student: Student,
    scores: dict[str, float] | None,
    total_score: float | None,
) -> Grade:
    max_score = compute_max_score(db, exam)
    grade = db.query(Grade).filter(Grade.exam_id == exam.id, Grade.student_id == student.id).first()
    if grade is None:
        grade = Grade(
            exam_id=exam.id,
            student_id=student.id,
            owner_id=owner_id,
            total_score=0.0,
            max_score=max_score,
            percentage=0.0,
        )
        db.add(grade)
    _apply_points(grade, scores=scores, total_score=total_score, max_score=max_score)
    db.commit()
    db.refresh(grade)
    return grade


def update_grade_points(
    db: Session,
    grade: Grade,
    *,
    max_score: float,
    scores: dict[str, float] | None,
    total_score: float | None,
) -> Grade:
    _apply_points(grade, scores=scores, total_score=total_score, max_score=max_score)
    db.commit()
    db.refresh(grade)
    return grade


def grade_to_out(grade: Grade, student: Student | None) -> GradeOut:
    return GradeOut(
        id=grade.id,
        exam_id=grade.exam_id,
        student_id=grade.student_id,
        student_name=student.full_name if student else None,
        student_email=student.email if student else None,
        scores=grade.scores,
        total_score=grade.total_score,
        max_score=grade.max_score,
        percentage=grade.percentage,
        is_published=grade.is_published,
        published_at=grade.published_at,
        email_sent_at=grade.email_sent_at,
        created_at=grade.created_at,
        updated_at=grade.updated_at,
    )


def publish_grade(
    db: Session, grade: Grade, exam: Exam, student: Student | None
) -> tuple[Grade, bool]:
    now = utcnow()
    grade.is_published = True
    grade.published_at = grade.published_at or now
    email_sent = False
    if student and student.email:
        email_sent = send_grade_published_email(
            to_email=student.email,
            student_name=student.full_name,
            exam_title=exam.title,
            subject_name=exam.subject,
            total_score=grade.total_score,
            max_score=grade.max_score,
            percentage=grade.percentage,
        )
        if email_sent:
            grade.email_sent_at = now
    db.commit()
    db.refresh(grade)
    return grade, email_sent
