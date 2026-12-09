"""Legacy stateless rubric correction endpoint (kept for compatibility)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.llm import llm_client
from app.core.scoring import calculate_percentage
from app.models.user import User

router = APIRouter(prefix="/correction", tags=["Legacy correction"])

MAX_POINTS = 20.0


class CorrectionRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    rubric: str = Field(min_length=1, max_length=5000)
    student_text: str = Field(min_length=1, max_length=100_000)


@router.post("/auto")
def auto_correction(data: CorrectionRequest, user: User = Depends(get_current_user)) -> dict:
    keywords = [word for word in data.rubric.split() if len(word) > 3][:50]
    evaluation = llm_client.evaluate_answer(
        question=data.subject,
        student_answer=data.student_text,
        correct_answer=data.rubric,
        max_points=MAX_POINTS,
        keywords=keywords,
    )
    score = float(evaluation["points_awarded"])
    return {
        "success": True,
        "subject": data.subject,
        "score": score,
        "max_score": MAX_POINTS,
        "percentage": calculate_percentage(score, MAX_POINTS),
        "feedback": evaluation["feedback"],
        "strengths": evaluation["strengths"],
        "weaknesses": evaluation["weaknesses"],
        "suggestions": evaluation["suggestions"],
        "source": evaluation["source"],
    }
