from sqlalchemy import create_engine, Column, String, Text, DateTime, ForeignKey, Integer, Index, func, distinct, event, inspect
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship, Session
from datetime import datetime, timedelta
import os
import random
import string
from backend.config import DATABASE_URL
from backend.lib.encryption import encrypt_api_key, decrypt_api_key

_is_sqlite = DATABASE_URL.startswith("sqlite://")
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
)


if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    # Password login was replaced by email magic links; kept nullable for accounts created
    # before the switch. No code path writes to it anymore.
    password = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    chatbots = relationship("Chatbot", back_populates="owner", cascade="all, delete-orphan")

class MagicLink(Base):
    __tablename__ = "magic_links"
    id = Column(String, primary_key=True)
    email = Column(String, nullable=False, index=True)
    # sha256 of the raw token mailed to the user — the raw value is never persisted.
    token_hash = Column(String, nullable=False, unique=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    # Same value as the `jti` claim inside the refresh JWT, so a presented token can be
    # looked up and checked for revocation without storing the token itself.
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Chatbot(Base):
    __tablename__ = "chatbots"
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    avatar = Column(String, default="")
    provider = Column(String, default="openai-compatible")
    model = Column(String, default="gpt-4o-mini")
    api_key = Column(String, default="")
    base_url = Column(String, default="")
    accent_color = Column(String, default="#111111")
    theme = Column(String, default="dark")
    widget_icon = Column(String, default="")
    website = Column(String, default="")
    # Owner-authored text appended to the system prompt and to every outgoing visitor
    # message. See backend/lib/system_prompt.py for how each one is framed.
    system_prompt_extra = Column(Text, nullable=False, default="", server_default="")
    user_prompt_extra = Column(Text, nullable=False, default="", server_default="")
    whatsapp_phone_number_id = Column(String, nullable=False, default="", server_default="")
    whatsapp_access_token = Column(Text, nullable=False, default="", server_default="")
    whatsapp_app_secret = Column(Text, nullable=False, default="", server_default="")
    whatsapp_verify_token = Column(Text, nullable=False, default="", server_default="")
    developer_api_key_hash = Column(String, nullable=True)
    developer_api_key_prefix = Column(String, nullable=True)
    developer_api_key_created_at = Column(DateTime, nullable=True)

    owner = relationship("User", back_populates="chatbots")
    sources = relationship("Source", back_populates="chatbot", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="chatbot", cascade="all, delete-orphan")
    whatsapp_receipts = relationship("WhatsAppMessageReceipt", back_populates="chatbot", cascade="all, delete-orphan")
    conversation_takeovers = relationship("ConversationTakeover", back_populates="chatbot", cascade="all, delete-orphan")
    analytics_events = relationship("AnalyticsEvent", back_populates="chatbot", cascade="all, delete-orphan")
    intent_cache_entries = relationship("IntentCacheEntry", back_populates="chatbot", cascade="all, delete-orphan")


class WhatsAppMessageReceipt(Base):
    """A processed Meta message ID, used to ignore webhook retries."""

    __tablename__ = "whatsapp_message_receipts"
    id = Column(String, primary_key=True)
    chatbot_id = Column(String, ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    chatbot = relationship("Chatbot", back_populates="whatsapp_receipts")


class AnalyticsEvent(Base):
    """One visitor's progress through a widget, WhatsApp, or API conversion funnel."""

    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("ix_analytics_events_funnel", "chatbot_id", "channel", "created_at"),
    )

    id = Column(String, primary_key=True)
    chatbot_id = Column(String, ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False)
    channel = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    visitor_id = Column(String, nullable=False)
    label = Column(Text, nullable=False, default="", server_default="")
    # WhatsApp and API CTA impressions use this. Clicks resolve an opaque event ID, so callers
    # can never turn the public redirect endpoint into an arbitrary open redirect.
    target_url = Column(Text, nullable=False, default="", server_default="")
    # Set only on a "message" event, after the full reply finishes generating. Null on every
    # other event type and on a message that never got a full reply (a takeover, a rate limit,
    # a provider error) — those are not a real round trip, so they must not skew the latency chart.
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    chatbot = relationship("Chatbot", back_populates="analytics_events")


class IntentCacheEntry(Base):
    """A reusable semantic intent keyed by an assistant-scoped hash of a visitor message."""

    __tablename__ = "intent_cache_entries"
    __table_args__ = (
        Index("ux_intent_cache_chatbot_hash", "chatbot_id", "message_hash", unique=True),
    )

    id = Column(String, primary_key=True)
    chatbot_id = Column(String, ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False)
    message_hash = Column(String, nullable=False)
    label = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    chatbot = relationship("Chatbot", back_populates="intent_cache_entries")

class Source(Base):
    __tablename__ = "sources"
    id = Column(String, primary_key=True)
    chatbot_id = Column(String, ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False)
    type = Column(String, nullable=False)
    locator = Column(String, nullable=False)
    status = Column(String, default="queued")
    error = Column(Text)
    content_hash = Column(String)
    page_count = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    chatbot = relationship("Chatbot", back_populates="sources")

class Message(Base):
    __tablename__ = "messages"
    id = Column(String, primary_key=True)
    chatbot_id = Column(String, ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    ip = Column(String, default="")
    user_identifier = Column(String, default="")
    model = Column(String, default="")
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    chatbot = relationship("Chatbot", back_populates="messages")


class ConversationTakeover(Base):
    """A renewable lease that pauses automated replies for one visitor conversation."""

    __tablename__ = "conversation_takeovers"
    chatbot_id = Column(String, ForeignKey("chatbots.id", ondelete="CASCADE"), primary_key=True)
    visitor_id = Column(String, primary_key=True)
    admin_user_id = Column(String, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    chatbot = relationship("Chatbot", back_populates="conversation_takeovers")

ALEMBIC_BASELINE_REVISION = "0001"
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def alembic_config():
    """Alembic configuration for the in-process upgrade.

    ``alembic.ini`` only carries logging settings and CLI conveniences, so a deployment that
    ships the backend without it still migrates: the file is used when present and skipped
    otherwise. ``script_location`` is always set from this file's location because the working
    directory of the server process is not guaranteed.
    """
    from alembic.config import Config

    ini_path = os.path.join(_REPO_ROOT, "alembic.ini")
    config = Config(ini_path) if os.path.isfile(ini_path) else Config()
    config.set_main_option("script_location", os.path.join(_REPO_ROOT, "backend", "migrations"))
    return config


def init_db():
    """Bring the schema up to date, adopting a database that predates Alembic.

    Tables used to be created by ``Base.metadata.create_all``, which leaves no version
    marker behind. Such a database already matches the baseline revision, so it is stamped
    rather than rebuilt; a fresh database has no tables at all and is built by the upgrade.

    Called once at import in ``backend/main.py``, which assumes a single application process
    (see the Dockerfile CMD). If uvicorn is ever given ``--workers``, move the upgrade to
    ``docker-entrypoint.sh`` so it runs once before any worker starts.
    """
    from alembic import command

    config = alembic_config()
    with engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())
        config.attributes["connection"] = connection
        if "alembic_version" not in tables and "chatbots" in tables:
            command.stamp(config, ALEMBIC_BASELINE_REVISION)
        command.upgrade(config, "head")
        connection.commit()

def find_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(User.email == email).first()

def find_user_by_id(db: Session, user_id: str) -> User | None:
    return db.query(User).filter(User.id == user_id).first()

def get_or_create_user(db: Session, email: str) -> User:
    """Magic-link sign-in doubles as sign-up: the first verified link for an email creates
    the account. Gated by ENABLE_REGISTRATIONS at the router level, before a link is sent."""
    user = find_user_by_email(db, email)
    if user:
        return user
    import uuid
    user_id = "user_" + uuid.uuid4().hex[:8]
    user = User(id=user_id, email=email, password=None, created_at=datetime.utcnow())
    db.add(user)
    db.commit()
    return user

def insert_magic_link(db: Session, id: str, email: str, token_hash: str, expires_at: datetime) -> MagicLink:
    link = MagicLink(id=id, email=email, token_hash=token_hash, expires_at=expires_at, created_at=datetime.utcnow())
    db.add(link)
    db.commit()
    return link

def find_valid_magic_link(db: Session, token_hash: str) -> MagicLink | None:
    return db.query(MagicLink).filter(
        MagicLink.token_hash == token_hash,
        MagicLink.used_at.is_(None),
        MagicLink.expires_at > datetime.utcnow(),
    ).first()

def mark_magic_link_used(db: Session, link: MagicLink) -> None:
    link.used_at = datetime.utcnow()
    db.commit()

def insert_refresh_token(db: Session, id: str, user_id: str, expires_at: datetime) -> RefreshToken:
    token = RefreshToken(id=id, user_id=user_id, expires_at=expires_at, created_at=datetime.utcnow())
    db.add(token)
    db.commit()
    return token

def find_active_refresh_token(db: Session, id: str) -> RefreshToken | None:
    return db.query(RefreshToken).filter(
        RefreshToken.id == id,
        RefreshToken.revoked_at.is_(None),
        RefreshToken.expires_at > datetime.utcnow(),
    ).first()

def revoke_refresh_token(db: Session, id: str) -> None:
    token = db.query(RefreshToken).filter(RefreshToken.id == id).first()
    if token:
        token.revoked_at = datetime.utcnow()
        db.commit()

def list_chatbots(db: Session, user_id: str) -> list[Chatbot]:
    return db.query(Chatbot).filter(Chatbot.user_id == user_id).order_by(Chatbot.created_at.desc()).all()

def find_chatbot(db: Session, id: str, user_id: str | None = None) -> Chatbot | None:
    q = db.query(Chatbot).filter(Chatbot.id == id)
    if user_id is not None:
        q = q.filter(Chatbot.user_id == user_id)
    return q.first()

def insert_chatbot(db: Session, **fields) -> Chatbot:
    fields.setdefault("created_at", datetime.utcnow())
    bot = Chatbot(**fields)
    db.add(bot)
    db.commit()
    return bot

def remove_chatbot(db: Session, id: str, user_id: str) -> bool:
    bot = db.query(Chatbot).filter(Chatbot.id == id, Chatbot.user_id == user_id).first()
    if not bot:
        return False
    db.delete(bot)
    db.commit()
    return True

_SETTINGS_FIELDS = [
    "name", "avatar", "provider", "model", "base_url", "widget_icon", "website",
    "system_prompt_extra", "user_prompt_extra", "whatsapp_phone_number_id",
]

_ENCRYPTED_SETTINGS_FIELDS = {
    "api_key", "whatsapp_access_token", "whatsapp_app_secret", "whatsapp_verify_token",
}

def update_chatbot_settings(db: Session, id: str, user_id: str, **settings) -> bool:
    bot = db.query(Chatbot).filter(Chatbot.id == id, Chatbot.user_id == user_id).first()
    if not bot:
        return False
    for field in _SETTINGS_FIELDS:
        if settings.get(field) is not None:
            setattr(bot, field, settings[field])
    for field in _ENCRYPTED_SETTINGS_FIELDS:
        if field in settings and settings[field] is not None:
            setattr(bot, field, encrypt_api_key(settings[field]) if settings[field] else "")
    db.commit()
    return True

def get_chatbot_appearance(db: Session, id: str) -> dict | None:
    bot = db.query(Chatbot).filter(Chatbot.id == id).first()
    if not bot:
        return None
    return {
        "name": bot.name, "avatar": bot.avatar or "", "widgetIcon": bot.widget_icon,
    }

def get_chatbot_settings(db: Session, id: str) -> dict | None:
    bot = db.query(Chatbot).filter(Chatbot.id == id).first()
    if not bot:
        return None
    return {
        "provider": bot.provider, "model": bot.model, "apiKey": decrypt_api_key(bot.api_key),
        "baseUrl": bot.base_url or "",
        "systemPromptExtra": bot.system_prompt_extra or "",
        "userPromptExtra": bot.user_prompt_extra or "",
    }

def get_chatbot_prompt_extras(db: Session, id: str) -> dict | None:
    """The owner-authored prompt additions on their own, for the dashboard to edit.

    Kept out of get_chatbot_appearance() on purpose: that one also answers the
    unauthenticated /api/public/appearance endpoint, which visitors can read.
    """
    bot = db.query(Chatbot).filter(Chatbot.id == id).first()
    if not bot:
        return None
    return {
        "systemPromptExtra": bot.system_prompt_extra or "",
        "userPromptExtra": bot.user_prompt_extra or "",
    }


def get_chatbot_whatsapp_settings(db: Session, id: str) -> dict | None:
    """Return private WhatsApp credentials for server-side webhook handling only."""
    bot = db.query(Chatbot).filter(Chatbot.id == id).first()
    if not bot:
        return None
    return {
        "phoneNumberId": bot.whatsapp_phone_number_id or "",
        "accessToken": decrypt_api_key(bot.whatsapp_access_token),
        "appSecret": decrypt_api_key(bot.whatsapp_app_secret),
        "verifyToken": decrypt_api_key(bot.whatsapp_verify_token),
    }


def claim_whatsapp_message(db: Session, message_id: str, chatbot_id: str) -> bool:
    """Atomically record an inbound message; false means Meta already delivered it."""
    from sqlalchemy.exc import IntegrityError

    db.add(WhatsAppMessageReceipt(id=message_id, chatbot_id=chatbot_id, created_at=datetime.utcnow()))
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False

def create_source(db: Session, id: str, chatbot_id: str, type: str, locator: str) -> Source:
    now = datetime.utcnow()
    source = Source(id=id, chatbot_id=chatbot_id, type=type, locator=locator, created_at=now, updated_at=now)
    db.add(source)
    db.commit()
    return source

def list_sources(db: Session, chatbot_id: str) -> list[Source]:
    return db.query(Source).filter(Source.chatbot_id == chatbot_id).order_by(Source.created_at.desc()).all()

def delete_source(db: Session, source_id: str, chatbot_id: str) -> bool:
    source = db.query(Source).filter(Source.id == source_id, Source.chatbot_id == chatbot_id).first()
    if not source:
        return False
    db.delete(source)
    db.commit()
    return True

SOURCE_STATUSES_IN_PROGRESS = ("queued", "crawling", "parsing", "indexing")
# A crawl visits at most MAX_CRAWL_PAGES pages one at a time; one still unfinished after this long
# died with its process, for example in a deploy, and no longer blocks the next crawl.
STALE_CRAWL_AFTER = timedelta(hours=2)

def _crawl_in_progress():
    return Source.status.in_(SOURCE_STATUSES_IN_PROGRESS) & (Source.updated_at > datetime.utcnow() - STALE_CRAWL_AFTER)

def list_url_sources_crawled_before(db: Session, cutoff: datetime) -> list[Source]:
    return (
        db.query(Source)
        .filter(Source.type == "url", Source.updated_at < cutoff, ~_crawl_in_progress())
        .order_by(Source.updated_at)
        .all()
    )

def claim_source_crawl(db: Session, source: Source, crawled_before: datetime | None) -> bool:
    """Queue a crawl of the source unless its assistant is already crawling, or the source was crawled since
    `crawled_before`. Locking the assistant's row makes the check and the claim one step across processes."""
    db.query(Chatbot.id).filter(Chatbot.id == source.chatbot_id).with_for_update().first()
    busy = db.query(Source.id).filter(Source.chatbot_id == source.chatbot_id, _crawl_in_progress()).first()
    db.refresh(source)
    if busy or (crawled_before is not None and source.updated_at >= crawled_before):
        db.rollback()
        return False
    source.status = "queued"
    source.error = None
    source.updated_at = datetime.utcnow()
    db.commit()
    return True

def insert_message(db: Session, chatbot_id: str, role: str, content: str, ip: str = "", user_identifier: str = "",
                    model: str = "", prompt_tokens: int = 0, completion_tokens: int = 0, total_tokens: int = 0) -> Message:
    id = f"msg_{int(datetime.utcnow().timestamp() * 1000)}_{''.join(random.choices(string.ascii_lowercase + string.digits, k=6))}"
    message = Message(id=id, chatbot_id=chatbot_id, role=role, content=content, ip=ip, user_identifier=user_identifier,
                       model=model, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=total_tokens,
                       created_at=datetime.utcnow())
    db.add(message)
    db.commit()
    return message

def list_messages(db: Session, chatbot_id: str, limit: int = 200) -> list[Message]:
    return db.query(Message).filter(Message.chatbot_id == chatbot_id).order_by(Message.created_at.desc()).limit(limit).all()


TAKEOVER_LEASE = timedelta(seconds=75)


def set_conversation_takeover(
    db: Session, chatbot_id: str, visitor_id: str, admin_user_id: str, active: bool,
) -> bool:
    takeover = db.query(ConversationTakeover).filter(
        ConversationTakeover.chatbot_id == chatbot_id,
        ConversationTakeover.visitor_id == visitor_id,
    ).first()
    if not active:
        if takeover:
            db.delete(takeover)
            db.commit()
        return False

    now = datetime.utcnow()
    if takeover:
        takeover.admin_user_id = admin_user_id
        takeover.expires_at = now + TAKEOVER_LEASE
        takeover.updated_at = now
    else:
        takeover = ConversationTakeover(
            chatbot_id=chatbot_id,
            visitor_id=visitor_id,
            admin_user_id=admin_user_id,
            expires_at=now + TAKEOVER_LEASE,
            updated_at=now,
        )
        db.add(takeover)
    db.commit()
    return True


def conversation_takeover_active(db: Session, chatbot_id: str, visitor_id: str) -> bool:
    return db.query(ConversationTakeover).filter(
        ConversationTakeover.chatbot_id == chatbot_id,
        ConversationTakeover.visitor_id == visitor_id,
        ConversationTakeover.expires_at > datetime.utcnow(),
    ).first() is not None


def list_human_messages(
    db: Session, chatbot_id: str, visitor_id: str, after: datetime | None = None, limit: int = 50,
) -> list[Message]:
    query = db.query(Message).filter(
        Message.chatbot_id == chatbot_id,
        Message.user_identifier == visitor_id,
        Message.role == "assistant",
        Message.model == "human",
    )
    if after is not None:
        query = query.filter(Message.created_at > after)
    return query.order_by(Message.created_at.asc(), Message.id.asc()).limit(limit).all()

CHAT_SESSION_TIMEOUT = timedelta(minutes=10)


def list_messages_for_visitor(
    db: Session,
    chatbot_id: str,
    visitor_id: str,
    limit: int = 10,
    *,
    now: datetime | None = None,
) -> list[Message]:
    messages = db.query(Message).filter(
        Message.chatbot_id == chatbot_id,
        Message.user_identifier == visitor_id,
    ).order_by(Message.created_at.desc(), Message.id.desc()).limit(limit).all()
    if not messages:
        return []

    current_time = now or datetime.utcnow()
    newest_time = messages[0].created_at
    if newest_time is None or current_time - newest_time > CHAT_SESSION_TIMEOUT:
        return []

    current_session = [messages[0]]
    newer_time = newest_time
    for message in messages[1:]:
        if message.created_at is None or newer_time - message.created_at > CHAT_SESSION_TIMEOUT:
            break
        current_session.append(message)
        newer_time = message.created_at

    return list(reversed(current_session))

def get_chat_stats(db: Session, chatbot_id: str) -> dict:
    total = db.query(func.count(Message.id)).filter(Message.chatbot_id == chatbot_id, Message.role == "user").scalar() or 0
    users = db.query(func.count(distinct(Message.user_identifier))).filter(
        Message.chatbot_id == chatbot_id, Message.user_identifier != "", Message.user_identifier != "system").scalar() or 0
    return {"total": total, "users": users}

def count_messages_since(db: Session, chatbot_id: str, since: datetime) -> int:
    return db.query(func.count(Message.id)).filter(
        Message.chatbot_id == chatbot_id, Message.role == "user", Message.created_at >= since).scalar() or 0

def get_global_stats(db: Session) -> dict:
    total_messages = db.query(func.count(Message.id)).filter(Message.role == "user").scalar() or 0
    since = datetime.utcnow() - timedelta(minutes=5)
    active_sessions = db.query(func.count(distinct(Message.user_identifier))).filter(
        Message.created_at > since, Message.user_identifier != "", Message.user_identifier != "system", Message.role == "user").scalar() or 0
    return {"totalMessages": total_messages, "activeSessions": active_sessions}
