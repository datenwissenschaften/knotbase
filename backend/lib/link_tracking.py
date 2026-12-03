"""Channel attribution for customer-facing Markdown links."""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_MARKDOWN_LINK_RE = re.compile(r"(\[[^\]\n]+\]\()(https?://[^\s)]+)(\))")


def add_utm_parameters(url: str, channel: str) -> str:
    """Add Knotbase attribution while preserving existing query parameters and fragments."""
    try:
        parsed = urlsplit(url)
    except ValueError:
        return url
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return url
    # This URL already resolves an attributed CTA and redirects to the stored destination.
    if parsed.path.startswith("/api/public/cta/"):
        return url
    query = parse_qsl(parsed.query, keep_blank_values=True)
    existing = {key.lower() for key, _value in query}
    additions = (
        ("utm_source", "knotbase"),
        ("utm_medium", channel if channel in {"widget", "whatsapp", "api"} else "assistant"),
        ("utm_campaign", "assistant_referral"),
    )
    query.extend((key, value) for key, value in additions if key not in existing)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment))


def add_utm_parameters_to_markdown(text: str, channel: str) -> str:
    return _MARKDOWN_LINK_RE.sub(
        lambda match: match.group(1) + add_utm_parameters(match.group(2), channel) + match.group(3),
        text,
    )
