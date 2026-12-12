from unittest.mock import MagicMock, patch

import claim_verify


def test_verify_claim_short_returns_unknown():
    res = claim_verify.verify_claim("Short")
    assert res["status"] == "unknown"
    assert res["sources"] == []


def test_verify_claim_supported(monkeypatch):
    pages = [
        {
            "title": "Bengaluru",
            "url": "https://en.wikipedia.org/wiki/Bengaluru",
            "text": "Bengaluru is the capital and largest city of the Indian state of Karnataka.",
        }
    ]
    mock_pipe = MagicMock(return_value=[[
        {"label": "entailment", "score": 0.97},
        {"label": "contradiction", "score": 0.01},
        {"label": "neutral", "score": 0.02},
    ]])
    monkeypatch.setattr(claim_verify, "search_wikipedia", lambda c: pages)
    monkeypatch.setattr(claim_verify, "_load", lambda: mock_pipe)

    res = claim_verify.verify_claim("Bengaluru is the capital of Karnataka.")
    assert res["status"] == "supported"
    assert res["sources"][0]["publisher"] == "Wikipedia"
    assert "supports" in res["reasons"][0]


def test_verify_claim_contradicted(monkeypatch):
    pages = [
        {
            "title": "Eiffel Tower",
            "url": "https://en.wikipedia.org/wiki/Eiffel_Tower",
            "text": "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France.",
        }
    ]
    mock_pipe = MagicMock(return_value=[[
        {"label": "entailment", "score": 0.01},
        {"label": "contradiction", "score": 0.98},
        {"label": "neutral", "score": 0.01},
    ]])
    monkeypatch.setattr(claim_verify, "search_wikipedia", lambda c: pages)
    monkeypatch.setattr(claim_verify, "_load", lambda: mock_pipe)

    res = claim_verify.verify_claim("The Eiffel Tower is located in Berlin, Germany.")
    assert res["status"] == "contradicted"
    assert "contradict" in res["reasons"][0]


def test_verify_claim_network_failure_fails_gracefully():
    with patch("claim_verify.requests.get", side_effect=ConnectionError("no network")):
        res = claim_verify.verify_claim("The Eiffel Tower is in Paris, France.")
    assert res["status"] == "unknown"
    assert "failed" in res["reasons"][0].lower()
