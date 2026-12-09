"""Legacy mobile aliases preserving the original paths and response shapes.

Mounted under ``/api/v1/mobile`` (authentication required unless LEGACY_COMPAT is
enabled). When ``LEGACY_COMPAT=true`` the same router is also mounted at
``/mobile`` without requiring authentication, for early local demos.
"""

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import ensure_exam_owner, get_optional_user
from app.api.routes.scans import run_scan
from app.config import settings
from app.db.session import get_db
from app.models.batch import CorrectionBatch
from app.models.exam import Exam
from app.models.user import User
from app.schemas.exam import ExamCreateRequest, ExamResponse, ExamResultsResponse
from app.schemas.mobile import (
    BatchEnqueueResponse,
    BatchStatusResponse,
    BulkCorrectionRequest,
    MobileCorrectionRequest,
    MobileCorrectionResponse,
    ScanResponse,
    StudentCorrectionHistory,
)
from app.services.batch_service import (
    batch_to_response,
    create_batch,
    run_batch,
)
from app.services.correction_service import run_single_correction, utc_iso
from app.services.exam_service import (
    compute_exam_results,
    create_exam,
    exam_to_response,
    student_history,
)

router = APIRouter(prefix="/mobile", tags=["Legacy mobile (compat)"])


def _require_access(user: User | None) -> User | None:
    if user is None and not settings.LEGACY_COMPAT:
        raise HTTPException(status_code=401, detail="Authentification requise")
    return user


def _require_teacher(user: User | None) -> User | None:
    user = _require_access(user)
    if user is not None and user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Réservé aux enseignants")
    return user


def _get_exam(db: Session, exam_id: str) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Examen non trouvé")
    return exam


def _ensure_owner(user: User | None, exam: Exam) -> None:
    if user is not None:
        ensure_exam_owner(user, exam.created_by)


@router.post("/scan/ocr", response_model=ScanResponse)
async def legacy_scan(
    file: UploadFile = File(...),
    exam_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ScanResponse:
    _require_access(user)
    return await run_scan(file, exam_id, db)


@router.post("/exam/create", response_model=ExamResponse)
def legacy_create_exam(
    payload: ExamCreateRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ExamResponse:
    user = _require_teacher(user)
    created_by = user.id if user else (payload.teacher_id or "legacy")
    return exam_to_response(create_exam(db, payload, created_by))


@router.get("/exam/{exam_id}", response_model=ExamResponse)
def legacy_exam_details(
    exam_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ExamResponse:
    _require_access(user)
    return exam_to_response(_get_exam(db, exam_id))


@router.post("/correct/single", response_model=MobileCorrectionResponse)
async def legacy_correct_single(
    payload: MobileCorrectionRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> MobileCorrectionResponse:
    user = _require_teacher(user)
    exam = _get_exam(db, payload.exam_id)
    _ensure_owner(user, exam)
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


@router.post("/correct/bulk", response_model=BatchEnqueueResponse)
def legacy_correct_bulk(
    payload: BulkCorrectionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> BatchEnqueueResponse:
    user = _require_teacher(user)
    exam = _get_exam(db, payload.exam_id)
    _ensure_owner(user, exam)
    created_by = user.id if user else (exam.created_by or "legacy")
    batch = create_batch(db, exam, created_by, payload.student_copies)
    background_tasks.add_task(run_batch, batch.id)
    return BatchEnqueueResponse(
        batch_id=batch.id,
        message=f"Correction de {len(payload.student_copies)} copies lancée en arrière-plan",
        status="processing",
        timestamp=utc_iso(),
    )


@router.get("/batch/{batch_id}", response_model=BatchStatusResponse)
def legacy_batch_status(
    batch_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> BatchStatusResponse:
    user = _require_access(user)
    batch = db.get(CorrectionBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Lot de correction non trouvé")
    if user is not None and user.role != "admin" and batch.created_by != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé à ce lot")
    return batch_to_response(db, batch)


@router.get("/history/{student_id}", response_model=list[StudentCorrectionHistory])
def legacy_history(
    student_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> list[StudentCorrectionHistory]:
    user = _require_access(user)
    teacher_id = None
    if user is not None:
        if user.role == "teacher":
            teacher_id = user.id
        elif user.role == "student" and user.id != student_id:
            raise HTTPException(status_code=403, detail="Accès refusé à cet historique")
    return student_history(db, student_id, limit=limit, teacher_id=teacher_id)


@router.get("/results/{exam_id}", response_model=ExamResultsResponse)
def legacy_exam_results(
    exam_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ExamResultsResponse:
    user = _require_access(user)
    exam = _get_exam(db, exam_id)
    _ensure_owner(user, exam)
    return compute_exam_results(db, exam.id)
