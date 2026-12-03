"""Persistence and aggregation for assistant conversion funnels."""

from datetime import datetime
from urllib.parse import urlparse
import math
import re
import uuid

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db import AnalyticsEvent, IntentCacheEntry
from backend.lib.intents import fallback_intent_label, intent_message_hash

CHANNELS = {"widget", "whatsapp", "api"}
EVENT_TYPES = {"visitor", "message", "cta_displayed", "cta_clicked"}
_INTENT_STOPWORDS = {
    "a", "about", "an", "and", "are", "can", "could", "do", "does", "for", "how", "i", "in", "is",
    "me", "my", "of", "on", "please", "the", "to", "we", "what", "when", "where", "with", "you", "your",
    "bitte", "das", "der", "die", "ein", "eine", "für", "ich", "ist", "kann", "mir", "sie", "und", "was",
    "wann", "wie", "wo", "zu",
}


def record_event(
    db: Session,
    chatbot_id: str,
    channel: str,
    event_type: str,
    visitor_id: str,
    *,
    label: str = "",
    target_url: str = "",
) -> AnalyticsEvent:
    if channel not in CHANNELS or event_type not in EVENT_TYPES:
        raise ValueError("Unsupported analytics event")
    visitor = (visitor_id or "").strip()
    if not visitor or len(visitor) > 255:
        raise ValueError("Invalid visitor ID")
    if target_url:
        parsed = urlparse(target_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or len(target_url) > 4000:
            raise ValueError("Invalid CTA target")
    display_label = " ".join((label or "").split())[:300]

    event = AnalyticsEvent(
        id=uuid.uuid4().hex,
        chatbot_id=chatbot_id,
        channel=channel,
        event_type=event_type,
        visitor_id=visitor,
        label=display_label,
        target_url=target_url,
    )
    db.add(event)
    db.commit()
    return event


def update_event_label(db: Session, event_id: str, label: str) -> None:
    event = db.query(AnalyticsEvent).filter(AnalyticsEvent.id == event_id).first()
    if not event:
        return
    event.label = " ".join((label or "").split())[:300]
    db.commit()


def record_event_duration(db: Session, event_id: str, duration_ms: int) -> None:
    """Record how long a message's full reply took to generate, once it's known.

    Set on the "message" event created when the message was received, since the round trip
    isn't over until the reply is. Skipped for anything that never got a full generated reply
    (a takeover, a rate limit, a provider error) so those don't skew the latency chart.
    """
    if duration_ms < 0:
        return
    event = db.query(AnalyticsEvent).filter(AnalyticsEvent.id == event_id).first()
    if not event:
        return
    event.duration_ms = duration_ms
    db.commit()


def get_cached_intent(db: Session, chatbot_id: str, message: str) -> str | None:
    entry = db.query(IntentCacheEntry).filter(
        IntentCacheEntry.chatbot_id == chatbot_id,
        IntentCacheEntry.message_hash == intent_message_hash(message),
    ).first()
    return entry.label if entry else None


def cache_intent(db: Session, chatbot_id: str, message: str, label: str) -> None:
    clean_label = " ".join((label or "").split())[:300]
    if not clean_label or clean_label == "General enquiry":
        return
    message_hash = intent_message_hash(message)
    entry = db.query(IntentCacheEntry).filter(
        IntentCacheEntry.chatbot_id == chatbot_id,
        IntentCacheEntry.message_hash == message_hash,
    ).first()
    if entry:
        entry.label = clean_label
    else:
        db.add(IntentCacheEntry(
            id=uuid.uuid4().hex,
            chatbot_id=chatbot_id,
            message_hash=message_hash,
            label=clean_label,
        ))
    try:
        db.commit()
    except IntegrityError:
        # Another worker may have populated the same assistant/message key after our lookup.
        db.rollback()


def funnel_counts(
    db: Session,
    chatbot_id: str,
    channel: str,
    start: datetime,
    end: datetime,
) -> dict[str, int]:
    """Reach (unique people) feeding a volume funnel of raw event totals.

    Only the first stage counts unique people, since it measures how many distinct visitors
    were reached. Messages and CTA displays count every occurrence, not distinct visitors: a
    message is a message whether or not the same person sent five of them, and a CTA display is
    a display whether the same or a different message showed it. This is what lets the ratios
    answer "how many messages carried a CTA" and "how many displayed CTAs were actually clicked"
    directly, instead of diluting them through per-visitor dedup. Clicks are the one exception:
    they are deduplicated per visitor and CTA, since a repeat tap on the same link is one
    conversion, not several — this also keeps the click-through rate from exceeding 100%.
    """
    rows = db.query(AnalyticsEvent.event_type, func.count(AnalyticsEvent.id)).filter(
        AnalyticsEvent.chatbot_id == chatbot_id,
        AnalyticsEvent.channel == channel,
        AnalyticsEvent.created_at >= start,
        AnalyticsEvent.created_at < end,
        AnalyticsEvent.event_type != "cta_clicked",
    ).group_by(AnalyticsEvent.event_type).all()
    event_totals = dict(rows)

    users = db.query(func.count(func.distinct(AnalyticsEvent.visitor_id))).filter(
        AnalyticsEvent.chatbot_id == chatbot_id,
        AnalyticsEvent.channel == channel,
        AnalyticsEvent.event_type == "visitor",
        AnalyticsEvent.created_at >= start,
        AnalyticsEvent.created_at < end,
    ).scalar() or 0

    # A visitor tapping the same CTA repeatedly (a double tap, reopening the same link) is one
    # conversion, not several, so clicks are deduplicated per visitor and target before counting.
    clicked = db.query(AnalyticsEvent.visitor_id, AnalyticsEvent.label, AnalyticsEvent.target_url).filter(
        AnalyticsEvent.chatbot_id == chatbot_id,
        AnalyticsEvent.channel == channel,
        AnalyticsEvent.event_type == "cta_clicked",
        AnalyticsEvent.created_at >= start,
        AnalyticsEvent.created_at < end,
    ).distinct().count()

    return {
        "uniqueUsers": users,
        "messages": event_totals.get("message", 0),
        "ctaDisplayed": event_totals.get("cta_displayed", 0),
        "ctaClicked": clicked,
    }


def funnel_conversion_rates(counts: dict[str, int]) -> dict[str, float]:
    def rate(current: int, previous: int) -> float:
        return min(100.0, round(current * 100 / previous, 1)) if previous else 0.0

    # "Overall" is the chained product of the three stage rates below, not a fresh
    # clicks-over-users division: dividing directly can outrun what the stages themselves show
    # (messages is a total that can run well past 100% of users before being capped for display),
    # which would make the headline number bigger than the arrows underneath it ever justify.
    # Multiplying the same capped rates keeps the headline consistent with what's on screen.
    messages_rate = rate(counts["messages"], counts["uniqueUsers"])
    displayed_rate = rate(counts["ctaDisplayed"], counts["messages"])
    clicked_rate = rate(counts["ctaClicked"], counts["ctaDisplayed"])
    overall = round(messages_rate * displayed_rate * clicked_rate / 10_000, 1)

    return {
        "messages": messages_rate,
        "ctaDisplayed": displayed_rate,
        "ctaClicked": clicked_rate,
        "overall": overall,
    }


def latency_deciles(
    db: Session,
    chatbot_id: str,
    channel: str,
    start: datetime,
    end: datetime,
) -> list[int]:
    """The 10 decile boundaries (p10..p100, in milliseconds) of how long a full reply took.

    Nearest-rank: with the durations sorted, decile k is the value at position ceil(k/10 * n),
    so the ten bars show the whole spread of a source's round-trip time, not just one cutoff.
    Empty when nothing in the period has a recorded duration.
    """
    durations = [
        row[0] for row in db.query(AnalyticsEvent.duration_ms).filter(
            AnalyticsEvent.chatbot_id == chatbot_id,
            AnalyticsEvent.channel == channel,
            AnalyticsEvent.event_type == "message",
            AnalyticsEvent.duration_ms.isnot(None),
            AnalyticsEvent.created_at >= start,
            AnalyticsEvent.created_at < end,
        ).order_by(AnalyticsEvent.duration_ms.asc()).all()
    ]
    if not durations:
        return []
    total = len(durations)
    return [durations[min(total, math.ceil(decile / 10 * total)) - 1] for decile in range(1, 11)]


def top_event_items(
    db: Session,
    chatbot_id: str,
    channel: str,
    event_type: str,
    start: datetime,
    end: datetime,
) -> list[dict[str, str | int]]:
    normalized_label = func.lower(func.trim(AnalyticsEvent.label))
    # A repeat click by the same visitor on the same CTA is one conversion, not several — see
    # funnel_counts — so clicks are counted per distinct visitor rather than per event row.
    count_column = func.count(func.distinct(AnalyticsEvent.visitor_id)) if event_type == "cta_clicked" \
        else func.count(AnalyticsEvent.id)
    # Grouped by label alone, not (label, target_url): the same CTA button can resolve to
    # slightly different URLs across replies (a WhatsApp prefilled-text param, a differently
    # formatted phone number pulled from another crawled page, an extra query param) without
    # being a different CTA to the owner reading this list — the label is what they recognize.
    rows = db.query(
        func.min(AnalyticsEvent.label).label("display_label"),
        func.min(AnalyticsEvent.target_url).label("target_url"),
        count_column.label("event_count"),
    ).filter(
        AnalyticsEvent.chatbot_id == chatbot_id,
        AnalyticsEvent.channel == channel,
        AnalyticsEvent.event_type == event_type,
        AnalyticsEvent.label != "",
        AnalyticsEvent.created_at >= start,
        AnalyticsEvent.created_at < end,
    ).group_by(normalized_label).order_by(
        count_column.desc(),
        normalized_label.asc(),
    ).limit(5).all()
    return [
        {"label": label, "targetUrl": target_url or "", "count": count}
        for label, target_url, count in rows
    ]


def _intent_tokens(label: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9äöüß]+", label.lower())
    return {token for token in tokens if token not in _INTENT_STOPWORDS and len(token) > 1}


def top_message_intents(
    db: Session,
    chatbot_id: str,
    channel: str,
    start: datetime,
    end: datetime,
) -> list[dict[str, str | int]]:
    """Group common phrasings with substantially overlapping meaningful words."""
    normalized_label = func.lower(func.trim(AnalyticsEvent.label))
    rows = db.query(
        func.min(AnalyticsEvent.label).label("display_label"),
        func.count(AnalyticsEvent.id).label("event_count"),
    ).filter(
        AnalyticsEvent.chatbot_id == chatbot_id,
        AnalyticsEvent.channel == channel,
        AnalyticsEvent.event_type == "message",
        AnalyticsEvent.label != "",
        AnalyticsEvent.created_at >= start,
        AnalyticsEvent.created_at < end,
    ).group_by(normalized_label).order_by(func.count(AnalyticsEvent.id).desc()).limit(1000).all()

    grouped_labels: dict[str, dict] = {}
    for stored_label, count in rows:
        label = stored_label.removeprefix("intent:") if stored_label.startswith("intent:") else fallback_intent_label(stored_label)
        key = label.casefold()
        if key in grouped_labels:
            grouped_labels[key]["count"] += count
        else:
            grouped_labels[key] = {"label": label, "count": count}

    clusters: list[dict] = []
    for item in grouped_labels.values():
        label, count = item["label"], item["count"]
        tokens = _intent_tokens(label)
        best = None
        best_overlap = 0.0
        for cluster in clusters:
            if not tokens or not cluster["tokens"]:
                continue
            overlap = len(tokens & cluster["tokens"]) / min(len(tokens), len(cluster["tokens"]))
            if overlap >= 0.75 and overlap > best_overlap:
                best = cluster
                best_overlap = overlap
        if best is None:
            clusters.append({"label": label, "count": count, "peak": count, "tokens": tokens})
            continue
        best["count"] += count
        if count > best["peak"]:
            best.update(label=label, peak=count, tokens=tokens)

    clusters.sort(key=lambda item: (-item["count"], item["label"].lower()))
    return [
        {"label": item["label"], "targetUrl": "", "count": item["count"]}
        for item in clusters[:5]
    ]


def find_cta_impression(db: Session, event_id: str) -> AnalyticsEvent | None:
    return db.query(AnalyticsEvent).filter(
        AnalyticsEvent.id == event_id,
        AnalyticsEvent.event_type == "cta_displayed",
        AnalyticsEvent.channel.in_({"whatsapp", "api"}),
        AnalyticsEvent.target_url != "",
    ).first()
