"""Download post media right away (Instagram CDN URLs expire) into the run's
key-value store and return stable keys/URLs (spec §5.2, analyze_account)."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Protocol

import httpx

from src.models import Post
from src.retry import PermanentError, with_retries

log = logging.getLogger(__name__)

MAX_VIDEO_BYTES = 150 * 1024 * 1024
MAX_IMAGE_BYTES = 25 * 1024 * 1024
_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
    "video/mp4": "mp4",
}
_UNSAFE = re.compile(r"[^a-zA-Z0-9!\-_.'()]")


class MediaStore(Protocol):
    async def set_value(self, key: str, value: bytes, content_type: str) -> None: ...
    async def public_url(self, key: str) -> str: ...


def media_key(username: str, shortcode: str, slide: int, kind: str, ext: str) -> str:
    return _UNSAFE.sub("_", f"media__{username}__{shortcode}__{slide:02d}_{kind}.{ext}")[:250]


async def _fetch(client: httpx.AsyncClient, url: str, limit: int) -> tuple[bytes, str]:
    async with client.stream("GET", url) as resp:
        if resp.status_code in (403, 404, 410):
            raise PermanentError(f"HTTP {resp.status_code}")
        resp.raise_for_status()
        ctype = resp.headers.get("content-type", "application/octet-stream").split(";")[0]
        chunks: list[bytes] = []
        size = 0
        async for chunk in resp.aiter_bytes():
            size += len(chunk)
            if size > limit:
                raise PermanentError(f"larger than {limit // 1_048_576} MB")
            chunks.append(chunk)
        return b"".join(chunks), ctype


async def download_post_media(
    posts: list[Post],
    username: str,
    store: MediaStore,
    concurrency: int = 4,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Fills post.media_keys. Returns ({key: public_url}, [errors])."""
    urls: dict[str, str] = {}
    errors: list[str] = []
    sem = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(timeout=60, follow_redirects=True, transport=transport) as client:

        async def one(post: Post, idx: int) -> None:
            ref = post.media[idx]
            limit = MAX_VIDEO_BYTES if ref.kind == "video" else MAX_IMAGE_BYTES
            async with sem:
                try:
                    data, ctype = await with_retries(
                        lambda: _fetch(client, ref.url, limit),
                        what=f"media {post.shortcode}#{idx}",
                        base_delay_s=1.0,
                    )
                except Exception as exc:  # noqa: BLE001 - one bad file never fails the run
                    errors.append(f"{post.shortcode}#{idx}: {exc}")
                    return
                ext = _EXT.get(ctype, "mp4" if ref.kind == "video" else "jpg")
                key = media_key(username, post.shortcode, ref.slide_index, ref.kind, ext)
                await store.set_value(key, data, ctype)
                urls[key] = await store.public_url(key)

        await asyncio.gather(*(one(p, i) for p in posts for i in range(len(p.media))))

    for post in posts:
        prefix = media_key(username, post.shortcode, 0, "x", "x").split("__00_")[0]
        post.media_keys = sorted(k for k in urls if k.startswith(prefix + "__"))
    return urls, errors
