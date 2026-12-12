"""JWT authentication, bcrypt password hashing, and role dependencies."""
import datetime
import hashlib
import os
import re

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException

import db

DEFAULT_INSECURE_SECRET = "dev-insecure-change-me-truthlens"
ENV = os.getenv("ENV", "development").strip().lower()
JWT_SECRET = os.getenv("JWT_SECRET", DEFAULT_INSECURE_SECRET).strip() or DEFAULT_INSECURE_SECRET
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256").strip()
JWT_EXPIRE_MINUTES = max(5, int(os.getenv("JWT_EXPIRE_MINUTES", "120")))
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
AUTH_RATE_LIMIT_REQUESTS = int(os.getenv("AUTH_RATE_LIMIT_REQUESTS", "5"))
AUTH_RATE_LIMIT_WINDOW_SEC = max(1, int(os.getenv("AUTH_RATE_LIMIT_WINDOW_SEC", "60")))

if ENV == "production" and JWT_SECRET == DEFAULT_INSECURE_SECRET:
    raise RuntimeError("JWT_SECRET must be set to a strong non-default secret when ENV=production")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(email: str) -> str:
    clean = (email or "").strip().lower()
    if not clean or len(clean) > 254 or not _EMAIL_RE.match(clean):
        raise ValueError("Please enter a valid email address")
    return clean


def validate_password(password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password) > 128:
        raise ValueError("Password must be at most 128 characters long")
    return password


def hash_password(password: str) -> str:
    encoded = password.encode("utf-8")
    if len(encoded) > 72:
        digest = hashlib.sha256(encoded).digest()
        return "sha256$" + bcrypt.hashpw(digest, bcrypt.gensalt()).decode("utf-8")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        encoded = password.encode("utf-8")
        if password_hash.startswith("sha256$"):
            encoded = hashlib.sha256(encoded).digest()
            password_hash = password_hash.removeprefix("sha256$")
        elif len(encoded) > 72:
            return False
        return bcrypt.checkpw(encoded, password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user: dict) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    exp = now + datetime.timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user["id"]),
        "role": user.get("role", "user"),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def get_optional_user(authorization: str | None = Header(default=None)) -> dict | None:
    token = _extract_bearer(authorization)
    if not token:
        return None
    payload = decode_token(token)
    if not payload or not payload.get("sub"):
        return None
    try:
        uid = int(payload["sub"])
    except (TypeError, ValueError):
        return None
    user = db.get_user_by_id(uid)
    if not user or not user.get("is_active"):
        return None
    return user


def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    token = _extract_bearer(authorization)
    if not token:
        raise HTTPException(401, "Authentication required")
    payload = decode_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(401, "Invalid or expired token")
    try:
        uid = int(payload["sub"])
    except (TypeError, ValueError):
        raise HTTPException(401, "Invalid token")
    user = db.get_user_by_id(uid)
    if not user:
        raise HTTPException(401, "User account not found")
    if not user.get("is_active"):
        raise HTTPException(403, "Account is disabled")
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    return user
