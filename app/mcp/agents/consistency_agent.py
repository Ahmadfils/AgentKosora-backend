"""Clamp, blend and sanity-check per-question evaluations."""

import logging
import time
from typing import Any

from app.config import settings
from app.core.scoring import clamp, round_to_step
from app.schemas.correction import QuestionCorrection

logger = logging.getLogger(__name__)


class ConsistencyAgent:
    name = "ConsistencyAgent"
    version = "1.0.0"

    def process(
        self,
        correction_id: str,
        question_corrections: list[QuestionCorrection],
        exam_context: dict[str, Any],
    ) -> dict[str, Any]:
        started = time.perf_counter()
        adjusted: list[QuestionCorrection] = []
        confidences: list[float] = []

        for correction in question_corrections:
            max_points = max(0.01, float(correction.max_points))
            points = clamp(float(correction.points_awarded), 0.0, max_points)

            heuristic = correction.correction_details.get("heuristic_points")
            if heuristic is not None and correction.confidence_score < settings.LLM_MIN_CONFIDENCE:
                points = (points + clamp(float(heuristic), 0.0, max_points)) / 2.0

            points = min(max_points, round_to_step(points))
            confidences.append(clamp(float(correction.confidence_score), 0.0, 1.0))
            adjusted.append(correction.model_copy(update={"points_awarded": points}))

        average_confidence = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        return {
            "adjusted_corrections": adjusted,
            "confidence": average_confidence,
            "processing_time": round(time.perf_counter() - started, 4),
            "status": "success",
        }

    def get_status(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "min_confidence": settings.LLM_MIN_CONFIDENCE,
        }
