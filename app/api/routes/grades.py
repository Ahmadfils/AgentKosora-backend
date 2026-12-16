"""Grade attribution and publication endpoints (single and bulk)."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.exam import Exam
from app.models.grade import Grade
from app.models.student import Student
from app.models.user import User
from app.schemas.grade import (
    GradeListResponse,
    GradeOut,
    GradeUpdateRequest,
    GradeUpsertRequest,
    PublishRequest,
    PublishResponse,
    PublishResultItem,
)
from app.services.grade_service import (
    compute_max_score,
    grade_to_out,
    publish_grade,
    update_grade_points,
    upsert_grade,
)

router = APIRouter(prefix="/grades", tags=["Grades"])


def _owned_exam(db: Session, exam_id: str, user: User) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Examen non trouvé")
    if user.role != "admin" and exam.created_by != user.id:
        raise HTTPException(status_code=403, detail="Vous n'avez pas accès à cet examen")
    return exam


def _owned_student(db: Session, student_id: str, user: User) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Étudiant non trouvé")
    if user.role != "admin" and student.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé à cet étudiant")
    return student


def _owned_grade(db: Session, grade_id: str, user: User) -> Grade:
    grade = db.get(Grade, grade_id)
    if grade is None:
        raise HTTPException(status_code=404, detail="Note non trouvée")
    if user.role != "admin" and grade.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé à cette note")
    return grade


@router.get("", response_model=GradeListResponse)
def list_grades(
    exam_id: str | None = Query(default=None, max_length=36),
    student_id: str | None = Query(default=None, max_length=36),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GradeListResponse:
    if user.role == "student":
        if not student_id or student_id != user.id:
            raise HTTPException(status_code=403, detail="Accès refusé")
        grades = (
            db.query(Grade)
            .filter(Grade.student_id == student_id, Grade.is_published.is_(True))
            .order_by(Grade.updated_at.desc())
            .all()
        )
    else:
        query = db.query(Grade)
        if user.role != "admin":
            query = query.filter(Grade.owner_id == user.id)
        if exam_id:
            query = query.filter(Grade.exam_id == exam_id)
        if student_id:
            query = query.filter(Grade.student_id == student_id)
        grades = query.order_by(Grade.updated_at.desc()).all()

    students = {
        student.id: student
        for student in db.query(Student)
        .filter(Student.id.in_([grade.student_id for grade in grades] or [""]))
        .all()
    }
    items = [grade_to_out(grade, students.get(grade.student_id)) for grade in grades]
    return GradeListResponse(items=items, total=len(items))


@router.post("", response_model=GradeOut, status_code=status.HTTP_201_CREATED)
def upsert(
    payload: GradeUpsertRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GradeOut:
    if user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux professeurs")
    exam = _owned_exam(db, payload.exam_id, user)
    student = _owned_student(db, payload.student_id, user)
    try:
        grade = upsert_grade(
            db,
            owner_id=user.id,
            exam=exam,
            student=student,
            scores=payload.scores,
            total_score=payload.total_score,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return grade_to_out(grade, student)


@router.patch("/{grade_id}", response_model=GradeOut)
def update(
    grade_id: str,
    payload: GradeUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GradeOut:
    if user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux professeurs")
    grade = _owned_grade(db, grade_id, user)
    exam = _owned_exam(db, grade.exam_id, user)
    try:
        grade = update_grade_points(
            db,
            grade,
            max_score=compute_max_score(db, exam),
            scores=payload.scores,
            total_score=payload.total_score,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    student = db.get(Student, grade.student_id)
    return grade_to_out(grade, student)


@router.delete("/{grade_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    grade_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    if user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux professeurs")
    grade = _owned_grade(db, grade_id, user)
    db.delete(grade)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{grade_id}/publish", response_model=PublishResultItem)
def publish_one(
    grade_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PublishResultItem:
    if user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux professeurs")
    grade = _owned_grade(db, grade_id, user)
    exam = _owned_exam(db, grade.exam_id, user)
    student = db.get(Student, grade.student_id)
    grade, email_sent = publish_grade(db, grade, exam, student)
    return PublishResultItem(grade=grade_to_out(grade, student), email_sent=email_sent)


@router.post("/publish-bulk", response_model=PublishResponse)
def publish_bulk(
    payload: PublishRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PublishResponse:
    if user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux professeurs")
    results: list[PublishResultItem] = []
    emails_sent = 0
    seen: set[str] = set()
    for grade_id in payload.grade_ids:
        if grade_id in seen:
            continue
        seen.add(grade_id)
        grade = _owned_grade(db, grade_id, user)
        exam = _owned_exam(db, grade.exam_id, user)
        student = db.get(Student, grade.student_id)
        grade, email_sent = publish_grade(db, grade, exam, student)
        emails_sent += 1 if email_sent else 0
        results.append(PublishResultItem(grade=grade_to_out(grade, student), email_sent=email_sent))
    return PublishResponse(published=len(results), emails_sent=emails_sent, results=results)


@router.post("/exam/{exam_id}/publish-all", response_model=PublishResponse)
def publish_exam(
    exam_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PublishResponse:
    if user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux professeurs")
    exam = _owned_exam(db, exam_id, user)
    grades = (
        db.query(Grade)
        .filter(Grade.exam_id == exam.id, Grade.is_published.is_(False))
        .order_by(Grade.updated_at)
        .all()
    )
    results: list[PublishResultItem] = []
    emails_sent = 0
    for grade in grades:
        student = db.get(Student, grade.student_id)
        updated, email_sent = publish_grade(db, grade, exam, student)
        emails_sent += 1 if email_sent else 0
        results.append(
            PublishResultItem(grade=grade_to_out(updated, student), email_sent=email_sent)
        )
    return PublishResponse(published=len(results), emails_sent=emails_sent, results=results)
