"""MCP-style orchestrator: parse → evaluate → consistency → feedback."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.config import settings
from app.core.scoring import calculate_percentage, clamp
from app.core.text import segment_answers
from app.mcp.agents.answer_evaluator import AnswerEvaluatorAgent
from app.mcp.agents.consistency_agent import ConsistencyAgent
from app.mcp.agents.feedback_agent import FeedbackAgent
from app.mcp.agents.question_parser import QuestionParserAgent
from app.schemas.correction import (
    MCPAgentResult,
    MCPCorrectionResult,
    QuestionCorrection,
)

logger = logging.getLogger(__name__)


class MCPServer:
    def __init__(self) -> None:
        self.agents = {
            "question_parser": QuestionParserAgent(),
            "answer_evaluator": AnswerEvaluatorAgent(),
            "consistency_checker": ConsistencyAgent(),
            "feedback_generator": FeedbackAgent(),
        }

    def process_correction(
        self,
        correction_id: str,
        exam_id: str,
        student_id: str,
        student_name: str,
        extracted_text: str,
        exam_context: dict[str, Any],
    ) -> MCPCorrectionResult:
        started = time.perf_counter()
        agent_results: list[MCPAgentResult] = []

        parsing = self.agents["question_parser"].process(
            correction_id=correction_id,
            exam_context=exam_context,
            extracted_text=extracted_text,
        )
        agent_results.append(
            MCPAgentResult(
                agent_name="question_parser",
                evaluation={
                    "total_questions": parsing["total_questions"],
                    "method": parsing["parsing_method"],
                },
                confidence=float(parsing.get("confidence", 0.0)),
                processing_time=float(parsing.get("processing_time", 0.0)),
            )
        )

        questions: list[dict[str, Any]] = parsing["parsed_questions"]
        if not questions:
            return MCPCorrectionResult(
                correction_id=correction_id,
                exam_id=exam_id,
                student_id=student_id,
                student_name=student_name,
                total_score=0.0,
                max_score=float(exam_context.get("max_score") or 0.0),
                percentage=0.0,
                feedback="Aucune question n'a pu être identifiée pour cet examen.",
                agent_results=agent_results,
                processing_time=round(time.perf_counter() - started, 4),
            )

        answers = segment_answers(extracted_text, len(questions))
        workers = max(1, min(settings.LLM_MAX_CONCURRENCY, len(questions)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(
                    self._evaluate_question,
                    correction_id,
                    question,
                    answers[index] if index < len(answers) else "",
                    question["number"],
                )
                for index, question in enumerate(questions)
            ]
            corrections = [future.result() for future in futures]

        agent_results.append(
            MCPAgentResult(
                agent_name="answer_evaluator",
                evaluation={"evaluated_questions": len(corrections)},
                confidence=round(
                    sum(c.confidence_score for c in corrections) / len(corrections), 2
                ),
                processing_time=round(time.perf_counter() - started, 4),
            )
        )

        consistency = self.agents["consistency_checker"].process(
            correction_id=correction_id,
            question_corrections=corrections,
            exam_context=exam_context,
        )
        adjusted: list[QuestionCorrection] = consistency["adjusted_corrections"]
        agent_results.append(
            MCPAgentResult(
                agent_name="consistency_checker",
                evaluation={"adjusted_questions": len(adjusted)},
                confidence=float(consistency.get("confidence", 0.0)),
                processing_time=float(consistency.get("processing_time", 0.0)),
            )
        )

        feedback = self.agents["feedback_generator"].process(
            correction_id=correction_id,
            question_corrections=adjusted,
            student_info={"student_id": student_id, "student_name": student_name},
            exam_context=exam_context,
        )
        agent_results.append(
            MCPAgentResult(
                agent_name="feedback_generator",
                evaluation={"has_feedback": bool(feedback.get("overall_feedback"))},
                confidence=float(feedback.get("confidence", 0.0)),
                processing_time=float(feedback.get("processing_time", 0.0)),
            )
        )

        total_score = round(sum(correction.points_awarded for correction in adjusted), 4)
        declared_max = float(exam_context.get("max_score") or 0.0)
        computed_max = sum(correction.max_points for correction in adjusted)
        max_score = declared_max if declared_max > 0 else computed_max
        max_score = max(max_score, 0.0)
        total_score = clamp(total_score, 0.0, max_score) if max_score > 0 else total_score

        return MCPCorrectionResult(
            correction_id=correction_id,
            exam_id=exam_id,
            student_id=student_id,
            student_name=student_name,
            corrections=adjusted,
            total_score=total_score,
            max_score=max_score,
            percentage=calculate_percentage(total_score, max_score),
            feedback=str(feedback.get("overall_feedback", "")),
            agent_results=agent_results,
            processing_time=round(time.perf_counter() - started, 4),
        )

    def _evaluate_question(
        self,
        correction_id: str,
        question: dict[str, Any],
        student_answer: str,
        question_number: int,
    ) -> QuestionCorrection:
        max_points = max(0.01, float(question.get("max_points", 1)))
        try:
            evaluation = self.agents["answer_evaluator"].process(
                correction_id=correction_id,
                question=question,
                student_answer=student_answer,
                exam_context={},
                question_number=question_number,
            )
            points = clamp(float(evaluation.get("points_awarded", 0)), 0.0, max_points)
            return QuestionCorrection(
                question_number=question_number,
                question_text=str(question.get("text", "")),
                student_answer=str(evaluation.get("extracted_answer", ""))[:2000],
                correct_answer=str(question.get("correct_answer", "")),
                points_awarded=round(points, 2),
                max_points=max_points,
                feedback=str(evaluation.get("feedback", "")),
                confidence_score=clamp(float(evaluation.get("confidence", 0.0)), 0.0, 1.0),
                correction_details=evaluation,
            )
        except Exception as exc:  # noqa: BLE001 - never let one question abort the copy
            logger.exception(
                "[%s] Evaluation failed for question %s: %s", correction_id, question_number, exc
            )
            return QuestionCorrection(
                question_number=question_number,
                question_text=str(question.get("text", "")),
                correct_answer=str(question.get("correct_answer", "")),
                points_awarded=0.0,
                max_points=max_points,
                feedback="Erreur lors de l'évaluation de cette question.",
                confidence_score=0.0,
                correction_details={"error": str(exc)},
            )

    def get_agent_status(self) -> dict[str, Any]:
        return {
            "total_agents": len(self.agents),
            "agents": {name: agent.get_status() for name, agent in self.agents.items()},
        }

    def shutdown(self) -> None:
        return None


mcp_server = MCPServer()
