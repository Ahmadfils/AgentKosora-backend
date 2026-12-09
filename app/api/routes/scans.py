"""OCR scan endpoint."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.ocr import InvalidUploadError, OCRUnavailableError, extract_text_from_upload
from app.core.text import detect_question_count
from app.db.session import get_db
from app.models.exam import Exam
from app.models.user import User
from app.schemas.mobile import ScanResponse

router = APIRouter(prefix="/scans", tags=["OCR"])


def utc_iso() -> str:
    return datetime.now(UTC).isoformat()


async def run_scan(file: UploadFile, exam_id: str | None, db: Session) -> ScanResponse:
    try:
        text = await extract_text_from_upload(file)
    except InvalidUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OCRUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not text or len(text.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail="Texte insuffisant extrait. Vérifiez la qualité de l'image.",
        )

    exam_info = None
    if exam_id:
        exam = db.get(Exam, exam_id)
        if exam is not None:
            exam_info = {
                "id": exam.id,
                "title": exam.title,
                "subject": exam.subject,
                "total_points": exam.total_points,
            }

    return ScanResponse(
        scan_id=uuid.uuid4().hex,
        success=True,
        extracted_text=text[:5000],
        text_length=len(text),
        question_count=detect_question_count(text),
        exam_info=exam_info,
        timestamp=utc_iso(),
    )


@router.post("/ocr", response_model=ScanResponse)
async def scan_copy(
    file: UploadFile = File(...),
    exam_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ScanResponse:
    return await run_scan(file, exam_id, db)
