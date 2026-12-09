"""Scoring helpers and the letter-grade scale."""

from collections.abc import Iterable

GRADE_THRESHOLDS: tuple[tuple[str, float], ...] = (
    ("A", 85.0),
    ("B", 70.0),
    ("C", 55.0),
    ("D", 40.0),
)
FAILING_GRADE = "F"


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def calculate_percentage(total_score: float, max_score: float) -> float:
    if not max_score or max_score <= 0:
        return 0.0
    return round(clamp(total_score / max_score * 100.0, 0.0, 100.0), 2)


def grade_for(percentage: float) -> str:
    for grade, threshold in GRADE_THRESHOLDS:
        if percentage >= threshold:
            return grade
    return FAILING_GRADE


def grade_distribution(percentages: Iterable[float]) -> dict[str, int]:
    stats = {"A": 0, "B": 0, "C": 0, "D": 0, "F": 0}
    for percentage in percentages:
        stats[grade_for(percentage)] += 1
    return stats


def round_to_step(value: float, step: float = 0.25) -> float:
    if step <= 0:
        return value
    return round(round(value / step) * step, 4)


def summarize_scores(scores: list[float]) -> dict[str, float]:
    if not scores:
        return {"average": 0.0, "highest": 0.0, "lowest": 0.0}
    return {
        "average": round(sum(scores) / len(scores), 2),
        "highest": max(scores),
        "lowest": min(scores),
    }
