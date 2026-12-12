"""TruthLens API.  Run:  uvicorn main:app --reload --port 8000"""
import logging
import os
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import closing
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import claim_verify
import auth
import auth_routes
import db
import fusion
import lang_utils
import media_engine
import share_routes
import text_engine
import url_engine
import verify

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("truthlens")

MAX_UPLOAD_MB = max(1, int(os.getenv("MAX_UPLOAD_MB", "25")))
MAX_BYTES = MAX_UPLOAD_MB * 1024 * 1024
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "60"))
RATE_LIMIT_WINDOW_SEC = max(1, int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60")))

_cors_raw = os.getenv("CORS_ORIGINS", "*").strip()
CORS_ORIGINS = [x.strip() for x in _cors_raw.split(",") if x.strip()] or ["*"]

app = FastAPI(title="TruthLens API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

DB = db.DB_PATH
DECISIVE_WEIGHT = 1.5  # a confirmed or contradicted claim outweighs writing-style signals
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_and_log(request: Request, call_next):
    start = time.perf_counter()
    if (
        RATE_LIMIT_REQUESTS > 0
        and request.method != "OPTIONS"
        and request.url.path != "/health"
    ):
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = _rate_buckets[client_ip]
        cutoff = now - RATE_LIMIT_WINDOW_SEC
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_REQUESTS:
            logger.warning("Rate limit exceeded for %s on %s", client_ip, request.url.path)
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests, please wait a moment and try again."},
            )
        bucket.append(now)

    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info("%s %s -> %s (%.1f ms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


def _init_db():
    db.DB_PATH = DB
    with closing(sqlite3.connect(DB)) as c:
        c.execute("CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, content TEXT, verdict TEXT, note TEXT)")
        c.commit()
    db.init_db(DB)


_init_db()
app.include_router(auth_routes.router)
app.include_router(share_routes.router)


def _save_check_history(result: dict, content: str, check_type: str, user: dict | None):
    if not isinstance(user, dict):
        return
    db.save_report(
        content=content,
        verdict=result["verdict"],
        user_id=user["id"],
        check_type=check_type,
        confidence=result["confidence"],
        fake_score=result["fake_score"],
        reasons=result.get("reasons", []),
        sources=result.get("sources", []),
        db_path=DB,
    )


class TextIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=10000)
    lang: str = Field("en", max_length=16)


class UrlIn(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    lang: str = Field("en", max_length=16)


class ReportIn(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    verdict: Literal["Real", "Fake", "Uncertain"]
    note: str = Field("", max_length=500)


def build_verify_part(text: str, lang: str = "en", title: str = ""):
    """Run fact-check API + Wikipedia claim check. Returns (verify_part, sources)."""
    claim = text_engine.extract_claim(text, title=title)
    fc = verify.fact_check(claim, lang)
    cv = claim_verify.verify_claim(claim)
    reasons = fc["reasons"] + cv["reasons"]
    sources = fc["matches"] + cv["sources"]

    if fc["found_false"] or cv["status"] == "contradicted":
        part = {"fake_score": 0.95, "weight": DECISIVE_WEIGHT, "evidence": True}
    elif cv["status"] == "supported":
        part = {"fake_score": 0.1, "weight": DECISIVE_WEIGHT, "evidence": True}
    else:
        part = {"fake_score": 0.4, "evidence": bool(fc["matches"])}
    part["reasons"] = reasons
    return part, sources


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/check-text")
def check_text(body: TextIn, user: dict | None = Depends(auth.get_optional_user)):
    text = body.text.strip()
    if len(text) < 10:
        raise HTTPException(400, "Please enter at least 10 characters")
    prep = lang_utils.prepare_for_verification(text, body.lang)
    verify_text = prep["verify_text"]
    verify_lang = "en" if prep["was_translated"] else prep["detected_lang"]

    t = text_engine.analyze(verify_text)
    verify_part, sources = build_verify_part(verify_text, verify_lang)
    result = fusion.fuse({"text": t, "verify": verify_part})
    if prep["reason"]:
        result["reasons"] = [prep["reason"]] + result["reasons"]
    result["sources"] = sources
    result["detected_lang"] = prep["detected_lang"]
    result["original_text"] = text
    if prep["was_translated"]:
        result["translated_text"] = verify_text
    _save_check_history(result, text, "text", user)
    return result


@app.post("/check-url")
def check_url(body: UrlIn, user: dict | None = Depends(auth.get_optional_user)):
    try:
        clean_url = url_engine.validate_http_url(body.url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        title, article_text = url_engine.fetch_url_text(clean_url)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(422, f"Could not fetch this URL: {type(e).__name__}")

    combined = f"{title}. {article_text}".strip() if title else article_text
    prep = lang_utils.prepare_for_verification(combined, body.lang)
    verify_text = prep["verify_text"]
    verify_lang = "en" if prep["was_translated"] else prep["detected_lang"]
    verify_title = title
    if title and prep["was_translated"]:
        t_prep = lang_utils.prepare_for_verification(title, prep["detected_lang"])
        verify_title = t_prep["verify_text"]

    t = text_engine.analyze(verify_text)
    verify_part, sources = build_verify_part(verify_text, verify_lang, title=verify_title)
    result = fusion.fuse({"text": t, "verify": verify_part})
    if prep["reason"]:
        result["reasons"] = [prep["reason"]] + result["reasons"]
    result["sources"] = sources
    result["title"] = title
    result["url"] = clean_url
    result["detected_lang"] = prep["detected_lang"]
    if prep["was_translated"]:
        result["translated_text"] = verify_title or verify_text[:300]
    _save_check_history(result, combined, "url", user)
    return result


@app.post("/check-media")
async def check_media(
    file: UploadFile = File(...),
    caption: str = Form("", max_length=2000),
    user: dict | None = Depends(auth.get_optional_user),
):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Uploaded file is empty")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"File too large (max {MAX_UPLOAD_MB} MB)")
    kind = (file.content_type or "").split("/")[0]
    try:
        if kind == "image":
            m = media_engine.analyze_image(data)
        elif kind == "video":
            m = media_engine.analyze_video(data)
        else:
            raise HTTPException(400, "Upload an image or a video")
    except HTTPException:
        raise
    except ValueError as e:
        msg = str(e)
        status = 413 if "max size" in msg.lower() else 422
        raise HTTPException(status, msg)
    except Exception as e:
        raise HTTPException(422, f"Could not read this file: {type(e).__name__}")

    parts = {"media": m}
    sources = []
    extra_reasons = []
    web_pages = []

    if kind == "image":
        rev = verify.reverse_image_lookup(data, caption)
        web_pages = rev["pages"]
        extra_reasons.extend(rev["reasons"])
        sources.extend(rev["sources"])
    else:
        rev = {"best_guess": "", "old_appearance": False, "pages": [], "reasons": [], "sources": []}

    if caption.strip():
        cap_prep = lang_utils.prepare_for_verification(caption.strip())
        cap_verify_text = cap_prep["verify_text"]
        cap_lang = "en" if cap_prep["was_translated"] else cap_prep["detected_lang"]
        parts["text"] = text_engine.analyze(cap_verify_text)
        verify_part, verify_sources = build_verify_part(cap_verify_text, cap_lang)
        if rev["old_appearance"]:
            verify_part["fake_score"] = max(verify_part["fake_score"], 0.78)
            verify_part["weight"] = max(verify_part.get("weight", 0.2), 1.0)
        lang_reasons = [cap_prep["reason"]] if cap_prep["reason"] else []
        verify_part["reasons"] = lang_reasons + verify_part["reasons"] + extra_reasons
        parts["verify"] = verify_part
        sources = verify_sources + sources
    else:
        # Run Fact Check API on extracted claim from reverse-image label/title if available
        rev_claim = rev["best_guess"] or (rev["pages"][0]["title"] if rev["pages"] else "")
        fc = verify.fact_check(text_engine.extract_claim(rev_claim) if rev_claim else "")
        extra_reasons.extend(fc["reasons"])
        sources = fc["matches"] + sources
        if fc["found_false"]:
            parts["verify"] = {
                "fake_score": 0.95,
                "weight": DECISIVE_WEIGHT,
                "evidence": True,
                "reasons": extra_reasons,
            }
        elif rev["old_appearance"]:
            parts["verify"] = {
                "fake_score": 0.75,
                "weight": 0.8,
                "evidence": False,
                "reasons": extra_reasons,
            }
        elif fc["matches"]:
            parts["verify"] = {
                "fake_score": 0.4,
                "evidence": True,
                "reasons": extra_reasons,
            }
        else:
            m["reasons"] = list(m.get("reasons", [])) + extra_reasons

    result = fusion.fuse(parts)
    result["sources"] = sources
    if web_pages:
        result["web_pages"] = web_pages
    if isinstance(m, dict):
        if m.get("dimensions"):
            result["dimensions"] = m["dimensions"]
        if m.get("model_score") is not None:
            result["media_model_score"] = m["model_score"]
        if m.get("avg_score") is not None:
            result["video_avg_score"] = m["avg_score"]
            result["video_max_score"] = m["max_score"]
            result["video_fake_frames"] = m["fake_frames"]
            result["video_total_frames"] = m["total_frames"]
            result["video_faces_detected"] = m["faces_detected"]
    _save_check_history(
        result,
        caption.strip() or f"[{kind} upload checked]",
        kind,
        user,
    )
    return result


@app.post("/report")
def report(body: ReportIn, user: dict | None = Depends(auth.get_optional_user)):
    db.save_report(
        content=body.content.strip()[:2000],
        verdict=body.verdict,
        note=body.note.strip(),
        user_id=user["id"] if isinstance(user, dict) else None,
        check_type="report",
        is_community=True,
        db_path=DB,
    )
    return {"saved": True}


@app.get("/reports")
def reports():
    with closing(sqlite3.connect(DB)) as c:
        rows = c.execute("SELECT id, content, verdict, note FROM reports ORDER BY id DESC LIMIT 50").fetchall()
    return [{"id": r[0], "content": r[1], "verdict": r[2], "note": r[3]} for r in rows]
