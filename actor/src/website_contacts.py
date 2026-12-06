"""Find an email/phone on the account's own website (one page, robots.txt respected).

Official Instagram scrapers only return what's in the bio, so this is how the actor gets
contact data "through the scraper" (DECISIONS D-12). Polite by design: one GET per site,
small size cap, short timeouts, identifies itself, honours robots.txt.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from src.detect import Contacts, find_emails, find_phones

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (compatible; ig-lead-finder/0.1; contact-discovery)"
MAX_BYTES = 600_000
# Link-in-bio hosts render contact buttons as mailto:/tel: links on the same page, so they work too.
SKIP_HOSTS = ("instagram.com", "facebook.com", "fb.me", "tiktok.com", "youtube.com", "youtu.be", "x.com", "twitter.com")
_MAILTO = re.compile(r"mailto:([^\"'?>\s]+)", re.I)
_TEL = re.compile(r"(?:tel:|wa\.me/|api\.whatsapp\.com/send\?phone=)\+?([\d\s().-]{7,20})", re.I)


async def _allowed(client: httpx.AsyncClient, url: str) -> bool:
    root = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    try:
        r = await client.get(urljoin(root, "/robots.txt"), timeout=5)
    except httpx.HTTPError:
        return True  # unreachable robots.txt = no restrictions (RFC 9309 §2.3.1.3)
    if r.status_code >= 400:
        return True
    rp = RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(UA, url)


async def scan_website(url: str, client: httpx.AsyncClient) -> Contacts:
    found = Contacts()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    if not host or any(host == h or host.endswith("." + h) for h in SKIP_HOSTS):
        return found
    try:
        if not await _allowed(client, url):
            log.info("robots.txt disallows %s", host)
            return found
        async with client.stream("GET", url, timeout=10, follow_redirects=True) as r:
            if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html"):
                return found
            body = b""
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    break
        html = body.decode(r.encoding or "utf-8", errors="replace")
    except (httpx.HTTPError, UnicodeError) as e:
        log.info("website scan failed for %s: %s", host, type(e).__name__)
        return found

    emails = [m.lower() for m in _MAILTO.findall(html)] + find_emails(html)
    emails = [e for e in emails if "@" in e and not e.endswith(("example.com", "sentry.io", "wixpress.com"))]
    if emails:
        found.email, found.sources = emails[0], ["email:website"]
    phones = [p for raw in _TEL.findall(html) for p in find_phones("+" + re.sub(r"[^\d]", "", raw))]
    if phones:
        found.phone = phones[0]
        found.sources.append("phone:website")
    return found


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers={"User-Agent": UA}, limits=httpx.Limits(max_connections=8))
