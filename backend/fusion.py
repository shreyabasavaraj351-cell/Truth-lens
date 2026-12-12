"""Combine engine scores into one verdict with reasons."""

WEIGHTS = {"text": 0.4, "media": 0.4, "verify": 0.2}
FAKE_ABOVE = 0.65
REAL_BELOW = 0.35


def fuse(parts: dict) -> dict:
    """parts: {"text": {...}, "media": {...}, "verify": {...}} (any subset).

    Each part has "fake_score" (0 = looks real, 1 = looks fake) and "reasons".
    A part may set its own "weight" (decisive evidence gets a high one).
    The verify part sets "evidence": True when a source confirmed or contradicted the claim.
    Only engines that ran are used; weights are re-normalised.
    """
    used = {k: v for k, v in parts.items() if v and "fake_score" in v}
    if not used:
        return {"verdict": "Uncertain", "confidence": 0, "fake_score": 0.5, "reasons": ["Nothing to analyse"]}

    weight = {k: used[k].get("weight", WEIGHTS[k]) for k in used}
    total_w = sum(weight.values())
    score = sum(weight[k] * used[k]["fake_score"] for k in used) / total_w

    reasons = []
    for k in ("text", "media", "verify"):
        if k in used:
            reasons += used[k]["reasons"]

    has_evidence = bool(used.get("verify", {}).get("evidence"))

    if score >= FAKE_ABOVE:
        verdict, confidence = "Fake", score
    elif score <= REAL_BELOW and has_evidence:
        verdict, confidence = "Real", 1 - score
    else:
        verdict = "Uncertain"
        confidence = 1 - abs(score - 0.5) * 2 * 0.5
        if score <= REAL_BELOW:
            reasons.append("Writing looks neutral, but no source confirmed the claim")
        else:
            reasons.append("Signals are mixed, so a human check is recommended")

    return {
        "verdict": verdict,
        "confidence": round(confidence * 100),
        "fake_score": round(score, 3),
        "reasons": reasons,
    }
