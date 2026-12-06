"""Read a clinic's own website: a few pages, polite and safe.

Safety: website URLs come from imported data, so every request (and every redirect hop) must
resolve to a PUBLIC IP — never localhost / private / link-local (that would reach the database,
Redis or worker-api inside Docker). robots.txt is honoured; size and time are capped.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (compatible; MenesLab-research/0.1)"
MAX_BYTES = 1_000_000
MAX_TEXT = 6000
PAGE_HINTS = ("about", "services", "service", "contact", "team", "doctors", "doctor", "clinic", "branches",
              "من-نحن", "خدمات", "اتصل", "الأطباء", "فروع")
SOCIAL = {"instagram.com": "instagram", "facebook.com": "facebook", "fb.com": "facebook", "linkedin.com": "linkedin",
          "tiktok.com": "tiktok", "youtube.com": "youtube", "x.com": "x", "twitter.com": "x", "wa.me": "whatsapp"}
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}")
_TEL = re.compile(r"tel:([+\d][\d\s().-]{6,20})")


class UnsafeURL(Exception):
    pass


def assert_public(url: str, resolver: object = socket.getaddrinfo) -> None:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise UnsafeURL(f"not an http(s) URL: {url}")
    try:
        infos = resolver(p.hostname, p.port or (443 if p.scheme == "https" else 80))  # type: ignore[operator]
    except socket.gaierror as e:
        raise UnsafeURL(f"cannot resolve {p.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise UnsafeURL(f"{p.hostname} resolves to a non-public address ({ip})")


class _Extract(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[str] = []
        self.title = ""
        self.description = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "a" and a.get("href"):
            self.links.append(str(a["href"]))
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.description = (a.get("content") or "").strip()

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "svg") and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data.strip()
        elif not self._skip and data.strip():
            self.text.append(data.strip())


@dataclass
class Page:
    url: str
    title: str
    description: str
    text: str


@dataclass
class SiteResult:
    pages: list[Page] = field(default_factory=list)
    socials: dict[str, str] = field(default_factory=dict)  # platform -> url
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    https: bool = False


class SiteReader:
    def __init__(self, http: httpx.Client | None = None, resolver: object = socket.getaddrinfo, max_pages: int = 4) -> None:
        self.http = http or httpx.Client(headers={"User-Agent": UA})
        self.resolver = resolver
        self.max_pages = max_pages
        self._robots: dict[str, RobotFileParser | None] = {}

    def _get(self, url: str) -> httpx.Response | None:
        """GET with manual redirects so every hop is re-checked."""
        for _ in range(4):
            assert_public(url, self.resolver)
            r = self.http.get(url, timeout=10, follow_redirects=False)
            if r.is_redirect and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            return r
        return None

    def _allowed(self, url: str) -> bool:
        root = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        if root not in self._robots:
            rp: RobotFileParser | None = None
            try:
                r = self._get(root + "/robots.txt")
                if r is not None and r.status_code < 400:
                    rp = RobotFileParser()
                    rp.parse(r.text.splitlines())
            except (httpx.HTTPError, UnsafeURL):
                rp = None
            self._robots[root] = rp
        rp = self._robots[root]
        return rp is None or rp.can_fetch(UA, url)

    def read(self, website: str) -> SiteResult:
        out = SiteResult()
        start = website.strip() if "://" in website else f"https://{website.strip()}"
        if not urlparse(start).path:
            start += "/"
        queue, seen = [start], set()
        while queue and len(out.pages) < self.max_pages:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            try:
                if not self._allowed(url):
                    out.errors.append(f"robots.txt disallows {url}")
                    continue
                r = self._get(url)
            except UnsafeURL as e:
                out.errors.append(str(e))
                break
            except httpx.HTTPError as e:
                out.errors.append(f"{url}: {type(e).__name__}")
                if not out.pages and url.startswith("https://"):
                    queue.insert(0, "http://" + url[len("https://"):])  # some clinic sites still lack TLS
                continue
            if r is None or r.status_code >= 400 or "html" not in r.headers.get("content-type", "text/html"):
                continue
            final = str(r.url)
            out.https = out.https or final.startswith("https://")
            body = r.content[:MAX_BYTES].decode(r.encoding or "utf-8", errors="replace")
            ex = _Extract()
            ex.feed(body)
            text = " ".join(ex.text)
            out.pages.append(Page(final, ex.title[:200], ex.description[:300], text[:MAX_TEXT]))
            for raw_email in _EMAIL.findall(body):
                em = raw_email.lower()
                if em not in out.emails and not em.endswith((".png", ".jpg", ".webp", "example.com", "sentry.io")):
                    out.emails.append(em)
            for t in _TEL.findall(body):
                t = re.sub(r"[^\d+]", "", t)
                if t not in out.phones:
                    out.phones.append(t)
            host = (urlparse(final).hostname or "").removeprefix("www.")
            for href in ex.links:
                absu = urljoin(final, href)
                h = (urlparse(absu).hostname or "").removeprefix("www.")
                for dom, platform in SOCIAL.items():
                    if (h == dom or h.endswith("." + dom)) and platform not in out.socials:
                        out.socials[platform] = absu.split("?")[0]
                if h == host and len(out.pages) == 1 and any(k in absu.lower() for k in PAGE_HINTS):
                    queue.append(absu.split("#")[0])
        return out
