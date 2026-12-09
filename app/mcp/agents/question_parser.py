"""Parse the exam's questions into a normalized structure."""

import logging
import time
from typing import Any

from app.core.text import extract_questions_from_text

logger = logging.getLogger(__name__)


class QuestionParserAgent:
    """Normalizes exam questions supplied by the database (fallback: OCR text)."""

    name = "QuestionParserAgent"
    version = "1.0.0"

    def process(
        self,
        correction_id: str,
        exam_context: dict[str, Any],
        extracted_text: str,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        questions = list(exam_context.get("questions") or [])
        method = "exam_context"
        if not questions:
            questions = extract_questions_from_text(extracted_text)
            method = "text_extraction"

        parsed = [
            self._parse_question(question, index + 1) for index, question in enumerate(questions)
        ]
        return {
            "parsed_questions": parsed,
            "total_questions": len(parsed),
            "parsing_method": method,
            "confidence": 0.95 if parsed and method == "exam_context" else 0.6,
            "processing_time": round(time.perf_counter() - started, 4),
            "status": "success",
        }

    @staticmethod
    def _parse_question(question: Any, fallback_number: int) -> dict[str, Any]:
        if isinstance(question, dict):
            return {
                "number": int(question.get("number") or fallback_number),
                "text": str(question.get("text", "")),
                "type": str(question.get("type", "essay")),
                "correct_answer": str(question.get("correct_answer", "")),
                "max_points": max(0.01, float(question.get("max_points", 1))),
                "keywords": list(question.get("keywords") or []),
                "rubric": question.get("rubric") or {},
            }
        return {
            "number": fallback_number,
            "text": str(question)[:500],
            "type": "essay",
            "correct_answer": "",
            "max_points": 1.0,
            "keywords": [],
            "rubric": {},
        }

    def get_status(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "capabilities": ["question_parsing", "type_detection", "text_extraction"],
        }
