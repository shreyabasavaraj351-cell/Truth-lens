"""Claim verification: search Wikipedia for the claim, then use a Hugging Face NLI model
to check whether the Wikipedia text supports or contradicts it.

Result status: "supported" | "contradicted" | "unknown".
Needs: pip install torch transformers requests
"""
import os
import re

import requests

NLI_MODEL = os.getenv("NLI_MODEL", "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli").strip()
SUPPORT_T = float(os.getenv("NLI_SUPPORT", "0.85"))  # min entailment probability to call it supported
CONTRA_T = float(os.getenv("NLI_CONTRA", "0.85"))    # min contradiction probability to call it contradicted
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "10"))
WIKI_API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "TruthLens/0.1 (student hackathon project)"}

_pipe = None
_load_failed = False


def _load():
    global _pipe, _load_failed
    if _pipe is None and not _load_failed:
        try:
            from transformers import pipeline

            _pipe = pipeline("text-classification", model=NLI_MODEL)
        except Exception:
            _load_failed = True
    return _pipe


def search_wikipedia(claim: str, limit: int = 3):
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": claim,
        "gsrlimit": limit, "prop": "extracts|info", "exintro": 1, "explaintext": 1,
        "exlimit": limit, "inprop": "url", "redirects": 1,
    }
    r = requests.get(WIKI_API, params=params, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", {})
    ordered = sorted(pages.values(), key=lambda p: p.get("index", 99))
    return [{"title": p.get("title", ""), "url": p.get("fullurl", ""), "text": p.get("extract", "")} for p in ordered]


def _sentences(text: str, max_n: int = 6):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if len(p) > 20][:max_n]


def _score(pipe, premises, claim):
    """Return a list of (entailment, contradiction) probabilities, one per premise."""
    inputs = [{"text": p, "text_pair": claim} for p in premises]
    outputs = pipe(inputs, top_k=None, batch_size=8, truncation=True)
    scores = []
    for out in outputs:
        ent = con = 0.0
        for item in out:
            label = str(item["label"]).lower()
            if label.startswith("entail"):
                ent = float(item["score"])
            elif label.startswith("contra"):
                con = float(item["score"])
        scores.append((ent, con))
    return scores


def verify_claim(claim: str) -> dict:
    unknown = {"status": "unknown", "sources": []}
    if len(claim.strip()) < 10:
        return {**unknown, "reasons": []}
    try:
        pages = search_wikipedia(claim)
    except Exception as e:
        return {**unknown, "reasons": [f"Wikipedia lookup failed: {type(e).__name__}"]}
    if not pages:
        return {**unknown, "reasons": ["No related Wikipedia article found"]}

    pipe = _load()
    if pipe is None:
        return {**unknown, "reasons": ["Claim-checking model could not be loaded (is transformers installed?)"]}

    best_ent = (0.0, None)  # (score, page)
    best_con = (0.0, None)
    for page in pages:
        sents = _sentences(page["text"])
        if not sents:
            continue
        for ent, con in _score(pipe, sents, claim):
            if ent > best_ent[0]:
                best_ent = (ent, page)
            if con > best_con[0]:
                best_con = (con, page)

    ent, ent_page = best_ent
    con, con_page = best_con
    if con >= CONTRA_T and con > ent:
        return {
            "status": "contradicted",
            "reasons": [f"Wikipedia ({con_page['title']}) appears to contradict this claim ({con:.0%} confidence)"],
            "sources": [{"publisher": "Wikipedia", "rating": "contradicts claim", "url": con_page["url"]}],
        }
    if ent >= SUPPORT_T and ent > con:
        return {
            "status": "supported",
            "reasons": [f"Wikipedia ({ent_page['title']}) supports this claim ({ent:.0%} confidence)"],
            "sources": [{"publisher": "Wikipedia", "rating": "supports claim", "url": ent_page["url"]}],
        }
    return {**unknown, "reasons": ["Wikipedia text was not clear enough to confirm or contradict the claim"]}
