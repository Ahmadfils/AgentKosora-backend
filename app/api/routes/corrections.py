"""Correction endpoints: single copy, batches, history."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ensure_exam_owner, get_current_user, require_roles
from app.db.session import get_db
from app.models.batch import CorrectionBatch
from app.models.exam import Exam
from app.models.user import User
from app.schemas.mobile import (
    BatchEnqueueResponse,
    BatchStatusResponse,
    BulkCorrectionRequest,
    MobileCorrectionRequest,
    MobileCorrectionResponse,
    StudentCorrectionHistory,
)
from app.services.batch_service import (
    batch_to_response,
    create_batch,
    retry_batch,
    run_batch,
)
from app.services.correction_service import run_single_correction, utc_iso
from app.services.exam_service import student_history

router = APIRouter(prefix="/corrections", tags=["Corrections"])


def _get_owned_exam(db: Session, exam_id: str, user: User) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Examen non trouvé")
    ensure_exam_owner(user, exam.created_by)
    return exam


def _get_owned_batch(db: Session, batch_id: str, user: User) -> CorrectionBatch:
    batch = db.get(CorrectionBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Lot de correction non trouvé")
    if user.role != "admin" and batch.created_by != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé à ce lot")
    return batch


@router.post("/single", response_model=MobileCorrectionResponse)
async def correct_single(
    payload: MobileCorrectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> MobileCorrectionResponse:
    exam = _get_owned_exam(db, payload.exam_id, user)
    try:
        return await run_single_correction(
            db,
            exam,
            student_id=payload.student_id,
            student_name=payload.student_name,
            extracted_text=payload.extracted_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/batch", response_model=BatchEnqueueResponse)
def correct_batch(
    payload: BulkCorrectionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> BatchEnqueueResponse:
    exam = _get_owned_exam(db, payload.exam_id, user)
    batch = create_batch(db, exam, user.id, payload.student_copies)
    background_tasks.add_task(run_batch, batch.id)
    return BatchEnqueueResponse(
        batch_id=batch.id,
        message=f"Correction de {len(payload.student_copies)} copies lancée en arrière-plan",
        status="processing",
        timestamp=utc_iso(),
    )


@router.get("/batches/{batch_id}", response_model=BatchStatusResponse)
def get_batch(
    batch_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> BatchStatusResponse:
    batch = _get_owned_batch(db, batch_id, user)
    return batch_to_response(db, batch)


@router.post("/batches/{batch_id}/retry", response_model=BatchEnqueueResponse)
def retry_batch_endpoint(
    batch_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("teacher", "admin")),
) -> BatchEnqueueResponse:
    batch = _get_owned_batch(db, batch_id, user)
    if batch.status in {"pending", "processing"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce lot est déjà en cours de traitement",
        )
    if batch.status == "completed" and batch.failed == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Aucune copie en échec à relancer",
        )
    retry_batch(db, batch)
    background_tasks.add_task(run_batch, batch.id)
    return BatchEnqueueResponse(
        batch_id=batch.id,
        message="Nouvelles tentatives lancées pour les copies en échec",
        status="processing",
        timestamp=utc_iso(),
    )


@router.get("/history/{student_id}", response_model=list[StudentCorrectionHistory])
def history(
    student_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[StudentCorrectionHistory]:
    teacher_id = None
    if user.role == "admin":
        teacher_id = None
    elif user.role == "teacher":
        teacher_id = user.id
    elif user.id != student_id:
        raise HTTPException(status_code=403, detail="Accès refusé à cet historique")

    return student_history(db, student_id, limit=limit, teacher_id=teacher_id)
