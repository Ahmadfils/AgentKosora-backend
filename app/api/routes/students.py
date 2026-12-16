"""Student roster endpoints (create, list, update, delete, bulk import, template)."""

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.student import Student
from app.models.user import User
from app.schemas.student import (
    StudentCreate,
    StudentImportRequest,
    StudentImportResponse,
    StudentListResponse,
    StudentOut,
    StudentUpdate,
)
from app.services.student_service import (
    create_student,
    import_students,
    list_students,
    update_student,
)

router = APIRouter(prefix="/students", tags=["Students"])

TEMPLATE_HEADERS = ["nom", "email", "classe"]
TEMPLATE_ROWS = [
    ["Amina Diallo", "amina.diallo@example.com", "Terminale A"],
    ["Kofi Mensah", "kofi.mensah@example.com", "Terminale B"],
]


def _get_owned_student(db: Session, student_id: str, user: User) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Étudiant non trouvé")
    if user.role != "admin" and student.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé à cet étudiant")
    return student


@router.get("", response_model=StudentListResponse)
def list_(
    search: str | None = Query(default=None, max_length=120),
    favorites_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StudentListResponse:
    items = list_students(db, user.id, search=search, favorites_only=favorites_only)
    return StudentListResponse(
        items=[StudentOut.model_validate(student) for student in items],
        total=len(items),
    )


@router.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
def create(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StudentOut:
    email = payload.email.strip().lower()
    exists = db.query(Student).filter(Student.owner_id == user.id, Student.email == email).first()
    if exists:
        raise HTTPException(status_code=409, detail="Cet étudiant existe déjà")
    try:
        student = create_student(db, user.id, payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Cet étudiant existe déjà") from None
    return StudentOut.model_validate(student)


@router.post("/import", response_model=StudentImportResponse)
def import_(
    payload: StudentImportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StudentImportResponse:
    return import_students(db, user.id, payload.students)


@router.get("/template.csv", response_class=Response)
def template(user: User = Depends(get_current_user)) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(TEMPLATE_HEADERS)
    writer.writerows(TEMPLATE_ROWS)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="agentkosora-etudiants-modele.csv"'},
    )


@router.patch("/{student_id}", response_model=StudentOut)
def update(
    student_id: str,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StudentOut:
    student = _get_owned_student(db, student_id, user)
    if payload.email is not None:
        email = payload.email.strip().lower()
        conflict = (
            db.query(Student)
            .filter(
                Student.owner_id == student.owner_id,
                Student.email == email,
                Student.id != student.id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(status_code=409, detail="Cet email est déjà utilisé")
    try:
        student = update_student(db, student, payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Cet email est déjà utilisé") from None
    return StudentOut.model_validate(student)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    student_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    student = _get_owned_student(db, student_id, user)
    db.delete(student)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
