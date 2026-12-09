from app.core.llm import LLMClient, heuristic_evaluate, llm_client


def test_heuristic_evaluation_scores_keywords():
    result = heuristic_evaluate(
        student_answer="La fonction affine s'écrit ax + b avec un coefficient directeur.",
        correct_answer="ax + b coefficient directeur ordonnée",
        max_points=4.0,
        keywords=["affine", "coefficient"],
    )
    assert result["source"] == "heuristic"
    assert 0 < result["points_awarded"] <= 4.0
    assert result["confidence"] > 0


def test_heuristic_evaluation_empty_answer():
    result = heuristic_evaluate("", "réponse", 2.0)
    assert result["points_awarded"] == 0.0
    assert result["source"] == "heuristic"


def test_llm_path_is_normalized(monkeypatch):
    monkeypatch.setattr(LLMClient, "enabled", property(lambda self: True))
    monkeypatch.setattr(
        llm_client,
        "generate_json",
        lambda prompt: {
            "points_awarded": 10,
            "feedback": "Très bonne réponse.",
            "confidence": 0.9,
            "strengths": ["précis"],
            "weaknesses": [],
            "suggestions": ["continuer"],
        },
    )
    result = llm_client.evaluate_answer("q", "réponse", "réponse", 2.0)
    assert result["source"] == "llm"
    assert result["points_awarded"] == 2.0
    assert result["feedback"] == "Très bonne réponse."


def test_llm_failure_falls_back_to_heuristic(monkeypatch):
    monkeypatch.setattr(LLMClient, "enabled", property(lambda self: True))
    monkeypatch.setattr(llm_client, "generate_json", lambda prompt: None)
    result = llm_client.evaluate_answer("Question ?", "ax + b", "ax + b", 2.0, keywords=["ax"])
    assert result["source"] == "heuristic"
    assert 0 <= result["points_awarded"] <= 2.0
