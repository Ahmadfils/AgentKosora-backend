"""Exam endpoints (create, list, detail, delete, results)."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import ensure_exam_owner, get_current_user, require_roles
from app.db.session import get_db
from app.models.exam import Exam
from app.models.user import User
from app.schemas.exam import (
    ExamCreateRequest,
    ExamListResponse,
    ExamResponse,
    ExamResultsResponse,
)
from app.services.exam_service import (
    compute_exam_results,
    create_exam,
    exam_list_response,
    exam_to_response,
)

router = APIRouter(prefix="/exams", tags=["Exams"])


def get_exam_or_404(db: Session, exam_id: str) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Examen non trouvé")
    return exam


@router.post("", response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create(
    payload: ExamCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> ExamResponse:
    exam = create_exam(db, payload, created_by=user.id)
    return exam_to_response(exam)


@router.get("", response_model=ExamListResponse)
def list_exams(
    subject: str | None = Query(default=None, max_length=120),
    created_by: str | None = Query(default=None, max_length=36),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ExamListResponse:
    return exam_list_response(
        db, subject=subject, created_by=created_by, limit=limit, offset=offset
    )


@router.get("/{exam_id}", response_model=ExamResponse)
def get_exam(
    exam_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ExamResponse:
    return exam_to_response(get_exam_or_404(db, exam_id))


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam(
    exam_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> Response:
    exam = get_exam_or_404(db, exam_id)
    ensure_exam_owner(user, exam.created_by)
    db.delete(exam)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{exam_id}/results", response_model=ExamResultsResponse)
def exam_results(
    exam_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> ExamResultsResponse:
    exam = get_exam_or_404(db, exam_id)
    ensure_exam_owner(user, exam.created_by)
    return compute_exam_results(db, exam.id)
