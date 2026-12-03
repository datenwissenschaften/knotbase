import asyncio
import json
import os
import re
import time
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import get_db
from backend.analytics import (
    cache_intent, find_cta_impression, get_cached_intent, record_event, record_event_duration, update_event_label,
)
from backend.config import (
    AVATAR_DIR, DAILY_MESSAGE_LIMIT_PER_BOT, PLATFORM_DEFAULT_MODEL, PLATFORM_FALLBACK_MODEL,
    PLATFORM_OPENROUTER_API_KEY, PLATFORM_OPENROUTER_BASE_URL, WIDGET_ICON_DIR,
)
from backend.db import (
    SessionLocal, conversation_takeover_active, count_messages_since, find_chatbot, get_chatbot_appearance,
    get_chatbot_settings, insert_message, list_human_messages, list_messages_for_visitor,
)
from backend.lib.system_prompt import apply_user_prompt_extra, default_system_prompt
from backend.lib.site_layout import get_scraped_layout
from backend.lib.intents import classify_intent, fallback_intent_label

try:
    from backend.rag import build_grounded_prompt, retrieve_documents
except ImportError:
    def retrieve_documents(chatbot_id: str, query: str, limit: int | None = None, context: str = ""):
        return []

    def build_grounded_prompt(chunks):
        return ""

router = APIRouter(prefix="/api/public")

_rate_limit: dict[str, dict] = {}
_MIME_BY_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
_WIDGET_MIME_BY_EXT = {**_MIME_BY_EXT, ".svg": "image/svg+xml"}


def _check_rate_limit(ip: str) -> bool:
    now = time.time() * 1000
    current = _rate_limit.get(ip)
    if not current or current["resetAt"] <= now:
        _rate_limit[ip] = {"count": 1, "resetAt": now + 60_000}
        return True
    if current["count"] >= 60:
        return False
    current["count"] += 1
    return True


@router.get("/chat/{chatbotId}/human-messages")
def human_messages(chatbotId: str, visitorId: str, after: str | None = None, db: Session = Depends(get_db)):
    if not find_chatbot(db, chatbotId):
        raise HTTPException(status_code=404, detail="Assistant not found")
    visitor_id = visitorId.strip() if isinstance(visitorId, str) else ""
    if not visitor_id or len(visitor_id) > 255:
        raise HTTPException(status_code=400, detail="A valid visitor ID is required")
    after_time = None
    if after:
        try:
            after_time = datetime.fromisoformat(after.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid message cursor")
    messages = list_human_messages(db, chatbotId, visitor_id, after_time)
    payload = {
        "takeoverActive": conversation_takeover_active(db, chatbotId, visitor_id),
        "messages": [
            {"id": item.id, "content": item.content, "createdAt": item.created_at.isoformat()}
            for item in messages
        ],
    }
    return Response(
        content=json.dumps(payload), media_type="application/json", headers={"Cache-Control": "no-store"},
    )


def _persist_message(chatbot_id: str, role: str, content: str, ip: str, visitor_id: str, model: str, **tokens):
    db = SessionLocal()
    try:
        insert_message(db, chatbot_id, role, content, ip=ip, user_identifier=visitor_id, model=model, **tokens)
    except Exception:
        pass
    finally:
        db.close()


def _record_round_trip(event_id: str | None, received_at: float):
    if not event_id:
        return
    db = SessionLocal()
    try:
        record_event_duration(db, event_id, round((time.time() - received_at) * 1000))
    except Exception:
        pass
    finally:
        db.close()


@router.get("/avatar/{chatbotId}")
def get_avatar(chatbotId: str, db: Session = Depends(get_db)):
    try:
        bot = find_chatbot(db, chatbotId)
        if not bot:
            raise HTTPException(status_code=404, detail="Assistant not found")
        if not os.path.isdir(AVATAR_DIR):
            raise HTTPException(status_code=404, detail="No avatar")
        match = next((f for f in os.listdir(AVATAR_DIR) if f.startswith(chatbotId + ".")), None)
        if not match:
            if bot.avatar and bot.avatar.startswith(("http://", "https://")):
                return RedirectResponse(bot.avatar)
            raise HTTPException(status_code=404, detail="Avatar not found")
        ext = os.path.splitext(match)[1].lower()
        mime = _MIME_BY_EXT.get(ext, "application/octet-stream")
        return FileResponse(os.path.join(AVATAR_DIR, match), media_type=mime, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to load avatar")


@router.get("/widget-icon/{chatbotId}")
def get_widget_icon(chatbotId: str, db: Session = Depends(get_db)):
    try:
        bot = find_chatbot(db, chatbotId)
        if not bot:
            raise HTTPException(status_code=404, detail="Assistant not found")
        if not os.path.isdir(WIDGET_ICON_DIR):
            raise HTTPException(status_code=404, detail="No widget icon")
        match = next((f for f in os.listdir(WIDGET_ICON_DIR) if f.startswith(chatbotId + ".")), None)
        if not match:
            if bot.widget_icon and bot.widget_icon.startswith(("http://", "https://")):
                return RedirectResponse(bot.widget_icon)
            raise HTTPException(status_code=404, detail="Widget icon not found")
        ext = os.path.splitext(match)[1].lower()
        mime = _WIDGET_MIME_BY_EXT.get(ext, "application/octet-stream")
        return FileResponse(os.path.join(WIDGET_ICON_DIR, match), media_type=mime, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to load widget icon")


@router.get("/appearance/{chatbotId}")
def get_public_appearance(chatbotId: str, db: Session = Depends(get_db)):
    try:
        if not find_chatbot(db, chatbotId):
            raise HTTPException(status_code=404, detail="Assistant not found")
        appearance = get_chatbot_appearance(db, chatbotId)
        if not appearance:
            raise HTTPException(status_code=404, detail="Appearance not found")
        payload = {
            "name": appearance["name"], "avatar": appearance["avatar"], "widgetIcon": appearance["widgetIcon"],
            "layout": get_scraped_layout(chatbotId),
        }
        return Response(content=json.dumps(payload), media_type="application/json", headers={"Cache-Control": "public, max-age=60"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to load appearance")


class ChatBody(BaseModel):
    message: str | None = None
    history: list | None = None
    visitorId: str | None = None
    welcome: bool = False


class AnalyticsEventBody(BaseModel):
    event: str
    visitorId: str
    label: str = ""
    targetUrl: str = ""


@router.post("/events/{chatbotId}", status_code=204)
def track_widget_event(chatbotId: str, body: AnalyticsEventBody, db: Session = Depends(get_db)):
    if not find_chatbot(db, chatbotId):
        raise HTTPException(status_code=404, detail="Assistant not found")
    if body.event not in {"visitor", "cta_displayed", "cta_clicked"}:
        raise HTTPException(status_code=400, detail="Invalid analytics event")
    try:
        record_event(
            db,
            chatbotId,
            "widget",
            body.event,
            body.visitorId,
            label=body.label,
            target_url=body.targetUrl,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(status_code=204)


@router.get("/cta/{event_id}")
def follow_tracked_cta(event_id: str, db: Session = Depends(get_db)):
    impression = find_cta_impression(db, event_id)
    if not impression:
        raise HTTPException(status_code=404, detail="CTA link not found")
    record_event(
        db,
        impression.chatbot_id,
        impression.channel,
        "cta_clicked",
        impression.visitor_id,
        label=impression.label,
        target_url=impression.target_url,
    )
    return RedirectResponse(impression.target_url, status_code=302)


_SAFETY_METADATA_LINE = re.compile(
    r"^\s*(?:user|response)\s+safety\s*:\s*.+?\s*$",
    re.IGNORECASE,
)
_SAFETY_METADATA_PREFIXES = ("user safety", "response safety")


def _is_safety_metadata_line(value: str) -> bool:
    return bool(_SAFETY_METADATA_LINE.fullmatch(value.strip()))


class _SafetyMetadataFilter:
    """Remove provider safety rubric lines without buffering the whole response."""

    def __init__(self):
        self._line = ""
        self._at_line_start = True

    def _could_be_safety_metadata(self) -> bool:
        candidate = self._line.lstrip(" \t").lower()
        return any(
            prefix.startswith(candidate) or candidate.startswith(prefix + ":")
            for prefix in _SAFETY_METADATA_PREFIXES
        )

    def feed(self, text: str) -> str:
        output = []
        for char in text:
            if not self._at_line_start:
                output.append(char)
                if char == "\n":
                    self._at_line_start = True
                continue

            self._line += char
            if char == "\n":
                if not _is_safety_metadata_line(self._line.rstrip("\r\n")):
                    output.append(self._line)
                self._line = ""
                self._at_line_start = True
            elif not self._could_be_safety_metadata():
                output.append(self._line)
                self._line = ""
                self._at_line_start = False
        return "".join(output)

    def finish(self) -> str:
        if not self._line:
            return ""
        line = self._line
        self._line = ""
        self._at_line_start = True
        return "" if _is_safety_metadata_line(line) else line


def _sanitize_model_text(text: str) -> str:
    safety_filter = _SafetyMetadataFilter()
    return safety_filter.feed(text) + safety_filter.finish()


def _is_local_base_url(u: str) -> bool:
    s = (u or "").lower()
    return any(x in s for x in ("localhost", "127.0.0.1", "ollama", "vllm", "lmstudio"))


def _valid_history(history: list | None) -> list[dict[str, str]]:
    """Keep only the roles and content that can be sent to the chat provider."""
    if not isinstance(history, list):
        return []
    cleaned = []
    for item in history:
        if (
            not isinstance(item, dict)
            or item.get("role") not in {"user", "assistant"}
            or not isinstance(item.get("content"), str)
        ):
            continue
        content = item["content"]
        if item["role"] == "assistant":
            content = _sanitize_model_text(content)
        if content.strip():
            cleaned.append({"role": item["role"], "content": content.strip()})
    return cleaned[-10:]


# Two, not one: when the latest reply failed ("Please try again."), the business
# the visitor is following up on was named in the reply before it.
RETRIEVAL_CONTEXT_REPLIES = 2
_CONTEXT_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)|https?://\S+")


def _retrieval_context(history: list[dict[str, str]]) -> str:
    """Recent dialogue, which resolves follow-ups such as “How do I reach them?”

    The visitor's recent messages, plus the latest assistant replies for the
    businesses they named. Older replies and link targets are left out: CTA URLs
    repeat words such as "wa.me" and the site's name that every business page
    contains, so they pull in pages from topics the visitor has moved on from.
    Retrieval also weighs the whole context below the current message.
    """
    recent = history[-6:]
    replies = [item["content"] for item in recent if item["role"] == "assistant"][-RETRIEVAL_CONTEXT_REPLIES:]
    context = [item["content"][:800] for item in recent if item["role"] == "user"]
    context += [_CONTEXT_LINK_RE.sub(lambda match: match.group(1) or "", reply)[:800] for reply in replies]
    return "\n".join(context)


@router.post("/chat/{chatbotId}")
async def chat(chatbotId: str, body: ChatBody, request: Request, db: Session = Depends(get_db)):
    """The public HTTP route — always the widget. WhatsApp never calls this; it calls
    `_handle_chat` directly with `source="whatsapp"` (see backend/routers/whatsapp.py), so the
    conversation source reaching the model can never be set by a request body or query string."""
    return await _handle_chat(chatbotId, body, request, db, source="widget")


async def _handle_chat(chatbotId: str, body: ChatBody, request: Request, db: Session, source: str = "widget"):
    received_at = time.time()
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "") or request.headers.get("x-real-ip", "")
    if not _check_rate_limit(ip or "unknown"):
        raise HTTPException(status_code=429, detail="Too many chat requests")

    if not find_chatbot(db, chatbotId):
        raise HTTPException(status_code=404, detail="Assistant not found")

    is_welcome = body.welcome is True
    message = "Generate a short, friendly welcome message for a visitor to the business." if is_welcome else body.message
    if not isinstance(message, str) or not message.strip():
        raise HTTPException(status_code=400, detail="message is required")
    if len(message) > 4000:
        raise HTTPException(status_code=400, detail="message too long")

    settings = get_chatbot_settings(db, chatbotId)
    uses_platform_provider = not settings["apiKey"] and not settings["baseUrl"]
    model_url = settings["baseUrl"] or (PLATFORM_OPENROUTER_BASE_URL if uses_platform_provider else "")
    # Platform-managed assistants may have an older model stored from a prior
    # default. Always use the current platform model so model rotations apply
    # to existing assistants as well as newly created ones.
    model = (PLATFORM_DEFAULT_MODEL if uses_platform_provider else settings["model"]) or ""
    api_key = settings["apiKey"] or (PLATFORM_OPENROUTER_API_KEY if uses_platform_provider else "")
    has_provider = bool(api_key) or (_is_local_base_url(model_url) and bool(model_url))

    visitor_id = body.visitorId or request.headers.get("x-visitor-id") or ip or "anon"
    appearance = get_chatbot_appearance(db, chatbotId)
    stored_history = list_messages_for_visitor(db, chatbotId, visitor_id, 10)
    history = _valid_history([
        {"role": message.role, "content": message.content}
        for message in stored_history
    ])

    takeover_active = conversation_takeover_active(db, chatbotId, visitor_id)
    chunks = []
    if not is_welcome and not takeover_active:
        chunks = retrieve_documents(chatbotId, message, context=_retrieval_context(history))

    intent_event_id = None
    cached_intent = None
    fallback_intent = fallback_intent_label(message) if not is_welcome else ""
    if not is_welcome:
        try:
            cached_intent = get_cached_intent(db, chatbotId, message)
        except Exception:
            db.rollback()
        try:
            if source in {"whatsapp", "api"}:
                record_event(db, chatbotId, source, "visitor", visitor_id)
            intent_event = record_event(
                db,
                chatbotId,
                source,
                "message",
                visitor_id,
                label=f"intent:{cached_intent or fallback_intent}",
            )
            intent_event_id = intent_event.id
        except Exception:
            db.rollback()
        _persist_message(chatbotId, "user", message.strip(), ip, visitor_id, model)

    if takeover_active:
        async def takeover_stream():
            yield f"data: {json.dumps({'takeover': True})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(takeover_stream(), media_type="text/event-stream")

    if DAILY_MESSAGE_LIMIT_PER_BOT > 0:
        midnight = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        used_today = count_messages_since(db, chatbotId, midnight)
        if used_today > DAILY_MESSAGE_LIMIT_PER_BOT:
            text = "This assistant has reached its message limit for today. Please try again tomorrow or contact the business directly."

            async def limit_stream():
                yield f"data: {json.dumps({'token': text})}\n\n"
                yield "data: [DONE]\n\n"
                _persist_message(chatbotId, "assistant", text, ip, visitor_id, model)

            return StreamingResponse(limit_stream(), media_type="text/event-stream")

    if not has_provider or not model_url or not model:
        text = "This assistant isn't fully set up yet. Please check back soon or contact the business directly."

        async def unset_stream():
            yield f"data: {json.dumps({'token': text})}\n\n"
            yield "data: [DONE]\n\n"
            _persist_message(chatbotId, "assistant", text, ip, visitor_id, model)

        return StreamingResponse(unset_stream(), media_type="text/event-stream")

    bot_name = (appearance["name"] if appearance else None) or "this business"
    sources_block = build_grounded_prompt(chunks) if chunks else "(no knowledge retrieved for this question)"
    # .get() rather than subscript: these two are absent from older rows and from the partial
    # settings dicts that the chat tests patch in.
    system_prompt_extra = settings.get("systemPromptExtra") or ""
    user_prompt_extra = settings.get("userPromptExtra") or ""
    system_prompt = default_system_prompt(bot_name, sources_block, system_prompt_extra, source)
    # The standard and the owner's per-message instructions ride on this turn only. The message was
    # already persisted above as the visitor typed it, and the replayed history stays untouched.
    outgoing = apply_user_prompt_extra(message.strip(), user_prompt_extra)
    messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": outgoing}]
    payload = {"model": model, "stream": True, "stream_options": {"include_usage": True}, "messages": messages}
    # OpenRouter tries `models` in order. Only on the platform account: the field is
    # OpenRouter-specific, and an owner's own key should never be spent on the platform's choice.
    if uses_platform_provider and PLATFORM_FALLBACK_MODEL and PLATFORM_FALLBACK_MODEL != model:
        payload["models"] = [model, PLATFORM_FALLBACK_MODEL]

    async def stream():
        should_classify_intent = bool(
            intent_event_id and not cached_intent and fallback_intent == "General enquiry"
        )
        intent_task = asyncio.create_task(classify_intent(
            message,
            model_url=model_url,
            model=model,
            api_key=api_key,
        )) if should_classify_intent else None

        async def finish_intent_classification():
            if not intent_task or not intent_event_id:
                return
            label = await intent_task
            intent_db = SessionLocal()
            try:
                cache_intent(intent_db, chatbotId, message, label)
                update_event_label(intent_db, intent_event_id, f"intent:{label}")
            except Exception:
                intent_db.rollback()
            finally:
                intent_db.close()

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                async with client.stream(
                    "POST", f"{model_url.rstrip('/')}/chat/completions", headers=headers,
                    json=payload,
                ) as resp:
                    if resp.status_code >= 400:
                        fallback = ("This assistant is getting a lot of questions right now. Please try again in a moment."
                                    if resp.status_code == 429 else
                                    "We couldn't get an answer from the assistant's AI provider right now. Please try again shortly, or contact the business directly.")
                        yield f"data: {json.dumps({'token': fallback})}\n\n"
                        yield "data: [DONE]\n\n"
                        _persist_message(chatbotId, "assistant", fallback, ip, visitor_id, model)
                        return

                    full_response = ""
                    usage = None
                    buffer = ""
                    safety_filter = _SafetyMetadataFilter()
                    async for chunk in resp.aiter_text():
                        buffer += chunk
                        events = buffer.split("\n")
                        buffer = events.pop()
                        for event in events:
                            if not event.startswith("data: ") or event == "data: [DONE]":
                                continue
                            try:
                                parsed = json.loads(event[6:])
                            except json.JSONDecodeError:
                                continue
                            choices = parsed.get("choices")
                            token = choices[0].get("delta", {}).get("content") if choices else None
                            if token:
                                filtered_token = safety_filter.feed(token)
                                if filtered_token:
                                    full_response += filtered_token
                                    yield f"data: {json.dumps({'token': filtered_token})}\n\n"
                            if parsed.get("usage"):
                                usage = parsed["usage"]

                    filtered_token = safety_filter.finish()
                    if filtered_token:
                        full_response += filtered_token
                        yield f"data: {json.dumps({'token': filtered_token})}\n\n"

                    if full_response and not is_welcome:
                        _persist_message(
                            chatbotId, "assistant", full_response, ip, visitor_id, model,
                            prompt_tokens=(usage or {}).get("prompt_tokens", 0),
                            completion_tokens=(usage or {}).get("completion_tokens", 0),
                            total_tokens=(usage or {}).get("total_tokens", 0),
                        )
                        _record_round_trip(intent_event_id, received_at)
                    yield "data: [DONE]\n\n"
        except httpx.HTTPError:
            fallback = "We couldn't reach the assistant's AI provider right now. Please try again in a moment, or contact the business directly."
            yield f"data: {json.dumps({'token': fallback})}\n\n"
            yield "data: [DONE]\n\n"
            _persist_message(chatbotId, "assistant", fallback, ip, visitor_id, model)
        finally:
            await finish_intent_classification()

    return StreamingResponse(stream(), media_type="text/event-stream")
