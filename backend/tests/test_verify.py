from unittest.mock import MagicMock, patch

import lang_utils
import url_engine
import verify


def test_fact_check_skips_without_key(monkeypatch):
    monkeypatch.setattr(verify, "API_KEY", "")
    res = verify.fact_check("Water boils at 100C")
    assert res["matches"] == []
    assert res["found_false"] is False
    assert "skipped" in res["reasons"][0].lower()


def test_fact_check_mocked_false_match(monkeypatch):
    monkeypatch.setattr(verify, "API_KEY", "test-key")
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "claims": [
            {
                "text": "Drinking bleach cures colds",
                "claimReview": [
                    {
                        "textualRating": "False",
                        "publisher": {"name": "FactCheckOrg"},
                        "url": "https://factcheck.example.org/bleach",
                    }
                ],
            }
        ]
    }
    with patch("verify.requests.get", return_value=mock_resp):
        res = verify.fact_check("Drinking bleach cures colds")
    assert res["found_false"] is True
    assert len(res["matches"]) == 1
    assert res["matches"][0]["publisher"] == "FactCheckOrg"


def test_fact_check_network_error_fails_gracefully(monkeypatch):
    monkeypatch.setattr(verify, "API_KEY", "test-key")
    with patch("verify.requests.get", side_effect=ConnectionError("offline")):
        res = verify.fact_check("Some claim")
    assert res["matches"] == []
    assert "failed" in res["reasons"][0].lower()


def test_reverse_image_skips_without_key(monkeypatch):
    monkeypatch.setattr(verify, "GOOGLE_VISION_KEY", "")
    res = verify.reverse_image_lookup(b"img-bytes", "Breaking news today")
    assert res["pages"] == []
    assert "skipped" in res["reasons"][0].lower()


def test_reverse_image_flags_old_appearance(monkeypatch):
    monkeypatch.setattr(verify, "GOOGLE_VISION_KEY", "vision-key")
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "responses": [
            {
                "webDetection": {
                    "pagesWithMatchingImages": [
                        {
                            "url": "https://news.example.com/2017/08/old-storm",
                            "pageTitle": "<b>Storm</b> damage in 2017",
                        }
                    ],
                    "bestGuessLabels": [{"label": "2017 storm photo"}],
                }
            }
        ]
    }
    with patch("verify.requests.post", return_value=mock_resp):
        res = verify.reverse_image_lookup(b"img-bytes", "Breaking storm happening today in 2026")
    assert res["old_appearance"] is True
    assert res["earliest_year"] == 2017
    assert len(res["pages"]) == 1
    assert len(res["sources"]) == 1


def test_url_engine_extract_and_mock_fetch():
    html = (
        "<html><head><meta property='og:title' content='City Opens Solar Grid'>"
        "<script>alert(1)</script></head>"
        "<body><nav>Menu</nav><article>"
        "<p>The city launched a new 50 MW community solar project on Monday.</p>"
        "</article></body></html>"
    )
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
    mock_resp.text = html
    with patch("url_engine.requests.get", return_value=mock_resp):
        title, text = url_engine.fetch_url_text("https://example.com/solar")
    assert title == "City Opens Solar Grid"
    assert "50 MW community solar" in text
    assert "Menu" not in text and "alert(1)" not in text


def test_lang_utils_detect_and_translate_graceful():
    assert lang_utils.detect_language("Bengaluru is in India.") == "en"
    assert lang_utils.detect_language("नई दिल्ली भारत की राजधानी है।") == "hi"
    assert lang_utils.detect_language("ಬೆಂಗಳೂರು ಕರ್ನಾಟಕದ ರಾಜಧಾನಿಯಾಗಿದೆ.") == "kn"

    with patch("deep_translator.MyMemoryTranslator.translate", return_value="New Delhi is the capital of India."):
        txt, ok, reason = lang_utils.translate_to_english("नई दिल्ली भारत की राजधानी है।", "hi")
    assert ok is True
    assert "New Delhi" in txt
    assert "Hindi" in reason
