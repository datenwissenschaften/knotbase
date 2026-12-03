"""Meta WhatsApp Cloud API webhook and reply delivery."""

import hashlib
import hmac
import json
import logging
import re

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from backend.auth import get_db
from backend.analytics import record_event
from backend.config import FRONTEND_URL, WHATSAPP_GRAPH_API_VERSION
from backend.db import SessionLocal, claim_whatsapp_message, get_chatbot_whatsapp_settings
from backend.lib.link_tracking import add_utm_parameters_to_markdown
from backend.routers import public as public_router
from backend.routers.public import ChatBody

router = APIRouter(prefix="/api/whatsapp")
logger = logging.getLogger(__name__)

_MARKDOWN_LINK_RE = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")


def _valid_signature(raw_body: bytes, signature: str | None, app_secret: str) -> bool:
    if not signature or not signature.startswith("sha256=") or not app_secret:
        return False
    expected = "sha256=" + hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)


def _text_messages(payload: dict, phone_number_id: str):
    """Yield inbound text messages addressed to this assistant's configured number."""
    if payload.get("object") != "whatsapp_business_account":
        return
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            metadata = value.get("metadata", {})
            if str(metadata.get("phone_number_id", "")) != phone_number_id:
                continue
            for message in value.get("messages", []):
                text = message.get("text", {}).get("body") if message.get("type") == "text" else None
                if isinstance(text, str) and text.strip() and message.get("id") and message.get("from"):
                    yield str(message["id"]), str(message["from"]), text.strip()


async def _streamed_reply(chatbot_id: str, sender: str, message: str) -> str:
    """Run the regular public chat pipeline and collect its streamed response."""
    db = SessionLocal()
    try:
        request = Request({
            "type": "http",
            "method": "POST",
            "path": f"/api/public/chat/{chatbot_id}",
            "headers": [],
            "client": (f"whatsapp:{sender}", 0),
            "query_string": b"",
            "scheme": "https",
            "server": ("whatsapp", 443),
        })
        response = await public_router._handle_chat(
            chatbot_id,
            ChatBody(message=message, visitorId=f"whatsapp:{sender}"),
            request,
            db,
            source="whatsapp",
        )
        parts: list[str] = []
        async for chunk in response.body_iterator:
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
    finally:
        db.close()


def _split_reply(text: str, limit: int = 4096) -> list[str]:
    chunks = []
    remaining = text.strip()
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        split_at = max(remaining.rfind("\n", 0, limit + 1), remaining.rfind(" ", 0, limit + 1))
        if split_at < limit // 2:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    return chunks


def _visible_whatsapp_links(text: str) -> str:
    """Turn Markdown links into the visible URLs that WhatsApp auto-links."""
    return _MARKDOWN_LINK_RE.sub(lambda match: f"{match.group(1).strip()}: {match.group(2)}", text)


def _shorten_cta_label(label: str) -> str:
    """WhatsApp's native cta_url button caps its display text at 20 characters. The model's
    link text is often longer (business names, "Contact " prefixes), so this truncates at a
    word boundary rather than falling back to a plain-text link for every label that runs long."""
    if len(label) <= 20:
        return label
    truncated = label[:19].rstrip()
    if " " in truncated:
        truncated = truncated.rsplit(" ", 1)[0].rstrip()
    return f"{truncated}…" if truncated else f"{label[:19].rstrip()}…"


def _cta_body(raw_body: str) -> str | None:
    body = re.sub(r"\n{3,}", "\n\n", _visible_whatsapp_links(raw_body)).strip()
    body = body or "Tap the button below to continue."
    return body if len(body) <= 1024 else None


def _cta_reply(text: str) -> tuple[str, str, str] | None:
    """Extract a single short HTTPS Markdown link as a native WhatsApp CTA button.

    WhatsApp's cta_url message carries only one button, so this only fires when the reply has
    exactly one link; a reply with several is handled by `_multi_cta_replies` instead.
    """
    matches = list(_MARKDOWN_LINK_RE.finditer(text))
    if len(matches) != 1:
        return None
    match = matches[0]
    if not match.group(2).startswith("https://"):
        return None
    label = re.sub(r"[*_~`]", "", match.group(1)).strip()
    if not label:
        return None
    body = _cta_body(text[:match.start()] + text[match.end():])
    if body is None:
        return None
    return body, _shorten_cta_label(label), match.group(2)


def _multi_cta_replies(text: str) -> list[tuple[str, str, str]] | None:
    """Split a reply with more than one HTTPS Markdown link into one native CTA button message
    per link, each keeping the text that precedes it (its introducing sentence) as its body.

    WhatsApp's cta_url message carries only a single button, so several links cannot share one
    message. Sending a short sequence of button messages instead keeps every link a real, directly
    tappable button rather than degrading any of them to plain, auto-linked text.
    """
    matches = [match for match in _MARKDOWN_LINK_RE.finditer(text) if match.group(2).startswith("https://")]
    if len(matches) < 2:
        return None
    segments: list[list[str]] = []
    cursor = 0
    for match in matches:
        label = re.sub(r"[*_~`]", "", match.group(1)).strip()
        if not label:
            return None
        segments.append([text[cursor:match.start()], _shorten_cta_label(label), match.group(2)])
        cursor = match.end()
    trailing = text[cursor:].strip()
    if trailing:
        segments[-1][0] += "\n\n" + trailing
    replies = []
    for raw_body, label, cta_url in segments:
        body = _cta_body(raw_body)
        if body is None:
            return None
        replies.append((body, label, cta_url))
    return replies


def _tracked_cta_reply(chatbot_id: str, recipient: str, text: str) -> str:
    """Replace every native-HTTPS CTA target with an opaque, server-resolved tracking URL.

    A reply can carry more than one CTA link (only one becomes a WhatsApp button; the rest stay
    plain, auto-linked text — see `_cta_reply`), so every link is tracked here, matching how the
    widget records a `cta_displayed` impression per link rendered in a message.
    """
    text = add_utm_parameters_to_markdown(text, "whatsapp")
    matches = [match for match in _MARKDOWN_LINK_RE.finditer(text) if match.group(2).startswith("https://")]
    if not matches:
        return text
    db = SessionLocal()
    try:
        replacements = []
        for match in matches:
            try:
                impression = record_event(
                    db,
                    chatbot_id,
                    "whatsapp",
                    "cta_displayed",
                    f"whatsapp:{recipient}",
                    label=re.sub(r"[*_~`]", "", match.group(1)).strip(),
                    target_url=match.group(2),
                )
            except Exception:
                db.rollback()
                logger.warning("Could not create WhatsApp CTA tracking link for assistant %s", chatbot_id, exc_info=True)
                continue
            replacements.append((match.start(2), match.end(2), impression.id))
    finally:
        db.close()
    for start, end, impression_id in reversed(replacements):
        tracking_url = f"{FRONTEND_URL.rstrip('/')}/api/public/cta/{impression_id}"
        text = text[:start] + tracking_url + text[end:]
    return text


async def _send_reply(phone_number_id: str, access_token: str, recipient: str, text: str) -> None:
    text = add_utm_parameters_to_markdown(text, "whatsapp")
    url = f"https://graph.facebook.com/{WHATSAPP_GRAPH_API_VERSION}/{phone_number_id}/messages"
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=30) as client:
        cta = _cta_reply(text)
        ctas = [cta] if cta else _multi_cta_replies(text)
        if ctas:
            sent_all = True
            for body, label, cta_url in ctas:
                response = await client.post(url, headers=headers, json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": recipient,
                    "type": "interactive",
                    "interactive": {
                        "type": "cta_url",
                        "body": {"text": body},
                        "action": {
                            "name": "cta_url",
                            "parameters": {"display_text": label, "url": cta_url},
                        },
                    },
                })
                if response.status_code >= 400:
                    sent_all = False
                    break
            if sent_all:
                return
            logger.warning("WhatsApp CTA was rejected; falling back to a visible URL")

        for chunk in _split_reply(_visible_whatsapp_links(text)):
            response = await client.post(url, headers=headers, json={
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient,
                "type": "text",
                "text": {"preview_url": True, "body": chunk},
            })
            response.raise_for_status()


async def _send_typing_indicator(phone_number_id: str, access_token: str, message_id: str) -> None:
    """Mark the inbound message read and show WhatsApp's native typing indicator."""
    url = f"https://graph.facebook.com/{WHATSAPP_GRAPH_API_VERSION}/{phone_number_id}/messages"
    response_headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(url, headers=response_headers, json={
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": message_id,
            "typing_indicator": {"type": "text"},
        })
        response.raise_for_status()


async def _reply_to_message(
    chatbot_id: str, sender: str, message: str, message_id: str, phone_number_id: str, access_token: str,
) -> None:
    try:
        try:
            await _send_typing_indicator(phone_number_id, access_token, message_id)
        except Exception:
            # A read receipt is cosmetic; a temporary failure must not suppress the answer.
            logger.warning("WhatsApp typing indicator failed for assistant %s", chatbot_id, exc_info=True)
        reply = await _streamed_reply(chatbot_id, sender, message)
        if reply:
            await _send_reply(phone_number_id, access_token, sender, _tracked_cta_reply(chatbot_id, sender, reply))
    except Exception:
        logger.exception("WhatsApp reply failed for assistant %s", chatbot_id)


@router.get("/webhook/{chatbot_id}")
def verify_webhook(
    chatbot_id: str,
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
    db: Session = Depends(get_db),
):
    settings = get_chatbot_whatsapp_settings(db, chatbot_id)
    if (
        not settings
        or hub_mode != "subscribe"
        or not settings["verifyToken"]
        or not hmac.compare_digest(hub_verify_token or "", settings["verifyToken"])
    ):
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return Response(content=hub_challenge or "", media_type="text/plain")


@router.post("/webhook/{chatbot_id}")
async def receive_webhook(
    chatbot_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    settings = get_chatbot_whatsapp_settings(db, chatbot_id)
    if not settings or not all(settings.values()):
        raise HTTPException(status_code=404, detail="WhatsApp is not configured for this assistant")
    if not _valid_signature(raw_body, request.headers.get("x-hub-signature-256"), settings["appSecret"]):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid webhook payload")

    for message_id, sender, message in _text_messages(payload, settings["phoneNumberId"]):
        if claim_whatsapp_message(db, message_id, chatbot_id):
            background_tasks.add_task(
                _reply_to_message,
                chatbot_id,
                sender,
                message,
                message_id,
                settings["phoneNumberId"],
                settings["accessToken"],
            )
    return {"received": True}
