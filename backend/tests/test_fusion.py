import fusion


def test_fusion_empty_returns_uncertain():
    res = fusion.fuse({})
    assert res["verdict"] == "Uncertain"
    assert res["confidence"] == 0
    assert res["fake_score"] == 0.5


def test_fusion_real_requires_source_evidence():
    # Low fake_score without verify evidence MUST be Uncertain, never Real
    res = fusion.fuse({"text": {"fake_score": 0.1, "reasons": ["Neutral writing"]}})
    assert res["verdict"] == "Uncertain"
    assert any("no source confirmed" in r.lower() for r in res["reasons"])


def test_fusion_real_with_evidence():
    res = fusion.fuse({
        "text": {"fake_score": 0.2, "reasons": ["Neutral"]},
        "verify": {"fake_score": 0.1, "weight": 1.5, "evidence": True, "reasons": ["Wikipedia supports"]},
    })
    assert res["verdict"] == "Real"
    assert res["confidence"] >= 80


def test_fusion_fake_above_threshold():
    res = fusion.fuse({
        "media": {"fake_score": 0.92, "reasons": ["Detector gives 92% chance this image is AI-generated"]},
    })
    assert res["verdict"] == "Fake"
    assert res["confidence"] == 92


def test_fusion_mixed_signals_uncertain():
    res = fusion.fuse({
        "text": {"fake_score": 0.5, "reasons": ["Mixed"]},
        "verify": {"fake_score": 0.45, "evidence": False, "reasons": ["Unclear"]},
    })
    assert res["verdict"] == "Uncertain"
    assert any("mixed" in r.lower() for r in res["reasons"])
