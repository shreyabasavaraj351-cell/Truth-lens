"""Text credibility engine.

Uses a Hugging Face text-classification model if TEXT_MODEL is set,
otherwise falls back to a simple placeholder heuristic so the app runs on day 1.
"""
import os
import re

TEXT_MODEL = os.getenv("TEXT_MODEL", "").strip()
FAKE_LABELS = {x.strip().lower() for x in os.getenv("FAKE_LABELS", "fake,label_1").split(",") if x.strip()}

_pipe = None


def _load():
    global _pipe
    if _pipe is None and TEXT_MODEL:
        from transformers import pipeline  # imported lazily so the app starts without torch

        _pipe = pipeline("text-classification", model=TEXT_MODEL, truncation=True)
    return _pipe


SENSATIONAL = [
    "shocking", "you won't believe", "breaking", "share before", "they don't want you to know",
    "100% proof", "secret", "exposed", "miracle", "forward this", "urgent", "cure",
]


def _heuristic(text: str):
    reasons = []
    score = 0.3
    low = text.lower()
    hits = [w for w in SENSATIONAL if w in low]
    if hits:
        score += min(0.15 * len(hits), 0.4)
        reasons.append("Sensational wording found: " + ", ".join(hits[:3]))
    letters = [c for c in text if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.4:
        score += 0.15
        reasons.append("Excessive capital letters")
    if text.count("!") >= 3:
        score += 0.1
        reasons.append("Many exclamation marks")
    if not reasons:
        reasons.append("No obvious sensational language (placeholder check, plug in a real model)")
    return min(score, 0.95), reasons


def extract_claim(text: str, title: str = "") -> str:
    """Extract the main claim: prefer article title if provided, else first substantive sentence."""
    clean_title = (title or "").strip()
    if len(clean_title) >= 12:
        return clean_title[:200]
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if p.strip()]
    for part in parts:
        if len(part) >= 15:
            return part[:200]
    return (parts[0] if parts else text.strip())[:200]


def analyze(text: str) -> dict:
    pipe = _load()
    if pipe is None:
        score, reasons = _heuristic(text)
        return {"fake_score": score, "reasons": reasons, "engine": "heuristic-placeholder"}
    out = pipe(text[:2000])[0]
    label = str(out["label"]).lower()
    conf = float(out["score"])
    fake_score = conf if label in FAKE_LABELS else 1 - conf
    reasons = [f"Language model rated this text '{out['label']}' ({conf:.0%} confidence)"]
    return {"fake_score": fake_score, "reasons": reasons, "engine": TEXT_MODEL}
