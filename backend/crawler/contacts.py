"""Extract contact details that visual-only controls omit from Markdown."""

from __future__ import annotations

import re
from html import unescape as unescape_html
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlparse


_WHATSAPP_SEND_HOSTS = {"whatsapp.com", "api.whatsapp.com", "web.whatsapp.com"}
_WHATSAPP_SHORT_HOSTS = {"wa.me", "www.wa.me"}
_WHATSAPP_NUMBER_PROPERTY_RE = re.compile(
    r'''["'](?:waNumber|whatsappNumber)["']\s*:\s*["']([^"']+)["']''',
    re.IGNORECASE,
)


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        href = next((value for name, value in attrs if name.lower() == "href"), None)
        if href:
            self.hrefs.append(href.strip())


def _phone_number(value: str | None) -> str | None:
    if not value:
        return None
    value = unquote(value).strip()
    if not re.fullmatch(r"\+?[\d\s().-]{7,30}", value):
        return None
    digits = "".join(re.findall(r"\d", value))
    return digits if 7 <= len(digits) <= 15 else None


def extract_whatsapp_contacts(html: str) -> list[tuple[str, str]]:
    """Return unique ``(phone digits, link)`` pairs from WhatsApp page data."""
    if not isinstance(html, str) or not html:
        return []

    parser = _LinkParser()
    parser.feed(html)
    contacts: list[tuple[str, str]] = []
    seen_numbers: set[str] = set()

    for href in parser.hrefs:
        parsed = urlparse(href)
        host = (parsed.hostname or "").lower().rstrip(".")
        path = parsed.path.rstrip("/").lower()
        if parsed.scheme in {"http", "https"} and host in _WHATSAPP_SHORT_HOSTS:
            query_phone = parse_qs(parsed.query).get("phone", [None])[0]
            path_phone = parsed.path.strip("/").split("/", 1)[0]
            number = _phone_number(query_phone) or _phone_number(path_phone)
        elif parsed.scheme in {"http", "https"} and host in _WHATSAPP_SEND_HOSTS and path.endswith("/send"):
            number = _phone_number(parse_qs(parsed.query).get("phone", [None])[0])
        elif parsed.scheme.lower() == "whatsapp" and parsed.netloc.lower() == "send":
            number = _phone_number(parse_qs(parsed.query).get("phone", [None])[0])
        else:
            continue

        if not number or number in seen_numbers:
            continue
        seen_numbers.add(number)
        contacts.append((number, f"https://wa.me/{number}"))

    # Client-rendered buttons may keep the number in serialized component props
    # instead of an href. Next.js, for example, escapes those JSON quotes in a
    # script string, so normalize both HTML entities and escaped quotes first.
    page_data = unescape_html(html).replace(r'\"', '"')
    for match in _WHATSAPP_NUMBER_PROPERTY_RE.finditer(page_data):
        number = _phone_number(match.group(1))
        if not number or number in seen_numbers:
            continue
        seen_numbers.add(number)
        contacts.append((number, f"https://wa.me/{number}"))

    return contacts


def append_whatsapp_contacts(markdown: str, html: str) -> str:
    """Add icon-only WhatsApp contacts that are absent from page Markdown."""
    lines = [
        f"WhatsApp: [+{number}]({link})"
        for number, link in extract_whatsapp_contacts(html)
        if f"+{number}" not in markdown
    ]
    if not lines:
        return markdown
    contact_block = "\n".join(lines)
    return f"{markdown.rstrip()}\n\n{contact_block}" if markdown.strip() else contact_block
