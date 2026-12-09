from app.core.text import detect_question_count, segment_answers
from app.mcp.agents.consistency_agent import ConsistencyAgent
from app.mcp.agents.question_parser import QuestionParserAgent
from app.schemas.correction import QuestionCorrection


def test_detect_question_count():
    text = "Question 1 : Première\nQuestion 3 : Troisième"
    assert detect_question_count(text) == 3


def test_segment_answers_splits_on_markers():
    text = "Question 1 : Première réponse\nQuestion 2 : Deuxième réponse"
    assert segment_answers(text, 2) == ["Première réponse", "Deuxième réponse"]


def test_segment_answers_without_markers_uses_whole_text():
    assert segment_answers("Une seule réponse libre", 2) == [
        "Une seule réponse libre",
        "",
    ]


def test_question_parser_prefers_exam_context():
    agent = QuestionParserAgent()
    result = agent.process(
        correction_id="c1",
        exam_context={
            "questions": [
                {
                    "number": 1,
                    "text": "Question ?",
                    "type": "essay",
                    "correct_answer": "Réponse",
                    "max_points": 2,
                    "keywords": ["mot"],
                }
            ]
        },
        extracted_text="Question 1 : réponse étudiante",
    )
    assert result["total_questions"] == 1
    assert result["parsing_method"] == "exam_context"
    assert result["parsed_questions"][0]["max_points"] == 2.0


def test_consistency_clamps_and_blends():
    agent = ConsistencyAgent()
    corrections = [
        QuestionCorrection(
            question_number=1,
            points_awarded=5.0,
            max_points=2.0,
            confidence_score=0.9,
            correction_details={"heuristic_points": 0.0},
        ),
        QuestionCorrection(
            question_number=2,
            points_awarded=-1.0,
            max_points=1.0,
            confidence_score=0.9,
            correction_details={"heuristic_points": 0.0},
        ),
        QuestionCorrection(
            question_number=3,
            points_awarded=2.0,
            max_points=2.0,
            confidence_score=0.2,
            correction_details={"heuristic_points": 0.0},
        ),
    ]
    result = agent.process("c1", corrections, {"max_score": 5})
    adjusted = result["adjusted_corrections"]
    assert adjusted[0].points_awarded == 2.0
    assert adjusted[1].points_awarded == 0.0
    assert adjusted[2].points_awarded == 1.0
    assert 0 <= result["confidence"] <= 1
