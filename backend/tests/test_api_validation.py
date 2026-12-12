from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import main


def test_pydantic_input_validation():
    with pytest.raises(ValidationError):
        main.TextIn(text="")
    with pytest.raises(ValidationError):
        main.TextIn(text="x" * 10001)
    with pytest.raises(ValidationError):
        main.ReportIn(content="ok", verdict="InvalidVerdict")
    with pytest.raises(ValidationError):
        main.UrlIn(url="abc")


def test_check_text_short_raises_400():
    with pytest.raises(HTTPException) as exc:
        main.check_text(main.TextIn(text="too short"))
    assert exc.value.status_code == 400


def test_check_url_invalid_raises_400():
    with pytest.raises(HTTPException) as exc:
        main.check_url(main.UrlIn(url="ftp://invalid.local"))
    assert exc.value.status_code == 400


def test_report_and_reports_roundtrip(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test_reports.db")
    monkeypatch.setattr(main, "DB", db_path)
    main._init_db()

    res = main.report(main.ReportIn(content="Test misleading post", verdict="Fake", note="Demo note"))
    assert res == {"saved": True}

    rows = main.reports()
    assert len(rows) == 1
    assert rows[0]["content"] == "Test misleading post"
    assert rows[0]["verdict"] == "Fake"
    assert rows[0]["note"] == "Demo note"


def test_check_url_with_mocked_fetch_and_verify(monkeypatch):
    monkeypatch.setattr(
        "url_engine.fetch_url_text",
        lambda url: ("Bengaluru Transit Expansion", "Bengaluru opened a new metro line on Monday."),
    )
    monkeypatch.setattr(
        main,
        "build_verify_part",
        lambda text, lang="en", title="": (
            {"fake_score": 0.1, "weight": 1.5, "evidence": True, "reasons": ["Wikipedia supports"]},
            [{"publisher": "Wikipedia", "rating": "supports claim", "url": "https://en.wikipedia.org/wiki/Bengaluru"}],
        ),
    )
    res = main.check_url(main.UrlIn(url="https://news.example.com/metro"))
    assert res["verdict"] == "Real"
    assert res["title"] == "Bengaluru Transit Expansion"
    assert res["url"] == "https://news.example.com/metro"
    assert len(res["sources"]) == 1
