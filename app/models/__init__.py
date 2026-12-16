"""Model package: importing it registers all tables on Base.metadata."""

from app.models.batch import CorrectionBatch
from app.models.correction import CorrectionResult
from app.models.exam import Exam, Question
from app.models.grade import Grade
from app.models.student import Student
from app.models.user import User

__all__ = [
    "CorrectionBatch",
    "CorrectionResult",
    "Exam",
    "Grade",
    "Question",
    "Student",
    "User",
]
