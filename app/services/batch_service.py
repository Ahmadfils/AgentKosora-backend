"""Batch correction worker, status mapping and stale-job reaper."""

import logging
from datetime import timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.batch import CorrectionBatch
from app.models.correction import CorrectionResult
from app.models.exam import Exam, Question
from app.schemas.mobile import (
    BatchResultItem,
    BatchStatusResponse,
    StudentCopyRequest,
)
from app.services.correction_service import (
    apply_result,
    build_exam_context,
    run_pipeline,
)

logger = logging.getLogger(__name__)


def create_batch(
    db: Session,
    exam: Exam,
    created_by: str,
    copies: list[StudentCopyRequest],
) -> CorrectionBatch:
    batch = CorrectionBatch(
        exam_id=exam.id,
        created_by=created_by,
        status="pending",
        total=len(copies),
    )
    db.add(batch)
    db.flush()

    for index, copy in enumerate(copies):
        student_id = copy.student_id or f"{batch.id}-{index + 1}"
        db.add(
            CorrectionResult(
                batch_id=batch.id,
                exam_id=exam.id,
                student_id=student_id[:36],
                student_name=copy.student_name,
                extracted_text=copy.extracted_text[:5000],
                status="pending",
            )
        )

    db.commit()
    db.refresh(batch)
    return batch


def _load_context(db: Session, batch: CorrectionBatch) -> dict:
    exam = db.get(Exam, batch.exam_id)
    if exam is None:
        raise ValueError("Examen introuvable pour ce lot")
    questions = (
        db.query(Question)
        .filter(Question.exam_id == exam.id)
        .order_by(Question.question_number)
        .all()
    )
    if not questions:
        raise ValueError("Aucune question n'est définie pour cet examen")
    return build_exam_context(exam, questions)


def run_batch(batch_id: str) -> None:
    """Process a batch in the background with its own session (plain def → threadpool)."""
    db = SessionLocal()
    try:
        batch = db.get(CorrectionBatch, batch_id)
        if batch is None:
            logger.warning("Batch %s not found", batch_id)
            return
        if batch.status == "completed":
            return

        batch.status = "processing"
        db.commit()

        try:
            context = _load_context(db, batch)
        except ValueError as exc:
            batch.status = "failed"
            batch.error_message = str(exc)
            db.commit()
            return

        rows = (
            db.query(CorrectionResult)
            .filter(
                CorrectionResult.batch_id == batch.id,
                CorrectionResult.status == "pending",
            )
            .order_by(CorrectionResult.created_at)
            .all()
        )

        for row in rows:
            row.status = "processing"
            db.commit()
            try:
                result = run_pipeline(
                    correction_id=row.id,
                    exam_id=batch.exam_id,
                    student_id=row.student_id,
                    student_name=row.student_name or "Étudiant",
                    extracted_text=row.extracted_text or "",
                    exam_context=context,
                )
                apply_result(row, result)
            except Exception as exc:  # noqa: BLE001 - one copy must not abort the batch
                logger.exception("Batch %s: copy %s failed: %s", batch_id, row.id, exc)
                row.status = "failed"
                row.error_message = str(exc)[:1000]
            db.commit()

        completed = (
            db.query(CorrectionResult)
            .filter(
                CorrectionResult.batch_id == batch.id,
                CorrectionResult.status == "completed",
            )
            .count()
        )
        failed = (
            db.query(CorrectionResult)
            .filter(
                CorrectionResult.batch_id == batch.id,
                CorrectionResult.status == "failed",
            )
            .count()
        )
        batch.processed = completed
        batch.failed = failed
        batch.status = "completed" if failed == 0 else "failed"
        batch.error_message = (
            None if failed == 0 else f"{failed} copie(s) en échec sur {batch.total}."
        )
        db.commit()
        logger.info("Batch %s finished: %s/%s completed", batch_id, completed, batch.total)
    finally:
        db.close()


def retry_batch(db: Session, batch: CorrectionBatch) -> CorrectionBatch:
    failed_rows = (
        db.query(CorrectionResult)
        .filter(
            CorrectionResult.batch_id == batch.id,
            CorrectionResult.status == "failed",
        )
        .all()
    )
    for row in failed_rows:
        row.status = "pending"
        row.error_message = None
    batch.status = "pending"
    batch.failed = 0
    batch.error_message = None
    db.commit()
    db.refresh(batch)
    return batch


def batch_to_response(db: Session, batch: CorrectionBatch) -> BatchStatusResponse:
    rows = (
        db.query(CorrectionResult)
        .filter(CorrectionResult.batch_id == batch.id)
        .order_by(CorrectionResult.created_at)
        .all()
    )
    return BatchStatusResponse(
        batch_id=batch.id,
        exam_id=batch.exam_id,
        status=batch.status,
        total=batch.total,
        processed=batch.processed,
        failed=batch.failed,
        error_message=batch.error_message,
        results=[
            BatchResultItem(
                correction_id=row.id,
                student_id=row.student_id,
                student_name=row.student_name,
                status=row.status,
                total_score=row.total_score,
                max_score=row.max_score,
                percentage=row.percentage,
                error_message=row.error_message,
            )
            for row in rows
        ],
        created_at=batch.created_at.isoformat() if batch.created_at else None,
        updated_at=batch.updated_at.isoformat() if batch.updated_at else None,
    )


def reap_stale_batches() -> int:
    """Mark batches abandoned by a restart/spin-down as failed."""
    cutoff = utcnow() - timedelta(minutes=settings.BATCH_STALE_MINUTES)
    db = SessionLocal()
    try:
        stale = (
            db.query(CorrectionBatch)
            .filter(
                CorrectionBatch.status.in_(["pending", "processing"]),
                CorrectionBatch.updated_at < cutoff,
            )
            .all()
        )
        for batch in stale:
            batch.status = "failed"
            batch.error_message = "Traitement interrompu (redémarrage ou délai dépassé)."
            db.query(CorrectionResult).filter(
                CorrectionResult.batch_id == batch.id,
                CorrectionResult.status.in_(["pending", "processing"]),
            ).update(
                {
                    CorrectionResult.status: "failed",
                    CorrectionResult.error_message: batch.error_message,
                },
                synchronize_session=False,
            )
        db.commit()
        if stale:
            logger.warning("Reaped %s stale batch(es)", len(stale))
        return len(stale)
    except Exception as exc:  # pragma: no cover - startup resilience
        logger.warning("Stale batch reaper skipped: %s", exc)
        db.rollback()
        return 0
    finally:
        db.close()
