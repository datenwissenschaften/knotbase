"""SSRF checks for crawler requests and lightweight server-side URL fetches.

The starting URL, Crawl4AI browser requests, crawl results, and redirects followed by
``safe_requests`` are validated against private and internal addresses.
"""
from __future__ import annotations

import ipaddress
import socket
from typing import List, Optional
from urllib.parse import urljoin, urlparse

import requests

_METADATA_HOSTS = frozenset(["169.254.169.254", "metadata.google.internal", "metadata"])
_BLOCKED_HOSTNAME_SUFFIXES = (".local", ".internal")

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True  # Not a parseable IP — fail closed.
    return bool(
        ip.is_loopback or ip.is_private or ip.is_link_local or
        ip.is_reserved or ip.is_multicast or ip.is_unspecified
    )


def _resolve_ips(hostname: str) -> List[str]:
    try:
        infos = socket.getaddrinfo(hostname, None)
        return list({info[4][0] for info in infos})
    except (socket.gaierror, UnicodeError, OSError):
        return []


def is_url_safe_to_fetch(url: str) -> bool:
    """True only for public http(s) hosts. Blocks localhost, loopback/private/link-local
    ranges, cloud metadata endpoints, and .local/.internal names — resolving hostnames so a
    domain that merely points at an internal address is caught too."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname or hostname == "localhost" or hostname in _METADATA_HOSTS:
        return False
    if hostname.endswith(_BLOCKED_HOSTNAME_SUFFIXES):
        return False
    try:
        return not _is_blocked_ip(str(ipaddress.ip_address(hostname)))
    except ValueError:
        pass  # Not a literal IP — resolve it below.
    ips = _resolve_ips(hostname)
    if not ips:
        return False  # Unresolvable — fail closed rather than let the request hang/error out.
    return not any(_is_blocked_ip(ip) for ip in ips)


def safe_requests(method: str, url: str, timeout: int, max_redirects: int = 5,
                   headers: Optional[dict] = None):
    """Fetch a URL while validating each redirect target."""
    fn = requests.head if method == "head" else requests.get
    current = url
    for _ in range(max_redirects):
        if not is_url_safe_to_fetch(current):
            return None
        resp = fn(current, timeout=timeout, allow_redirects=False, headers=headers or DEFAULT_HEADERS)
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
            current = urljoin(current, resp.headers["Location"])
            continue
        return resp
    return None
