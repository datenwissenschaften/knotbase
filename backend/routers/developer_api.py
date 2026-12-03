"""API-key authenticated access to an assistant for server-side integrations."""

import hashlib
import json
import re
import secrets
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.analytics import record_event
from backend.auth import authenticate, find_chatbot_for_request, get_db
from backend.config import FRONTEND_URL
from backend.db import Chatbot
from backend.lib.link_tracking import add_utm_parameters
from backend.routers import public as public_router
from backend.routers.public import ChatBody

router = APIRouter()

_API_KEY_PREFIX = "kb_live_"
_MARKDOWN_LINK_RE = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")


def _hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def _owned_chatbot(db: Session, chatbot_id: str, user_id: str) -> Chatbot:
    chatbot = find_chatbot_for_request(db, chatbot_id, user_id)
    if not chatbot:
        raise HTTPException(status_code=404, detail="Assistant not found")
    return chatbot


def _api_key_status(chatbot: Chatbot) -> dict:
    return {
        "configured": bool(chatbot.developer_api_key_hash),
        "prefix": f"{chatbot.developer_api_key_prefix}…" if chatbot.developer_api_key_prefix else "",
        "createdAt": chatbot.developer_api_key_created_at.isoformat() + "Z"
        if chatbot.developer_api_key_created_at else None,
    }


@router.get("/api/chatbots/{chatbot_id}/developer-api-key")
def get_developer_api_key_status(
    chatbot_id: str,
    response: Response,
    user=Depends(authenticate),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return _api_key_status(_owned_chatbot(db, chatbot_id, user["userId"]))


@router.post("/api/chatbots/{chatbot_id}/developer-api-key")
def rotate_developer_api_key(
    chatbot_id: str,
    response: Response,
    user=Depends(authenticate),
    db: Session = Depends(get_db),
):
    chatbot = _owned_chatbot(db, chatbot_id, user["userId"])
    api_key = _API_KEY_PREFIX + secrets.token_urlsafe(32)
    chatbot.developer_api_key_hash = _hash_api_key(api_key)
    chatbot.developer_api_key_prefix = api_key[:15]
    chatbot.developer_api_key_created_at = datetime.utcnow()
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {**_api_key_status(chatbot), "apiKey": api_key}


@router.delete("/api/chatbots/{chatbot_id}/developer-api-key", status_code=204)
def revoke_developer_api_key(
    chatbot_id: str,
    user=Depends(authenticate),
    db: Session = Depends(get_db),
):
    chatbot = _owned_chatbot(db, chatbot_id, user["userId"])
    chatbot.developer_api_key_hash = None
    chatbot.developer_api_key_prefix = None
    chatbot.developer_api_key_created_at = None
    db.commit()
    return Response(status_code=204)


class DeveloperMessageBody(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    user_id: str = Field(min_length=1, max_length=200)


def _chatbot_for_api_key(
    db: Session,
    chatbot_id: str,
    authorization: str | None,
) -> Chatbot:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="A valid API key is required")
    api_key = authorization.removeprefix("Bearer ").strip()
    if not api_key.startswith(_API_KEY_PREFIX):
        raise HTTPException(status_code=401, detail="A valid API key is required")
    chatbot = db.query(Chatbot).filter(
        Chatbot.id == chatbot_id,
        Chatbot.developer_api_key_hash == _hash_api_key(api_key),
    ).first()
    if not chatbot:
        raise HTTPException(status_code=401, detail="A valid API key is required")
    return chatbot


async def _collect_answer(streaming_response) -> str:
    parts: list[str] = []
    async for chunk in streaming_response.body_iterator:
        value = chunk.decode() if isinstance(chunk, bytes) else chunk
        for line in value.splitlines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            try:
                token = json.loads(line[6:]).get("token")
            except (json.JSONDecodeError, AttributeError):
                continue
            if isinstance(token, str):
                parts.append(token)
    return "".join(parts).strip()


def _track_api_ctas(db: Session, chatbot_id: str, visitor_id: str, answer: str) -> str:
    def replace(match: re.Match) -> str:
        label, raw_url = match.group(1).strip(), match.group(2)
        target_url = add_utm_parameters(raw_url, "api")
        try:
            impression = record_event(
                db,
                chatbot_id,
                "api",
                "cta_displayed",
                visitor_id,
                label=label,
                target_url=target_url,
            )
        except Exception:
            db.rollback()
            return f"[{label}]({target_url})"
        tracking_url = f"{FRONTEND_URL.rstrip('/')}/api/public/cta/{impression.id}"
        return f"[{label}]({tracking_url})"

    return _MARKDOWN_LINK_RE.sub(replace, answer)


@router.post("/api/v1/assistants/{chatbot_id}/messages")
async def create_developer_message(
    chatbot_id: str,
    body: DeveloperMessageBody,
    request: Request,
    response: Response,
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
):
    _chatbot_for_api_key(db, chatbot_id, authorization)
    external_user_id = body.user_id.strip()
    if not external_user_id:
        raise HTTPException(status_code=422, detail="user_id must not be blank")
    visitor_id = f"api:{external_user_id}"
    streaming_response = await public_router._handle_chat(
        chatbot_id,
        ChatBody(message=body.message, visitorId=visitor_id),
        request,
        db,
        source="api",
    )
    answer = await _collect_answer(streaming_response)
    answer = _track_api_ctas(db, chatbot_id, visitor_id, answer)
    response.headers["Cache-Control"] = "no-store"
    return {
        "id": f"resp_{uuid.uuid4().hex}",
        "assistant_id": chatbot_id,
        "user_id": external_user_id,
        "answer": answer,
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
