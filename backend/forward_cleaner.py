"""WhatsApp-forward cleaner: strips chain-letter noise, detects pressure tactics, and extracts the main claim."""
import json
import os
import re

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "forward_phrases.json")

with open(DATA_PATH, encoding="utf-8") as _f:
    _PHRASES = json.load(_f)

_WA_HEADER_RE = re.compile(
    r"^(?:\[\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?\]|\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}(?:\s*[APap][Mm])?\s*-)\s*[^:\n]{1,60}:\s*"
)
_BAIT_URL_RE = re.compile(
    r"https?://(?:bit\.ly|tinyurl\.com|t\.co|rb\.gy|wa\.me|chat\.whatsapp\.com|t\.me)/\S+|https?://\S+",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-]{7,13}\d)")
_EMOJI_SPAM_RE = re.compile(
    r"([\U0001F300-\U0001FAFF\u2600-\u27BF\u203C\u2049])\s*(?:\1\s*){1,}|[\U0001F6A8\U0001F449\U0001F64F\U0001F525\u26A0\uFE0F\u203C\u2757]{2,}",
    re.UNICODE,
)
_CHAIN_COUNT_RE = re.compile(
    r"(?:forward|send|share)\s+(?:this\s+)?(?:to|with)\s+(\d+)\s+(?:people|friends|contacts|groups|members)|(\d+)\s+(?:लोगों|ग्रुप|ಜನರಿಗೆ|ಗುಂಪುಗಳಿಗೆ)",
    re.IGNORECASE,
)
_AUTHORITY_CLAIM_RE = re.compile(
    r"\b(" + "|".join(re.escape(a) for a in _PHRASES["authority_names"]) + r")\b\s+(?:says|said|confirmed|announced|declared|warns|approved|banned|ने कहा|घोषणा|ತಿಳಿಸಿದೆ|ಹೇಳಿದೆ)",
    re.IGNORECASE,
)


def _detect_flags(raw_text: str) -> list[str]:
    flags = []
    low = raw_text.lower()

    m_chain = _CHAIN_COUNT_RE.search(raw_text)
    if m_chain:
        count = m_chain.group(1) or m_chain.group(2)
        flags.append(f"Chain-message pressure: asks you to forward to {count} people")
    elif any(k in low for k in ("forwarded many times", "कई बार फ़ॉरवर्ड", "ಹಲವು ಬಾರಿ ಫಾರ್ವರ್ಡ್")):
        flags.append("Chain-message marker: message was forwarded many times")

    if any(k.lower() in low for k in _PHRASES["urgency_keywords"]):
        flags.append("Urgency pressure: urges immediate sharing or warns it will be deleted")

    if any(k.lower() in low for k in _PHRASES["threat_keywords"]):
        flags.append("Threat or superstition pressure: warns of harm or bad luck if not shared")

    if any(k.lower() in low for k in _PHRASES["conspiracy_keywords"]):
        flags.append("Conspiracy framing: claims doctors, media, or authorities are hiding the truth")

    m_auth = _AUTHORITY_CLAIM_RE.search(raw_text)
    has_official_link = bool(re.search(r"https?://[^\s]*(?:gov|who\.int|icmr|bbc|reuters|apnews)", low))
    if m_auth and not has_official_link:
        flags.append(
            f"Unverified authority claim: cites {m_auth.group(1)} without a verifiable official source link"
        )

    return flags


def clean_forward(text: str) -> dict:
    """Clean a WhatsApp-style forwarded message and extract its main factual claim.

    Returns {"claim": str, "removed": list[str], "flags": list[str]}.
    """
    raw = (text or "").strip()
    if not raw:
        return {"claim": "", "removed": [], "flags": []}

    flags = _detect_flags(raw)
    removed = []
    seen_lines = set()
    cleaned_lines = []

    for orig_line in raw.splitlines():
        line = orig_line.strip()
        if not line:
            continue

        # Strip WhatsApp timestamp/sender prefix
        m_hdr = _WA_HEADER_RE.match(line)
        if m_hdr:
            removed.append(m_hdr.group(0).strip())
            line = line[m_hdr.end():].strip()

        # Deduplicate repeated lines
        norm = re.sub(r"\s+", " ", line).lower()
        if norm in seen_lines:
            removed.append(f"Repeated line: {line[:80]}")
            continue
        seen_lines.add(norm)

        # Strip regex chain-letter phrases first
        for pat in _PHRASES["noise_regexes"]:
            for m in re.finditer(pat, line, re.IGNORECASE):
                removed.append(m.group(0).strip())
            line = re.sub(pat, " ", line, flags=re.IGNORECASE)

        # Strip known English/Hindi/Kannada noise phrases
        for phrase in sorted(_PHRASES["noise_phrases"], key=len, reverse=True):
            pat = re.compile(re.escape(phrase), re.IGNORECASE)
            if pat.search(line):
                removed.append(phrase)
                line = pat.sub(" ", line)

        # Strip bait URLs and phone numbers
        for m in _BAIT_URL_RE.finditer(line):
            removed.append(m.group(0))
        line = _BAIT_URL_RE.sub(" ", line)

        for m in _PHONE_RE.finditer(line):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) >= 8:
                removed.append(m.group(0).strip())
                line = line.replace(m.group(0), " ")

        # Strip emoji spam clusters
        for m in _EMOJI_SPAM_RE.finditer(line):
            removed.append(m.group(0).strip())
        line = _EMOJI_SPAM_RE.sub(" ", line)

        # Clean leftover punctuation/whitespace
        line = re.sub(r"\s+", " ", line).strip(" \t\r\n-*•|:;,.!।")
        if len(line) >= 4:
            # Keep sentence terminal punctuation if original line ended with one
            if orig_line.strip().endswith((".", "?", "!", "।")):
                term = orig_line.strip()[-1]
                line = f"{line}{term}"
            cleaned_lines.append(line)

    joined = " ".join(cleaned_lines).strip()
    if not joined:
        return {"claim": "", "removed": list(dict.fromkeys(removed)), "flags": flags}

    # Extract first 1-3 meaningful sentences
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", joined) if len(s.strip()) >= 10]
    if sentences:
        claim = " ".join(sentences[:3])[:450].strip()
    else:
        claim = joined[:450].strip()

    return {
        "claim": claim,
        "removed": list(dict.fromkeys(r for r in removed if r)),
        "flags": flags,
    }
