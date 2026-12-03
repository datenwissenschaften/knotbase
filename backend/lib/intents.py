"""Short, reusable intent labels for analytics; raw visitor messages never reach the report."""

import hashlib
import re
import unicodedata

import httpx

_TOPIC_RULES = (
    ({"pipe", "pipes", "plumber", "plumbing", "leak", "leaking", "drain", "toilet", "geyser"}, "Plumbing assistance"),
    ({"cat", "dog", "pet", "animal"}, "Pet assistance"),
    ({"tree", "trees", "plant", "planting", "garden", "gardening", "landscape", "landscaping"}, "Tree and landscaping services"),
    ({"price", "prices", "pricing", "cost", "costs", "quote", "quotation", "fee", "fees"}, "Pricing and quotes"),
    ({"hour", "hours", "open", "opening", "close", "closing"}, "Opening hours"),
    ({"location", "located", "address", "directions"}, "Location and directions"),
    ({"book", "booking", "reserve", "reservation", "appointment", "schedule"}, "Bookings and appointments"),
    ({"contact", "call", "phone", "email", "reach"}, "Contact information"),
    ({"deliver", "delivery", "shipping", "ship"}, "Delivery and shipping"),
    ({"refund", "return", "returns", "cancel", "cancellation"}, "Returns and cancellations"),
)


def intent_message_hash(message: str) -> str:
    """Hash a stable representation so cache rows never contain the visitor's wording."""
    normalized = unicodedata.normalize("NFKC", message or "").casefold()
    normalized = " ".join(re.findall(r"\w+", normalized, flags=re.UNICODE))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def fallback_intent_label(message: str) -> str:
    """Produce a private, bounded topic when classification is unavailable."""
    tokens = re.findall(r"[a-z0-9äöüß]+", (message or "").lower())
    token_set = set(tokens)
    if token_set & {"lost", "missing", "away"} and token_set & {"cat", "dog", "pet", "animal"}:
        return "Lost pet assistance"
    if token_set & {"burst", "emergency", "flood", "flooding"} and token_set & {
        "pipe", "pipes", "plumber", "plumbing", "leak", "water",
    }:
        return "Emergency plumbing"
    for keywords, label in _TOPIC_RULES:
        if token_set & keywords:
            return label
    # Never construct a report label from an unrecognised visitor message. The classifier can
    # supply a semantic topic later; until then, a fixed bucket keeps raw wording and personal
    # details out of Insights.
    return "General enquiry"


def _clean_classifier_label(value: str, fallback: str) -> str:
    label = re.sub(r"^[\s\"'`*-]+|[\s\"'`*.:-]+$", "", (value or "").splitlines()[0]).strip()
    label = re.sub(r"^(?:intent|topic)\s*:\s*", "", label, flags=re.IGNORECASE)
    words = label.split()
    if not 2 <= len(words) <= 6 or len(label) > 80:
        return fallback
    return label[0].upper() + label[1:]


async def classify_intent(
    message: str,
    *,
    model_url: str,
    model: str,
    api_key: str = "",
) -> str:
    """Ask the configured chat provider for a generic topic without delaying the main reply."""
    fallback = fallback_intent_label(message)
    if not model_url or not model:
        return fallback
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(
                f"{model_url.rstrip('/')}/chat/completions",
                headers=headers,
                json={
                    "model": model,
                    "stream": False,
                    "temperature": 0,
                    "max_tokens": 20,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Classify the visitor message into one generic customer intent or topic. "
                                "Return only a reusable 2-5 word noun phrase. Remove personal details, names, "
                                "locations and exact wording. Examples: 'My pipe burst' -> 'Emergency plumbing'; "
                                "'My cat ran away' -> 'Lost pet assistance'; 'Who plants mature trees?' -> "
                                "'Tree planting services'."
                            ),
                        },
                        {"role": "user", "content": message[:1000]},
                    ],
                },
            )
            response.raise_for_status()
            content = response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return _clean_classifier_label(content, fallback)
    except Exception:
        return fallback
