from app.core.scoring import (
    calculate_percentage,
    grade_distribution,
    grade_for,
    round_to_step,
)


def test_grade_boundaries():
    assert grade_for(100) == "A"
    assert grade_for(85) == "A"
    assert grade_for(84.99) == "B"
    assert grade_for(70) == "B"
    assert grade_for(55) == "C"
    assert grade_for(40) == "D"
    assert grade_for(39.99) == "F"
    assert grade_for(0) == "F"


def test_percentage_is_clamped():
    assert calculate_percentage(5, 10) == 50.0
    assert calculate_percentage(15, 10) == 100.0
    assert calculate_percentage(-2, 10) == 0.0
    assert calculate_percentage(1, 0) == 0.0


def test_round_to_step():
    assert round_to_step(1.37, 0.25) == 1.25
    assert round_to_step(1.38, 0.25) == 1.5
    assert round_to_step(2.0, 0.25) == 2.0


def test_grade_distribution():
    assert grade_distribution([90, 75, 60, 45, 10]) == {
        "A": 1,
        "B": 1,
        "C": 1,
        "D": 1,
        "F": 1,
    }
