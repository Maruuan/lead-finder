import httpx
import pytest

from src.website_contacts import UA, scan_website

pytestmark = pytest.mark.asyncio

PAGES = {
    "https://ok.ae/": (200, "text/html", '<a href="mailto:Sales@OK.ae?subject=hi">Mail</a> <a href="tel:+97143334444">call</a>'),
    "https://ok.ae/robots.txt": (404, "text/plain", ""),
    "https://wa.example/": (200, "text/html", '<a href="https://wa.me/971501234567">WhatsApp</a> footer info@wa.example'),
    "https://wa.example/robots.txt": (200, "text/plain", "User-agent: *\nAllow: /"),
    "https://blocked.example/": (200, "text/html", "x@blocked.example"),
    "https://blocked.example/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /"),
    "https://pdf.example/": (200, "application/pdf", "a@pdf.example"),
    "https://pdf.example/robots.txt": (404, "text/plain", ""),
}


def _client(seen: list[str]) -> httpx.AsyncClient:
    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        assert req.headers["user-agent"] == UA
        status, ct, body = PAGES.get(str(req.url), (404, "text/plain", ""))
        return httpx.Response(status, headers={"content-type": ct}, text=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"User-Agent": UA})


async def test_mailto_and_tel() -> None:
    async with _client([]) as c:
        r = await scan_website("ok.ae/", c)
    assert r.email == "sales@ok.ae" and r.phone == "+97143334444"
    assert r.sources == ["email:website", "phone:website"]


async def test_whatsapp_link_and_plain_email() -> None:
    async with _client([]) as c:
        r = await scan_website("https://wa.example/", c)
    assert r.email == "info@wa.example" and r.phone == "+971501234567"


async def test_robots_disallow_is_respected() -> None:
    seen: list[str] = []
    async with _client(seen) as c:
        r = await scan_website("https://blocked.example/", c)
    assert r.email is None and seen == ["https://blocked.example/robots.txt"]


async def test_non_html_and_social_hosts_skipped() -> None:
    seen: list[str] = []
    async with _client(seen) as c:
        assert (await scan_website("https://pdf.example/", c)).email is None
        assert (await scan_website("https://www.instagram.com/acme", c)).email is None
        assert (await scan_website("https://linktr.ee.instagram.com/x", c)).email is None
    assert not any("instagram" in u for u in seen)
