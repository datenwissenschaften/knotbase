import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from backend.crawler.ssrf import safe_requests

MAX_ASSISTANT_NAME_LENGTH = 80


class _TitleParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self._in_title = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs):
        if tag.lower() == "title":
            self._in_title = True

    def handle_endtag(self, tag: str):
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str):
        if self._in_title:
            self.parts.append(data)


def extract_page_title(html: str) -> str:
    parser = _TitleParser()
    try:
        parser.feed(html[:1_000_000])
    except Exception:
        return ""
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def _hostname_fallback(url: str) -> str:
    hostname = urlparse(url).hostname or ""
    if hostname.lower().startswith("www."):
        hostname = hostname[4:]
    return hostname[:MAX_ASSISTANT_NAME_LENGTH].strip()


def derive_website_title(url: str) -> str:
    fallback = _hostname_fallback(url)
    try:
        response = safe_requests("get", url, timeout=10)
        if response is not None and 200 <= response.status_code < 400:
            title = extract_page_title(response.text)
            if title:
                return title[:MAX_ASSISTANT_NAME_LENGTH].rstrip()
    except Exception:
        pass
    return fallback
