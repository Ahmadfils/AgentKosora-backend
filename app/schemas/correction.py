"""Schemas exchanged between the MCP agents and the correction pipeline."""

from typing import Any

from pydantic import BaseModel, Field


class QuestionCorrection(BaseModel):
    question_number: int
    question_text: str = ""
    student_answer: str = ""
    correct_answer: str = ""
    points_awarded: float = 0.0
    max_points: float = 1.0
    feedback: str = ""
    confidence_score: float = 0.0
    correction_details: dict[str, Any] = Field(default_factory=dict)


class MCPAgentResult(BaseModel):
    agent_name: str
    question_number: int = -1
    evaluation: dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.0
    processing_time: float = 0.0


class MCPCorrectionResult(BaseModel):
    correction_id: str
    exam_id: str
    student_id: str
    student_name: str = ""
    corrections: list[QuestionCorrection] = Field(default_factory=list)
    total_score: float = 0.0
    max_score: float = 0.0
    percentage: float = 0.0
    feedback: str = ""
    agent_results: list[MCPAgentResult] = Field(default_factory=list)
    processing_time: float = 0.0
