"""Evaluate one student answer against its question and answer key."""

import logging
import time
from typing import Any

from app.core.llm import llm_client

logger = logging.getLogger(__name__)


class AnswerEvaluatorAgent:
    name = "AnswerEvaluatorAgent"
    version = "1.0.0"

    def process(
        self,
        correction_id: str,
        question: dict[str, Any],
        student_answer: str,
        exam_context: dict[str, Any],
        question_number: int,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        evaluation = llm_client.evaluate_answer(
            question=str(question.get("text", "")),
            student_answer=student_answer,
            correct_answer=str(question.get("correct_answer", "")),
            max_points=float(question.get("max_points", 1)),
            keywords=question.get("keywords") or [],
            rubric=question.get("rubric") or None,
        )
        evaluation["extracted_answer"] = student_answer[:2000]
        evaluation["processing_time"] = round(time.perf_counter() - started, 4)
        return evaluation

    def get_status(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "llm_enabled": llm_client.enabled,
        }
