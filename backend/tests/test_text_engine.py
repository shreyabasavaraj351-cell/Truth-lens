from unittest.mock import MagicMock

import text_engine


def test_heuristic_sensational_and_caps():
    res = text_engine.analyze("SHOCKING SECRET!! FORWARD THIS URGENT 100% PROOF!!!")
    assert res["engine"] == "heuristic-placeholder"
    assert res["fake_score"] >= 0.7
    assert len(res["reasons"]) >= 2


def test_heuristic_neutral():
    res = text_engine.analyze("The city council approved the annual transit budget on Tuesday.")
    assert res["fake_score"] < 0.4
    assert any("no obvious sensational" in r.lower() for r in res["reasons"])


def test_extract_claim_prefers_title():
    claim = text_engine.extract_claim("Long article body here.", title="WHO declares end of outbreak")
    assert claim == "WHO declares end of outbreak"


def test_extract_claim_first_substantive_sentence():
    claim = text_engine.extract_claim("Hi. The Eiffel Tower is located in Paris, France. More text.")
    assert claim == "The Eiffel Tower is located in Paris, France."


def test_analyze_with_mock_model(monkeypatch):
    mock_pipe = MagicMock(return_value=[{"label": "FAKE", "score": 0.91}])
    monkeypatch.setattr(text_engine, "_load", lambda: mock_pipe)
    monkeypatch.setattr(text_engine, "TEXT_MODEL", "mock/fake-news")
    res = text_engine.analyze("Some claim text to score.")
    assert res["fake_score"] == 0.91
    assert "91%" in res["reasons"][0]
