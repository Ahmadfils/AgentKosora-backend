"""Produce the overall feedback for one corrected copy."""

import logging
import time
from typing import Any

from app.core.llm import llm_client
from app.schemas.correction import QuestionCorrection

logger = logging.getLogger(__name__)


class FeedbackAgent:
    name = "FeedbackAgent"
    version = "1.0.0"

    def process(
        self,
        correction_id: str,
        question_corrections: list[QuestionCorrection],
        student_info: dict[str, Any],
        exam_context: dict[str, Any],
    ) -> dict[str, Any]:
        started = time.perf_counter()
        total_score = sum(correction.points_awarded for correction in question_corrections)
        max_score = float(exam_context.get("max_score") or 0)
        if max_score <= 0:
            max_score = sum(correction.max_points for correction in question_corrections)

        feedback = llm_client.generate_feedback(
            corrections=[correction.model_dump() for correction in question_corrections],
            student_name=str(student_info.get("student_name", "Étudiant")),
            total_score=total_score,
            max_score=max_score,
        )
        return {
            "overall_feedback": feedback,
            "confidence": 0.85 if llm_client.enabled else 0.5,
            "processing_time": round(time.perf_counter() - started, 4),
            "status": "success",
        }

    def get_status(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "llm_enabled": llm_client.enabled,
        }
