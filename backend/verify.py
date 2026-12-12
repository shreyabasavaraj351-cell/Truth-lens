"""Source verification using Google Fact Check Tools API and Google Cloud Vision Web Detection."""
import base64
import datetime
import os
import re
from urllib.parse import urlparse

import requests

API_KEY = os.getenv("FACTCHECK_API_KEY", "").strip()
GOOGLE_VISION_KEY = os.getenv("GOOGLE_VISION_KEY", "").strip()
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "10"))

URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
VISION_URL = "https://vision.googleapis.com/v1/images:annotate"
FALSE_WORDS = ("false", "fake", "misleading", "incorrect", "pants on fire", "mostly false", "scam")
RECENT_EVENT_WORDS = ("today", "yesterday", "breaking", "just now", "this week", "this morning", "this month", "recent")


def fact_check(claim: str, lang: str = "en") -> dict:
    """Return {"matches": [...], "found_false": bool, "reasons": [...]}."""
    if not API_KEY:
        return {"matches": [], "found_false": False, "reasons": ["Fact-check lookup skipped (no FACTCHECK_API_KEY set)"]}
    if not claim or len(claim.strip()) < 4:
        return {"matches": [], "found_false": False, "reasons": ["Fact-check lookup skipped (no claim text extracted)"]}
    try:
        r = requests.get(
            URL,
            params={"query": claim[:200], "key": API_KEY, "languageCode": lang, "pageSize": 5},
            timeout=REQUEST_TIMEOUT,
        )
        r.raise_for_status()
        claims = r.json().get("claims", [])
    except Exception as e:  # network or quota problems must never crash the app
        return {"matches": [], "found_false": False, "reasons": [f"Fact-check lookup failed: {type(e).__name__}"]}

    matches = []
    found_false = False
    for c in claims:
        for rev in c.get("claimReview", []):
            rating = rev.get("textualRating", "")
            if any(w in rating.lower() for w in FALSE_WORDS):
                found_false = True
            matches.append({
                "claim": c.get("text", "")[:160],
                "publisher": rev.get("publisher", {}).get("name", ""),
                "rating": rating,
                "url": rev.get("url", ""),
            })
    if matches:
        reasons = [f"{len(matches)} fact-check(s) found for a similar claim"]
        if found_false:
            reasons.append("At least one fact-checker rated a similar claim as false or misleading")
    else:
        reasons = ["No matching fact-check found (this does not prove the claim is true)"]
    return {"matches": matches[:5], "found_false": found_false, "reasons": reasons}


def _extract_years(text: str, max_year: int) -> list[int]:
    if not text:
        return []
    years = []
    for m in re.findall(r"(?<!\d)(199\d|20[0-2]\d)(?!\d)", text):
        y = int(m)
        if 1995 <= y <= max_year:
            years.append(y)
    return years


def _domain_name(url: str) -> str:
    try:
        return urlparse(url).netloc or "Web page"
    except Exception:
        return "Web page"


def reverse_image_lookup(image_bytes: bytes, caption: str = "") -> dict:
    """Look up where an image appeared online via Google Cloud Vision Web Detection.

    Skips cleanly if GOOGLE_VISION_KEY is not set or if network/API fails.
    """
    empty = {
        "pages": [],
        "best_guess": "",
        "old_appearance": False,
        "earliest_year": None,
        "reasons": [],
        "sources": [],
    }
    if not GOOGLE_VISION_KEY:
        return {**empty, "reasons": ["Reverse image lookup skipped (no GOOGLE_VISION_KEY set)"]}

    payload = {
        "requests": [
            {
                "image": {"content": base64.b64encode(image_bytes).decode("ascii")},
                "features": [{"type": "WEB_DETECTION", "maxResults": 10}],
            }
        ]
    }
    try:
        r = requests.post(VISION_URL, params={"key": GOOGLE_VISION_KEY}, json=payload, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        body = r.json()
        resp0 = (body.get("responses") or [{}])[0]
        if resp0.get("error"):
            msg = resp0["error"].get("message", "API error")
            return {**empty, "reasons": [f"Reverse image lookup error: {msg}"]}
        web = resp0.get("webDetection", {})
    except Exception as e:
        return {**empty, "reasons": [f"Reverse image lookup failed: {type(e).__name__}"]}

    current_year = datetime.datetime.now(datetime.timezone.utc).year
    raw_pages = web.get("pagesWithMatchingImages", []) or []
    pages = []
    found_years = []
    sources = []

    for p in raw_pages[:6]:
        url = (p.get("url") or "").strip()
        if not url:
            continue
        title = (p.get("pageTitle") or "").strip()
        # Strip simple HTML bold tags Vision sometimes includes in pageTitle
        title = re.sub(r"</?b>", "", title)
        yrs = _extract_years(f"{url} {title}", current_year)
        found_years.extend(yrs)
        year_hint = min(yrs) if yrs else None
        pages.append({"url": url, "title": title or _domain_name(url), "year": year_hint})
        sources.append({
            "publisher": title[:80] if title else _domain_name(url),
            "rating": f"image appeared online ({year_hint})" if year_hint else "image appeared online",
            "url": url,
        })

    guesses = web.get("bestGuessLabels", []) or []
    best_guess = (guesses[0].get("label") or "").strip() if guesses else ""

    reasons = []
    if pages:
        reasons.append(f"Reverse image search found {len(pages)} web page(s) where this image appeared")
    else:
        reasons.append("Reverse image search found no matching web pages")

    earliest_year = min(found_years) if found_years else None
    old_appearance = False
    cap_low = (caption or "").lower()
    cap_years = _extract_years(caption or "", current_year)
    claimed_year = max(cap_years) if cap_years else (current_year if any(w in cap_low for w in RECENT_EVENT_WORDS) else None)

    if earliest_year is not None:
        if claimed_year is not None and earliest_year <= claimed_year - 2:
            old_appearance = True
            reasons.append(
                f"Warning: image appeared online as early as {earliest_year}, long before the claimed event ({claimed_year})"
            )
        elif earliest_year <= current_year - 2 and caption.strip():
            old_appearance = True
            reasons.append(
                f"Image first appeared on the web around {earliest_year}; check whether it is reused out of context"
            )
        elif earliest_year <= current_year - 2:
            reasons.append(f"Image has older web appearances (earliest date hint: {earliest_year})")

    return {
        "pages": pages,
        "best_guess": best_guess,
        "old_appearance": old_appearance,
        "earliest_year": earliest_year,
        "reasons": reasons,
        "sources": sources,
    }
