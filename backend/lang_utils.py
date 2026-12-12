"""Language detection and English translation helpers for multilingual claims (en, hi, kn, etc.)."""
import os
import re

LANG_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "kn": "Kannada",
}

TRANSLATION_MODEL = os.getenv("TRANSLATION_MODEL", "").strip()
_hf_translators = {}


ENGLISH_HINTS = {
    "the", "is", "are", "was", "were", "in", "on", "of", "and", "to", "a", "an",
    "for", "that", "this", "with", "from", "by", "not", "it", "as", "be",
}


def detect_language(text: str) -> str:
    """Detect ISO-639-1 language code. Uses fast script checks for Hindi/Kannada, then langdetect."""
    sample = (text or "").strip()
    if not sample:
        return "en"

    # Deterministic Unicode script checks for Devanagari (Hindi) and Kannada
    if re.search(r"[\u0900-\u097F]", sample):
        return "hi"
    if re.search(r"[\u0C80-\u0CFF]", sample):
        return "kn"

    try:
        from langdetect import DetectorFactory, detect_langs

        DetectorFactory.seed = 0
        langs = detect_langs(sample[:1000])
        if not langs:
            return "en"
        top = langs[0]
        code = top.lang.lower().split("-")[0] or "en"
        words = set(re.findall(r"[a-z]+", sample.lower()))
        if sample.isascii() and (
            any(l.lang.startswith("en") and l.prob >= 0.2 for l in langs)
            or len(words & ENGLISH_HINTS) >= 2
            or (len(words) <= 6 and len(words & ENGLISH_HINTS) >= 1)
        ):
            return "en"
        return code
    except Exception:
        return "en"


def _translate_hf(text: str, src_lang: str) -> str:
    from transformers import pipeline

    key = (TRANSLATION_MODEL, src_lang)
    if key not in _hf_translators:
        _hf_translators[key] = pipeline("translation", model=TRANSLATION_MODEL)
    out = _hf_translators[key](text[:1000])
    return str(out[0]["translation_text"]).strip()


def translate_to_english(text: str, src_lang: str) -> tuple[str, bool, str | None]:
    """Translate non-English text to English for verification.

    Returns (text_for_verification, was_translated, reason_or_none).
    Fails gracefully if offline or translation service fails.
    """
    clean = (text or "").strip()
    code = (src_lang or "en").lower().split("-")[0]
    if not clean or code == "en":
        return clean, False, None

    lang_label = LANG_NAMES.get(code, code)

    if TRANSLATION_MODEL:
        try:
            translated = _translate_hf(clean, code)
            if translated:
                return (
                    translated,
                    True,
                    f"Detected language: {lang_label} ({code}); translated to English for verification",
                )
        except Exception:
            pass

    try:
        from deep_translator import GoogleTranslator, MyMemoryTranslator

        mymemory_map = {"hi": "hi-IN", "kn": "kn-IN"}
        src_mm = mymemory_map.get(code, code)
        last_err = None
        for fn in (
            lambda: MyMemoryTranslator(source=src_mm, target="en-US").translate(clean[:500]),
            lambda: GoogleTranslator(source=code, target="en").translate(clean[:3000]),
        ):
            try:
                translated = fn()
                if translated and translated.strip():
                    return (
                        translated.strip(),
                        True,
                        f"Detected language: {lang_label} ({code}); translated to English for verification",
                    )
            except Exception as exc:
                last_err = exc
        if last_err is not None:
            raise last_err
    except Exception as e:
        return (
            clean,
            False,
            f"Detected language: {lang_label} ({code}), but translation failed ({type(e).__name__}); checking original text",
        )

    return (
        clean,
        False,
        f"Detected language: {lang_label} ({code}); checking original text",
    )


def prepare_for_verification(text: str, hint_lang: str = "en") -> dict:
    """Detect language and translate to English when needed, preserving original text."""
    detected = detect_language(text)
    if detected == "en" and hint_lang and hint_lang not in ("en", "auto"):
        # Only trust hint_lang if text is non-ASCII or short ambiguous text
        if not text.isascii():
            detected = hint_lang

    verify_text, was_translated, reason = translate_to_english(text, detected)
    return {
        "original_text": text,
        "detected_lang": detected,
        "verify_text": verify_text,
        "was_translated": was_translated,
        "reason": reason,
    }
