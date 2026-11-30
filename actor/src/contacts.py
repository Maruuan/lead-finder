"""Contact info (DECISIONS D-12): the official IG actors return no email/phone,
so the actor reads them from the bio and, optionally, from the account's own
website (≤ 3 pages, robots.txt respected). Nothing here touches Instagram.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from html import unescape
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from src.detect import phones_in_text

EMAIL = re.compile(
    r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}(?![\w-])"
)
_MAILTO = re.compile(r"""href\s*=\s*["']mailto:([^"'?]+)""", re.I)
_TEL = re.compile(r"""href\s*=\s*["']tel:([^"']+)""", re.I)
_HREF = re.compile(r"""<a\b[^>]*href\s*=\s*["']([^"'#]+)["'][^>]*>(.*?)</a>""", re.I | re.S)
_TAGS = re.compile(r"<[^>]+>")
_ASSET_SUFFIX = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")
_PLACEHOLDER_DOMAINS = {"example.com", "domain.com", "email.com", "sentry.io", "wixpress.com"}
# Link-in-bio services: their pages are not the business's own site.
_SKIP_HOSTS = ("instagram.com", "facebook.com", "wa.me", "whatsapp.com", "tiktok.com", "t.me")

USER_AGENT = "Mozilla/5.0 (compatible; ig-lead-finder/1.0; contact-page lookup)"
MAX_PAGES = 3
MAX_BYTES = 1_500_000


@dataclass
class Contacts:
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def email(self) -> str | None:
        return self.emails[0] if self.emails else None

    @property
    def phone(self) -> str | None:
        return self.phones[0] if self.phones else None

    def add_email(self, value: str, where: str) -> None:
        v = value.strip().strip(".").lower()
        domain = v.rsplit("@", 1)[-1]
        if v.endswith(_ASSET_SUFFIX) or domain in _PLACEHOLDER_DOMAINS or v in self.emails:
            return
        self.emails.append(v)
        self.reasons.append(f"contact.email:{where}")

    def add_phone(self, value: str, where: str) -> None:
        v = re.sub(r"[^\d+]", "", value)
        if len(re.sub(r"\D", "", v)) < 7 or v in self.phones:
            return
        self.phones.append(v)
        self.reasons.append(f"contact.phone:{where}")


def from_text(text: str | None, where: str, into: Contacts) -> None:
    if not text:
        return
    for m in EMAIL.findall(text):
        into.add_email(m, where)
    for p in phones_in_text(text):
        into.add_phone(p, where)


def from_html(html: str, where: str, into: Contacts) -> None:
    for m in _MAILTO.findall(html):
        into.add_email(unescape(m), where)
    for m in _TEL.findall(html):
        into.add_phone(unescape(m), where)
    visible = unescape(_TAGS.sub(" ", html))
    for m in EMAIL.findall(visible):
        into.add_email(m, where)


def contact_page_links(html: str, base_url: str) -> list[str]:
    """Same-site links whose URL or text mentions contact/about, best first."""
    base_host = urlparse(base_url).hostname
    scored: list[tuple[int, str]] = []
    for href, text in _HREF.findall(html):
        url = urljoin(base_url, href.strip())
        if urlparse(url).hostname != base_host or url.rstrip("/") == base_url.rstrip("/"):
            continue
        hay = (href + " " + _TAGS.sub("", text)).lower()
        if any(k in hay for k in ("contact", "kontakt", "contacto", "contato", "اتصل")):
            scored.append((0, url))
        elif any(k in hay for k in ("about", "impressum", "imprint")):
            scored.append((1, url))
    seen: dict[str, None] = {}
    for _, url in sorted(scored):
        seen.setdefault(url, None)
    return list(seen)


async def _allowed(client: httpx.AsyncClient, url: str) -> bool:
    parts = urlparse(url)
    robots = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        resp = await client.get(robots)
    except httpx.HTTPError:
        return True  # unreachable robots.txt: no restriction published
    if resp.status_code >= 400:
        return True
    rp = RobotFileParser()
    rp.parse(resp.text.splitlines())
    return rp.can_fetch(USER_AGENT, url)


async def _get(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        resp = await client.get(url)
    except httpx.HTTPError:
        return None
    ctype = resp.headers.get("content-type", "")
    if resp.status_code != 200 or "html" not in ctype:
        return None
    return resp.text[:MAX_BYTES]


async def from_website(url: str, into: Contacts, timeout_s: float = 10.0) -> int:
    """Fetch homepage + up to 2 contact/about pages. Returns pages fetched."""
    host = (urlparse(url if "://" in url else f"https://{url}").hostname or "").lower()
    if not host or any(host == h or host.endswith("." + h) for h in _SKIP_HOSTS):
        return 0
    start = url if "://" in url else f"https://{url}"
    fetched = 0
    async with httpx.AsyncClient(
        timeout=timeout_s, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        if not await _allowed(client, start):
            into.reasons.append("contact.website:robots_disallowed")
            return 0
        html = await _get(client, start)
        if html is None:
            return 0
        fetched = 1
        from_html(html, "website", into)
        for link in contact_page_links(html, start)[: MAX_PAGES - 1]:
            if into.emails and into.phones:
                break
            if not await _allowed(client, link):
                continue
            page = await _get(client, link)
            fetched += 1
            if page:
                from_html(page, "website", into)
            await asyncio.sleep(0.5)  # be polite
    return fetched
