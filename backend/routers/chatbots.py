import csv
import io
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth import authenticate, find_chatbot_for_request, get_db, list_chatbots_for_request
from backend.analytics import (
    CHANNELS, funnel_conversion_rates, funnel_counts, latency_deciles, top_event_items, top_message_intents,
)
from backend.config import DISABLE_AUTH, PLATFORM_DEFAULT_MODEL
from backend.db import (
    Message, claim_source_crawl, conversation_takeover_active,
    find_chatbot, get_chat_stats, get_chatbot_appearance, get_chatbot_prompt_extras, get_chatbot_settings,
    get_chatbot_whatsapp_settings, get_global_stats, insert_chatbot, insert_message, list_messages, list_sources,
    remove_chatbot, set_conversation_takeover, update_chatbot_settings,
)
from backend.ingestion import run_ingest_url, validate_url_for_ssrf
from backend.lib.assistant_summary import build_assistant_summary
from backend.lib.avatars import store_avatar, store_widget_icon
from backend.lib.site_layout import get_scraped_layout
from backend.lib.system_prompt import MAX_SYSTEM_PROMPT_EXTRA, MAX_USER_PROMPT_EXTRA
from backend.lib.validation import (
    is_safe_base_url, is_valid_chatbot_name, is_valid_model, is_valid_provider,
    is_valid_system_prompt_extra, is_valid_url, is_valid_user_prompt_extra,
)
from backend.lib.website_title import derive_website_title
from backend.knowledge import delete_chatbot_documents

router = APIRouter()

_LOCAL_PROVIDERS = ("ollama", "vllm", "lmstudio")


def _parse_insights_time(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise HTTPException(status_code=400, detail=f"Invalid {field} timestamp")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _is_local_provider(provider: str, base_url: str) -> bool:
    b = (base_url or "").lower()
    return provider in _LOCAL_PROVIDERS or "localhost" in b or "127.0.0.1" in b


def _migrate_avatar(db: Session, chatbot):
    avatar = chatbot.avatar or ""
    if avatar.startswith("data:image/"):
        url = store_avatar(chatbot.id, avatar)
        if url:
            update_chatbot_settings(db, chatbot.id, chatbot.user_id, avatar=url)
            avatar = url
    return avatar


@router.get("/api/chatbots")
def list_chatbots_route(user=Depends(authenticate), db: Session = Depends(get_db)):
    try:
        bots = list_chatbots_for_request(db, user["userId"])
        result = []
        for bot in bots:
            avatar = _migrate_avatar(db, bot)
            bot.avatar = avatar
            result.append(build_assistant_summary(db, bot))
        return result
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to fetch assistants")


@router.get("/api/chatbots/{id}")
def get_chatbot_route(id: str, user=Depends(authenticate), db: Session = Depends(get_db)):
    try:
        bot = find_chatbot_for_request(db, id, user["userId"])
        if not bot:
            raise HTTPException(status_code=404, detail="Assistant not found")
        bot.avatar = _migrate_avatar(db, bot)
        return build_assistant_summary(db, bot)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to fetch assistant")


@router.get("/api/chatbots/{id}/insights")
def get_insights(
    id: str,
    channel: str = Query("widget"),
    from_: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    user=Depends(authenticate),
    db: Session = Depends(get_db),
):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    if channel not in CHANNELS:
        raise HTTPException(status_code=400, detail="Invalid insights channel")
    if bool(from_) != bool(to):
        raise HTTPException(status_code=400, detail="Both from and to timestamps are required")

    end = _parse_insights_time(to, "to") if to else datetime.utcnow()
    start = _parse_insights_time(from_, "from") if from_ else end - timedelta(hours=24)
    if start >= end:
        raise HTTPException(status_code=400, detail="The insights start must be before the end")
    if end - start > timedelta(days=366):
        raise HTTPException(status_code=400, detail="Insights ranges cannot exceed 366 days")

    counts = funnel_counts(db, id, channel, start, end)
    return {
        "channel": channel,
        "from": start.isoformat() + "Z",
        "to": end.isoformat() + "Z",
        "counts": counts,
        "conversionRates": funnel_conversion_rates(counts),
        "topItems": {
            "messages": top_message_intents(db, id, channel, start, end),
            "ctaDisplayed": top_event_items(db, id, channel, "cta_displayed", start, end),
            "ctaClicked": top_event_items(db, id, channel, "cta_clicked", start, end),
        },
        "latencyDeciles": latency_deciles(db, id, channel, start, end),
    }


class AssistantBody(BaseModel):
    websiteUrl: str | None = None


@router.post("/api/assistants", status_code=202)
def create_assistant(body: AssistantBody, background_tasks: BackgroundTasks, user=Depends(authenticate), db: Session = Depends(get_db)):
    try:
        website_url = body.websiteUrl.strip() if isinstance(body.websiteUrl, str) else ""
        if not website_url or not is_valid_url(website_url):
            raise HTTPException(status_code=400, detail="Enter a valid website address, e.g. https://example.com")
        ssrf_error = validate_url_for_ssrf(website_url)
        if ssrf_error:
            raise HTTPException(status_code=400, detail="We can't crawl that address. Please use your public website URL.")
        business_name = derive_website_title(website_url)
        if not is_valid_chatbot_name(business_name):
            raise HTTPException(status_code=400, detail="We couldn't find a name on that website. Please try another public website.")

        bot_id = "bot_" + str(uuid.uuid4())
        bot = insert_chatbot(db, id=bot_id, user_id=user["userId"], name=business_name, website=website_url)
        update_chatbot_settings(
            db, bot_id, user["userId"],
            provider="openrouter", model=PLATFORM_DEFAULT_MODEL, website=website_url,
        )

        source_id = f"src_{uuid.uuid4()}"
        from backend.db import create_source
        create_source(db, source_id, bot_id, "url", website_url)
        background_tasks.add_task(run_ingest_url, source_id, bot_id, website_url)

        return build_assistant_summary(db, bot)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="We couldn't create your assistant. Please try again.")


@router.post("/api/chatbots/{id}/recrawl", status_code=202)
def recrawl_chatbot(id: str, background_tasks: BackgroundTasks, user=Depends(authenticate), db: Session = Depends(get_db)):
    try:
        bot = find_chatbot_for_request(db, id, user["userId"])
        if not bot:
            raise HTTPException(status_code=404, detail="Assistant not found")
        sources = list_sources(db, id)
        existing_url_source = next((s for s in sources if s.type == "url"), None)
        target_url = bot.website or (existing_url_source.locator if existing_url_source else None)
        if not target_url:
            raise HTTPException(status_code=400, detail="This assistant has no website configured to update from.")
        ssrf_error = validate_url_for_ssrf(target_url)
        if ssrf_error:
            raise HTTPException(status_code=400, detail="We can't crawl that address.")
        if existing_url_source and not claim_source_crawl(db, existing_url_source, crawled_before=None):
            raise HTTPException(status_code=409, detail="This assistant is already learning from its website.")

        new_name = derive_website_title(target_url)
        if is_valid_chatbot_name(new_name):
            update_chatbot_settings(db, id, user["userId"], name=new_name)

        source_id = existing_url_source.id if existing_url_source else f"src_{uuid.uuid4()}"
        if not existing_url_source:
            from backend.db import create_source
            create_source(db, source_id, id, "url", target_url)
        background_tasks.add_task(run_ingest_url, source_id, id, target_url)
        return {"sourceId": source_id, "status": "queued", "name": new_name if is_valid_chatbot_name(new_name) else bot.name}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="We couldn't update your assistant's knowledge. Please try again.")


class CreateChatbotBody(BaseModel):
    name: str | None = None
    avatar: str | None = ""
    widgetIcon: str | None = ""


_IMAGE_URL_RE = re.compile(r"^https?://")


@router.post("/api/chatbots")
def create_chatbot_route(body: CreateChatbotBody, user=Depends(authenticate), db: Session = Depends(get_db)):
    try:
        name = body.name
        avatar = body.avatar or ""
        widget_icon = body.widgetIcon or ""
        if not is_valid_chatbot_name(name or ""):
            raise HTTPException(status_code=400, detail="Assistant name is required (1-80 chars)")
        if len(avatar) > 3 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Avatar too large (max 2MB)")
        if avatar and not (avatar.startswith("data:image/") or avatar.startswith("/api/public/avatar/") or _IMAGE_URL_RE.match(avatar)):
            raise HTTPException(status_code=400, detail="Avatar must be an image data URL or http URL")
        if len(widget_icon) > 2 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Widget icon too large (max 1 MB)")
        if widget_icon and not (widget_icon.startswith("data:image/") or widget_icon.startswith("/api/public/widget-icon/") or _IMAGE_URL_RE.match(widget_icon)):
            raise HTTPException(status_code=400, detail="Widget icon must be an image data URL or http URL")

        bot_id = "bot_" + str(uuid.uuid4())
        avatar_url = avatar
        if avatar_url.startswith("data:image/"):
            avatar_url = store_avatar(bot_id, avatar_url)
        widget_icon_url = widget_icon
        if widget_icon_url.startswith("data:image/"):
            widget_icon_url = store_widget_icon(bot_id, widget_icon_url)

        bot = insert_chatbot(db, id=bot_id, user_id=user["userId"], name=name.strip(), avatar=avatar_url, widget_icon=widget_icon_url)
        return {"_id": bot.id, "name": bot.name, "avatar": avatar_url, "widgetIcon": widget_icon_url, "createdAt": bot.created_at.isoformat()}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to create assistant")


class UpdateChatbotBody(BaseModel):
    avatar: str | None = None
    provider: str | None = None
    model: str | None = None
    apiKey: str | None = None
    baseUrl: str | None = None
    widgetIcon: str | None = None
    systemPromptExtra: str | None = None
    userPromptExtra: str | None = None
    whatsappPhoneNumberId: str | None = None
    whatsappAccessToken: str | None = None
    whatsappAppSecret: str | None = None
    whatsappVerifyToken: str | None = None


class ConversationTakeoverBody(BaseModel):
    visitorId: str | None = None
    active: bool = True


class HumanReplyBody(BaseModel):
    visitorId: str | None = None
    content: str | None = None


@router.patch("/api/chatbots/{id}")
def update_chatbot_route(id: str, body: UpdateChatbotBody, user=Depends(authenticate), db: Session = Depends(get_db)):
    avatar, provider, model, api_key, base_url, widget_icon = (
        body.avatar, body.provider, body.model, body.apiKey, body.baseUrl, body.widgetIcon,
    )

    if provider is not None and not is_valid_provider(provider):
        raise HTTPException(status_code=400, detail="Invalid provider")
    if model is not None and model.strip() and not is_valid_model(model):
        raise HTTPException(status_code=400, detail="Invalid model")
    if base_url is not None and base_url.strip() and not is_safe_base_url(base_url.strip()):
        raise HTTPException(status_code=400, detail="Invalid baseUrl")
    if avatar is not None and len(avatar) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Avatar too large")
    if avatar and not (avatar.startswith("data:image/") or avatar.startswith("/api/public/avatar/") or _IMAGE_URL_RE.match(avatar)):
        raise HTTPException(status_code=400, detail="Avatar must be an image data URL or http(s) URL or /api/...")
    if avatar and re.search(r'["\'<>]', avatar):
        raise HTTPException(status_code=400, detail="Avatar contains invalid characters")
    if widget_icon is not None and len(widget_icon) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Widget icon too large")
    if widget_icon and not (widget_icon.startswith("data:image/") or widget_icon.startswith("/api/public/widget-icon/") or _IMAGE_URL_RE.match(widget_icon)):
        raise HTTPException(status_code=400, detail="Widget icon must be an image data URL or http(s) URL or /api/...")
    if widget_icon and re.search(r'["\'<>]', widget_icon):
        raise HTTPException(status_code=400, detail="Widget icon contains invalid characters")
    if body.systemPromptExtra is not None and not is_valid_system_prompt_extra(body.systemPromptExtra):
        raise HTTPException(
            status_code=400,
            detail=f"Extra system instructions must be {MAX_SYSTEM_PROMPT_EXTRA} characters or fewer, with no control characters",
        )
    if body.userPromptExtra is not None and not is_valid_user_prompt_extra(body.userPromptExtra):
        raise HTTPException(
            status_code=400,
            detail=f"The instruction added to every message must be {MAX_USER_PROMPT_EXTRA} characters or fewer, with no control characters",
        )
    if body.whatsappPhoneNumberId is not None:
        phone_number_id = body.whatsappPhoneNumberId.strip()
        if phone_number_id and (not phone_number_id.isdigit() or len(phone_number_id) > 32):
            raise HTTPException(status_code=400, detail="WhatsApp phone number ID must contain only digits")
    for label, value, maximum in (
        ("access token", body.whatsappAccessToken, 4096),
        ("app secret", body.whatsappAppSecret, 512),
        ("verify token", body.whatsappVerifyToken, 512),
    ):
        if value is not None and (len(value) > maximum or any(ord(char) < 32 for char in value)):
            raise HTTPException(status_code=400, detail=f"Invalid WhatsApp {label}")

    if api_key is not None or provider is not None or model is not None or base_url is not None:
        existing = find_chatbot(db, id)
        existing_settings = get_chatbot_settings(db, id)
        new_provider = provider or (existing.provider if existing else "") or (existing_settings["provider"] if existing_settings else "")
        new_base_url = base_url or (existing.base_url if existing else "") or (existing_settings["baseUrl"] if existing_settings else "")
        new_api_key = api_key if api_key is not None else (existing_settings["apiKey"] if existing_settings else "")
        new_model = model or (existing_settings["model"] if existing_settings else "")
        is_local = _is_local_provider(new_provider, new_base_url)
        if not is_local and not (new_api_key or "").strip():
            raise HTTPException(status_code=400, detail="API key is required for this provider. Each assistant uses only its own key — it will not use another assistant's key.")
        if not is_local and not (new_model or "").strip():
            raise HTTPException(status_code=400, detail="Model is required")

    avatar_to_store = avatar
    if isinstance(avatar_to_store, str) and avatar_to_store.startswith("data:image/"):
        avatar_to_store = store_avatar(id, avatar_to_store)
    widget_icon_to_store = widget_icon
    if isinstance(widget_icon_to_store, str) and widget_icon_to_store.startswith("data:image/"):
        widget_icon_to_store = store_widget_icon(id, widget_icon_to_store)

    if DISABLE_AUTH:
        existing = find_chatbot(db, id)
        if not existing:
            raise HTTPException(status_code=404, detail="Assistant not found")
        owner_id = existing.user_id
    else:
        owner_id = user["userId"]

    updated = update_chatbot_settings(
        db, id, owner_id,
        avatar=avatar_to_store, provider=provider, model=model, api_key=api_key,
        base_url=base_url.strip() if isinstance(base_url, str) else base_url,
        widget_icon=widget_icon_to_store,
        system_prompt_extra=body.systemPromptExtra.strip() if isinstance(body.systemPromptExtra, str) else None,
        user_prompt_extra=body.userPromptExtra.strip() if isinstance(body.userPromptExtra, str) else None,
        whatsapp_phone_number_id=(
            body.whatsappPhoneNumberId.strip() if isinstance(body.whatsappPhoneNumberId, str) else None
        ),
        whatsapp_access_token=(
            body.whatsappAccessToken.strip() if isinstance(body.whatsappAccessToken, str) else None
        ),
        whatsapp_app_secret=(
            body.whatsappAppSecret.strip() if isinstance(body.whatsappAppSecret, str) else None
        ),
        whatsapp_verify_token=(
            body.whatsappVerifyToken.strip() if isinstance(body.whatsappVerifyToken, str) else None
        ),
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Assistant not found")
    return {"success": True}


@router.delete("/api/chatbots/{id}")
def delete_chatbot_route(id: str, user=Depends(authenticate), db: Session = Depends(get_db)):
    try:
        if DISABLE_AUTH:
            existing = find_chatbot(db, id)
            if not existing:
                raise HTTPException(status_code=404, detail="Assistant not found")
            removed = remove_chatbot(db, id, existing.user_id)
        else:
            removed = remove_chatbot(db, id, user["userId"])
        if not removed:
            raise HTTPException(status_code=404, detail="Assistant not found")

        delete_chatbot_documents(id)

        from backend.config import AVATAR_DIR
        import os
        try:
            for f in os.listdir(AVATAR_DIR):
                if f.startswith(f"{id}."):
                    os.remove(os.path.join(AVATAR_DIR, f))
        except FileNotFoundError:
            pass

        return {"success": True}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to delete assistant")


@router.get("/api/stats")
def global_stats(db: Session = Depends(get_db)):
    try:
        return get_global_stats(db)
    except Exception:
        raise HTTPException(status_code=500, detail="Failed")


@router.get("/api/chatbots/{id}/messages")
def get_messages(id: str, limit: int = 200, user=Depends(authenticate), db: Session = Depends(get_db)):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    limit = min(500, max(1, limit or 200))
    messages = list_messages(db, id, limit)
    payload = [
        {"id": m.id, "role": m.role, "content": m.content, "ip": m.ip, "userIdentifier": m.user_identifier,
         "model": m.model, "createdAt": m.created_at.isoformat()}
        for m in messages
    ]
    return Response(content=__import__("json").dumps(payload), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.post("/api/chatbots/{id}/conversation-takeover")
def update_conversation_takeover(
    id: str, body: ConversationTakeoverBody, user=Depends(authenticate), db: Session = Depends(get_db),
):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    visitor_id = body.visitorId.strip() if isinstance(body.visitorId, str) else ""
    if not visitor_id or len(visitor_id) > 255:
        raise HTTPException(status_code=400, detail="A valid visitor ID is required")
    active = set_conversation_takeover(db, id, visitor_id, user["userId"], body.active)
    return {"active": active}


@router.post("/api/chatbots/{id}/human-reply", status_code=201)
async def send_human_reply(
    id: str, body: HumanReplyBody, user=Depends(authenticate), db: Session = Depends(get_db),
):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    visitor_id = body.visitorId.strip() if isinstance(body.visitorId, str) else ""
    content = body.content.strip() if isinstance(body.content, str) else ""
    if not visitor_id or len(visitor_id) > 255:
        raise HTTPException(status_code=400, detail="A valid visitor ID is required")
    if not content:
        raise HTTPException(status_code=400, detail="A message is required")
    if len(content) > 4000:
        raise HTTPException(status_code=400, detail="Message is too long")

    # Sending also renews the lease, so an answer cannot race an automatic response.
    set_conversation_takeover(db, id, visitor_id, user["userId"], True)
    if visitor_id.startswith("whatsapp:"):
        settings = get_chatbot_whatsapp_settings(db, id) or {}
        if not settings.get("phoneNumberId") or not settings.get("accessToken"):
            raise HTTPException(status_code=400, detail="WhatsApp is not fully configured")
        from backend.routers.whatsapp import _send_reply, _tracked_cta_reply
        try:
            await _send_reply(
                settings["phoneNumberId"],
                settings["accessToken"],
                visitor_id.removeprefix("whatsapp:"),
                _tracked_cta_reply(id, visitor_id.removeprefix("whatsapp:"), content),
            )
        except Exception:
            raise HTTPException(status_code=502, detail="Could not deliver the WhatsApp message")

    latest = db.query(Message).filter(
        Message.chatbot_id == id, Message.user_identifier == visitor_id,
    ).order_by(Message.created_at.desc()).first()
    message = insert_message(
        db, id, "assistant", content,
        ip=latest.ip if latest else "",
        user_identifier=visitor_id,
        model="human",
    )
    return {
        "id": message.id,
        "role": message.role,
        "content": message.content,
        "ip": message.ip,
        "userIdentifier": message.user_identifier,
        "model": message.model,
        "createdAt": message.created_at.isoformat(),
    }


@router.get("/api/chatbots/{id}/stats")
def chatbot_stats(id: str, user=Depends(authenticate), db: Session = Depends(get_db)):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    return Response(content=__import__("json").dumps(get_chat_stats(db, id)), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/api/chatbots/{id}/messages/export")
def export_messages(id: str, format: str = "csv", user=Depends(authenticate), db: Session = Depends(get_db)):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    messages = list_messages(db, id, 1000)
    fmt = (format or "csv").lower()
    if fmt == "json":
        payload = [
            {"id": m.id, "role": m.role, "content": m.content, "ip": m.ip, "userIdentifier": m.user_identifier,
             "model": m.model, "createdAt": m.created_at.isoformat()}
            for m in messages
        ]
        return Response(
            content=__import__("json").dumps(payload), media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="chats-{id}.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    writer.writerow(["id", "role", "content", "ip", "userIdentifier", "model", "createdAt"])
    for m in messages:
        writer.writerow([m.id, m.role, m.content, m.ip, m.user_identifier, m.model, m.created_at.isoformat()])
    return Response(
        content=buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="chats-{id}.csv"'},
    )


@router.get("/api/chatbots/{id}/appearance")
def get_appearance(id: str, user=Depends(authenticate), db: Session = Depends(get_db)):
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    appearance = get_chatbot_appearance(db, id)
    if appearance and appearance["avatar"].startswith("data:image/"):
        bot = find_chatbot(db, id)
        url = store_avatar(id, appearance["avatar"])
        if url and bot:
            update_chatbot_settings(db, id, bot.user_id, avatar=url)
            appearance["avatar"] = url
    if appearance and appearance["widgetIcon"].startswith("data:image/"):
        bot = find_chatbot(db, id)
        url = store_widget_icon(id, appearance["widgetIcon"])
        if url and bot:
            update_chatbot_settings(db, id, bot.user_id, widget_icon=url)
            appearance["widgetIcon"] = url
    if appearance is not None:
        appearance["layout"] = get_scraped_layout(id)
    return appearance


@router.get("/api/chatbots/{id}/prompt-extras")
def get_prompt_extras(id: str, user=Depends(authenticate), db: Session = Depends(get_db)):
    """The owner's prompt additions, for the Settings tab to edit.

    Authenticated and ownership-scoped: this text shapes the assistant's behaviour and is never
    exposed through the public widget endpoints.
    """
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    extras = get_chatbot_prompt_extras(db, id)
    if not extras:
        raise HTTPException(status_code=404, detail="Assistant not found")
    return {
        **extras,
        "systemPromptExtraLimit": MAX_SYSTEM_PROMPT_EXTRA,
        "userPromptExtraLimit": MAX_USER_PROMPT_EXTRA,
    }


@router.get("/api/chatbots/{id}/whatsapp")
def get_whatsapp_settings(id: str, user=Depends(authenticate), db: Session = Depends(get_db)):
    """Return configuration state without ever returning stored WhatsApp secrets."""
    if not find_chatbot_for_request(db, id, user["userId"]):
        raise HTTPException(status_code=404, detail="Assistant not found")
    settings = get_chatbot_whatsapp_settings(db, id)
    if not settings:
        raise HTTPException(status_code=404, detail="Assistant not found")
    return {
        "phoneNumberId": settings["phoneNumberId"],
        "hasAccessToken": bool(settings["accessToken"]),
        "hasAppSecret": bool(settings["appSecret"]),
        "hasVerifyToken": bool(settings["verifyToken"]),
        "configured": all(settings.values()),
    }
