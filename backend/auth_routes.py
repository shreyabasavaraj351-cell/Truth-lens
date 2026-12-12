"""Account, history, and administrator API routes."""
import sqlite3
import threading
import time
from collections import defaultdict, deque

import auth
import db
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

router = APIRouter()
_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempts_lock = threading.Lock()


class RegisterIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=128)


class NameIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(..., max_length=128)
    new_password: str = Field(..., min_length=1, max_length=128)


class AccountDeleteIn(BaseModel):
    password: str = Field(..., max_length=128)


class ActiveIn(BaseModel):
    is_active: bool


def _limit_auth_attempts(request: Request):
    if auth.AUTH_RATE_LIMIT_REQUESTS <= 0:
        return
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    cutoff = now - auth.AUTH_RATE_LIMIT_WINDOW_SEC
    with _attempts_lock:
        bucket = _attempts[ip]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= auth.AUTH_RATE_LIMIT_REQUESTS:
            raise HTTPException(429, "Too many sign-in attempts. Please wait a minute and try again.")
        bucket.append(now)


def _clean_user(user: dict) -> dict:
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "created_at": user["created_at"],
        "is_active": bool(user["is_active"]),
    }


def _password_user(user_id: int) -> dict:
    user = db.get_user_auth_by_id(user_id)
    if not user:
        raise HTTPException(401, "User account not found")
    return user


@router.post("/auth/register")
def register(body: RegisterIn, request: Request):
    _limit_auth_attempts(request)
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Please enter your name")
    try:
        email = auth.validate_email(body.email)
        password = auth.validate_password(body.password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    role = "admin" if email == auth.ADMIN_EMAIL else "user"
    try:
        user = db.create_user(name, email, auth.hash_password(password), role)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Unable to create an account with those details.") from exc
    token = auth.create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _clean_user(user)}


@router.post("/auth/login")
def login(body: LoginIn, request: Request):
    _limit_auth_attempts(request)
    invalid_credentials = HTTPException(401, "Invalid email or password")
    try:
        email = auth.validate_email(body.email)
    except ValueError:
        raise invalid_credentials
    user = db.get_user_by_email(email)
    if (
        not user
        or not user.get("is_active")
        or not auth.verify_password(body.password, user["password_hash"])
    ):
        raise invalid_credentials
    token = auth.create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _clean_user(user)}


@router.get("/auth/me")
def get_me(user: dict = Depends(auth.get_current_user)):
    return _clean_user(user)


@router.put("/auth/me")
def update_me(body: NameIn, user: dict = Depends(auth.get_current_user)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Please enter your name")
    updated = db.update_user_name(user["id"], name)
    if not updated:
        raise HTTPException(404, "User account not found")
    return _clean_user(updated)


@router.post("/auth/change-password")
def change_password(body: PasswordChangeIn, user: dict = Depends(auth.get_current_user)):
    private_user = _password_user(user["id"])
    if not auth.verify_password(body.current_password, private_user["password_hash"]):
        raise HTTPException(400, "Current password is incorrect")
    try:
        new_password = auth.validate_password(body.new_password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.update_user_password(user["id"], auth.hash_password(new_password))
    return {"updated": True}


@router.delete("/auth/me")
def delete_me(body: AccountDeleteIn, user: dict = Depends(auth.get_current_user)):
    private_user = _password_user(user["id"])
    if not auth.verify_password(body.password, private_user["password_hash"]):
        raise HTTPException(400, "Password confirmation is incorrect")
    db.delete_user_and_data(user["id"])
    return {"deleted": True}


def _history_response(item: dict) -> dict:
    return {
        "id": item["id"],
        "public_id": item.get("public_id"),
        "content": item.get("content") or "",
        "verdict": item.get("verdict"),
        "check_type": item.get("check_type") or "text",
        "confidence": item.get("confidence", 0),
        "fake_score": item.get("fake_score", 0.5),
        "reasons": item.get("reasons", []),
        "sources": item.get("sources", []),
        "created_at": item.get("created_at"),
    }


@router.get("/me/history")
def history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(auth.get_current_user),
):
    result = db.list_user_history(user["id"], page=page, page_size=page_size)
    return {
        **result,
        "items": [_history_response(item) for item in result["items"]],
    }


@router.get("/me/history/{history_id}")
def history_item(history_id: int, user: dict = Depends(auth.get_current_user)):
    item = db.get_user_history_item(user["id"], history_id)
    if not item:
        raise HTTPException(404, "History item not found")
    return _history_response(item)


@router.delete("/me/history/{history_id}")
def delete_history_item(history_id: int, user: dict = Depends(auth.get_current_user)):
    if not db.delete_user_history_item(user["id"], history_id):
        raise HTTPException(404, "History item not found")
    return {"deleted": True}


@router.delete("/me/history")
def delete_history(user: dict = Depends(auth.get_current_user)):
    return {"deleted": db.clear_user_history(user["id"])}


@router.get("/admin/users")
def admin_users(user: dict = Depends(auth.require_admin)):
    return {"items": db.list_all_users()}


@router.get("/admin/stats")
def admin_stats(user: dict = Depends(auth.require_admin)):
    return db.get_admin_stats()


@router.put("/admin/users/{user_id}/active")
def update_user_active(
    user_id: int,
    body: ActiveIn,
    user: dict = Depends(auth.require_admin),
):
    updated = db.set_user_active(user_id, body.is_active)
    if not updated:
        raise HTTPException(404, "User not found")
    return _clean_user(updated)
