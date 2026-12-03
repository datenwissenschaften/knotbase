import time
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import (
    create_access_token, create_refresh_token, generate_magic_link_token, get_db,
    hash_magic_link_token, is_admin_email, verify_token,
)
from backend.config import ENABLE_REGISTRATIONS, FRONTEND_URL, MAGIC_LINK_EXPIRY_MINUTES
from backend.db import (
    find_active_refresh_token, find_user_by_email, find_user_by_id, find_valid_magic_link,
    get_or_create_user, insert_magic_link, insert_refresh_token, mark_magic_link_used, revoke_refresh_token,
)
from backend.lib.email import send_magic_link_email
from backend.lib.validation import is_valid_email

router = APIRouter(prefix="/api/auth")


class MagicLinkRequestBody(BaseModel):
    email: str | None = None


class MagicLinkVerifyBody(BaseModel):
    token: str | None = None


class RefreshBody(BaseModel):
    refreshToken: str | None = None


class LogoutBody(BaseModel):
    refreshToken: str | None = None


# Simple in-process per-email throttle to keep the magic-link endpoint from being used to
# spam a mailbox. Not persistent/multi-worker-safe — matches the precedent in routers/public.py.
_rate_limit: dict[str, dict] = {}
_RATE_LIMIT_WINDOW_MS = 60_000
_RATE_LIMIT_MAX = 3


def _check_rate_limit(key: str) -> bool:
    now = time.time() * 1000
    current = _rate_limit.get(key)
    if not current or current["resetAt"] <= now:
        _rate_limit[key] = {"count": 1, "resetAt": now + _RATE_LIMIT_WINDOW_MS}
        return True
    if current["count"] >= _RATE_LIMIT_MAX:
        return False
    current["count"] += 1
    return True


def _issue_tokens(db: Session, user) -> dict:
    access_token = create_access_token({"userId": user.id, "email": user.email})
    refresh_jwt, jti, expires_at = create_refresh_token(user.id)
    insert_refresh_token(db, jti, user.id, expires_at)
    return {
        "accessToken": access_token,
        "refreshToken": refresh_jwt,
        "user": {"id": user.id, "email": user.email, "isAdmin": is_admin_email(user.email)},
    }


@router.get("/config")
def auth_config():
    return {"registrationsEnabled": ENABLE_REGISTRATIONS}


@router.post("/magic-link")
def request_magic_link(body: MagicLinkRequestBody, db: Session = Depends(get_db)):
    email = body.email
    if not isinstance(email, str) or not is_valid_email(email):
        raise HTTPException(status_code=400, detail="A valid email address is required")
    email = email.lower()

    if not _check_rate_limit(email):
        raise HTTPException(status_code=429, detail="Too many requests — please wait a minute and try again")

    if not find_user_by_email(db, email) and not ENABLE_REGISTRATIONS and not is_admin_email(email):
        raise HTTPException(status_code=403, detail="Registration is currently disabled")

    try:
        raw_token = generate_magic_link_token()
        link_id = "mlink_" + uuid.uuid4().hex[:12]
        expires_at = datetime.utcnow() + timedelta(minutes=MAGIC_LINK_EXPIRY_MINUTES)
        insert_magic_link(db, link_id, email, hash_magic_link_token(raw_token), expires_at)

        link = f"{FRONTEND_URL.rstrip('/')}/auth/callback?token={raw_token}"
        send_magic_link_email(email, link, MAGIC_LINK_EXPIRY_MINUTES)
    except Exception:
        raise HTTPException(status_code=500, detail="Could not send the magic link — please try again")

    return {"sent": True}


@router.post("/magic-link/verify")
def verify_magic_link(body: MagicLinkVerifyBody, db: Session = Depends(get_db)):
    raw_token = body.token
    if not isinstance(raw_token, str) or not raw_token:
        raise HTTPException(status_code=400, detail="Invalid or expired link")

    link = find_valid_magic_link(db, hash_magic_link_token(raw_token))
    if not link:
        raise HTTPException(status_code=400, detail="Invalid or expired link")

    mark_magic_link_used(db, link)
    user = get_or_create_user(db, link.email)
    return _issue_tokens(db, user)


@router.post("/refresh")
def refresh(body: RefreshBody, db: Session = Depends(get_db)):
    raw_token = body.refreshToken
    if not isinstance(raw_token, str) or not raw_token:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    payload = verify_token(raw_token, expected_type="refresh")
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    stored = find_active_refresh_token(db, payload.get("jti", ""))
    if not stored:
        raise HTTPException(status_code=401, detail="Refresh token expired or revoked")

    user = find_user_by_id(db, stored.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    # Rotate: the presented refresh token is single-use.
    revoke_refresh_token(db, stored.id)
    return _issue_tokens(db, user)


@router.post("/logout")
def logout(body: LogoutBody, db: Session = Depends(get_db)):
    raw_token = body.refreshToken
    if isinstance(raw_token, str) and raw_token:
        payload = verify_token(raw_token, expected_type="refresh")
        if payload and payload.get("jti"):
            revoke_refresh_token(db, payload["jti"])
    return {"ok": True}
