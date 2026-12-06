"""Download post media right away (Instagram CDN URLs expire) into the run's key-value store."""

from __future__ import annotations

import asyncio
import logging
import re

import httpx
from apify import Actor

from src.models import Post

log = logging.getLogger(__name__)
MAX_BYTES = 200 * 1024 * 1024  # skip absurdly large files
_CT_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic", "video/mp4": "mp4"}


def media_key(post_id: str, index: int, ext: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", post_id)[:80]
    return f"m-{safe}-{index}.{ext}"


async def download_post_media(posts: list[Post], client: httpx.AsyncClient, concurrency: int = 4) -> tuple[dict[str, list[str]], list[str]]:
    """Returns ({post_id: [kv keys in slide order]}, errors)."""
    kv = await Actor.open_key_value_store()
    sem = asyncio.Semaphore(concurrency)
    keys: dict[str, list[str]] = {p.id: [] for p in posts}
    errors: list[str] = []

    async def one(post: Post, idx: int, url: str) -> tuple[str, int, str | None]:
        async with sem:
            for attempt in range(3):
                try:
                    r = await client.get(url, timeout=60, follow_redirects=True)
                    r.raise_for_status()
                    if len(r.content) > MAX_BYTES:
                        raise ValueError("file too large")
                    ct = r.headers.get("content-type", "").split(";")[0].strip().lower()
                    ext = _CT_EXT.get(ct, "mp4" if ct.startswith("video/") else "jpg")
                    key = media_key(post.id, idx, ext)
                    await kv.set_value(key, r.content, content_type=ct or "application/octet-stream")
                    return post.id, idx, key
                except (httpx.HTTPError, ValueError) as e:
                    if attempt == 2:
                        errors.append(f"media {post.id}#{idx}: {type(e).__name__}: {e}")
                    else:
                        await asyncio.sleep(1.5 * 2**attempt)
            return post.id, idx, None

    tasks = [one(p, m.index, m.url) for p in posts for m in p.media]
    results = await asyncio.gather(*tasks)
    for pid, idx, key in sorted(results, key=lambda t: (t[0], t[1])):
        if key:
            keys[pid].append(key)
    return keys, errors
