"""Public, revocable share links and PNG result cards."""
import hashlib
import hmac
import os
import secrets
from typing import Literal

import auth
import card_gen
import db
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

router = APIRouter()


class CardRequest(BaseModel):
    verdict: Literal["Real", "Fake", "Uncertain"]
    confidence: int = Field(..., ge=0, le=100)
    fake_score: float = Field(0.5, ge=0, le=1)
    reasons: list[str] = Field(default_factory=list)
    sources: list[dict] = Field(default_factory=list)
    claim_text: str = Field("", max_length=20000)
    original_text: str = Field("", max_length=20000)
    cleaned_claim: str = Field("", max_length=20000)
    title: str = Field("", max_length=20000)
    check_type: str = Field("text", max_length=32)
    include_claim: bool | None = None


class DeleteShareRequest(BaseModel):
    delete_token: str | None = Field(default=None, max_length=128)


def _base_url(request: Request) -> str:
    configured = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return configured or str(request.base_url).rstrip("/")


def _not_found() -> HTTPException:
    return HTTPException(404, "Shared result not found")


@router.post("/card")
def create_share_card(
    body: CardRequest,
    request: Request,
    user: dict | None = Depends(auth.get_optional_user),
):
    check_type = body.check_type.strip().lower()
    media_check = check_type in {"media", "image", "video"}
    include_claim = body.include_claim if body.include_claim is not None else not media_check
    claim_text = (
        body.claim_text.strip()
        or body.cleaned_claim.strip()
        or body.original_text.strip()
        or body.title.strip()
    )
    guest_delete_token = secrets.token_urlsafe(32) if not isinstance(user, dict) else None
    delete_token_hash = (
        hashlib.sha256(guest_delete_token.encode("utf-8")).hexdigest()
        if guest_delete_token
        else None
    )
    saved = db.save_report(
        content=claim_text,
        verdict=body.verdict,
        user_id=user["id"] if isinstance(user, dict) else None,
        check_type=f"share:{check_type or 'text'}",
        confidence=body.confidence,
        fake_score=body.fake_score,
        reasons=body.reasons,
        sources=body.sources,
        include_claim=include_claim,
        delete_token_hash=delete_token_hash,
    )
    base = _base_url(request)
    response = {
        "public_id": saved["public_id"],
        "share_url": f"{base}/r/{saved['public_id']}",
        "card_url": f"{base}/card/{saved['public_id']}.png",
    }
    if guest_delete_token:
        response["delete_token"] = guest_delete_token
    return response


@router.get("/card/{public_id}.png")
def get_share_card(public_id: str):
    report = db.get_share_by_public_id(public_id)
    if not report:
        raise _not_found()
    try:
        png = card_gen.render_result_card_png(
            verdict=report.get("verdict") or "Uncertain",
            confidence=report.get("confidence") or 0,
            reasons=report.get("reasons") or [],
            sources=report.get("sources") or [],
            claim_text=report.get("content") or "",
            include_claim=report.get("include_claim", True),
            created_at=report.get("created_at") or "",
        )
    except RuntimeError as exc:
        raise HTTPException(503, f"Could not render result card: {exc}") from exc
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="truthlens-{public_id}.png"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/r/{public_id}", response_class=HTMLResponse)
def get_share_page(public_id: str, request: Request):
    report = db.get_share_by_public_id(public_id)
    if not report:
        raise _not_found()
    html = card_gen.render_share_html(report, _base_url(request))
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.delete("/r/{public_id}")
def delete_share(
    public_id: str,
    body: DeleteShareRequest | None = None,
    user: dict | None = Depends(auth.get_optional_user),
):
    report = db.get_share_by_public_id(public_id)
    if not report:
        raise _not_found()

    owner_id = report.get("user_id")
    if owner_id is not None:
        if not isinstance(user, dict) or user["id"] != owner_id:
            raise HTTPException(403, "Only the owner can delete this shared result")
    else:
        supplied_token = body.delete_token if body else ""
        stored_hash = report.get("delete_token_hash") or ""
        supplied_hash = hashlib.sha256(supplied_token.encode("utf-8")).hexdigest()
        if not stored_hash or not hmac.compare_digest(supplied_hash, stored_hash):
            raise HTTPException(403, "A valid guest delete token is required")

    if not db.delete_share_by_public_id(public_id):
        raise _not_found()
    return {"deleted": True}
