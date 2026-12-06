"""Upsert actor items (schemaVersion 1.x) into Postgres and pull media into /data/media."""

from __future__ import annotations

import hashlib
import logging
import mimetypes
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Account, MediaAsset, Post
from app.scraper.client import ApifyError, ScraperClient

log = logging.getLogger(__name__)
SUPPORTED_SCHEMA_MAJOR = "1"
_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/heic": ".heic", "video/mp4": ".mp4"}


class UnsupportedSchema(Exception):
    pass


@dataclass
class MediaStats:
    files: int = 0
    bytes: int = 0
    skipped_cached: int = 0
    errors: list[str] = field(default_factory=list)


def _ts(v: Any) -> datetime | None:
    if not isinstance(v, str):
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def check_schema(item: dict[str, Any]) -> None:
    v = str(item.get("schemaVersion") or "")
    if v.split(".")[0] != SUPPORTED_SCHEMA_MAJOR:
        raise UnsupportedSchema(f"actor output schemaVersion {v!r} not supported (expected {SUPPORTED_SCHEMA_MAJOR}.x)")


def upsert_account(s: Session, item: dict[str, Any], *, seed: bool, full: bool) -> Account:
    check_schema(item)
    username = str(item["username"]).lower()
    acc = s.execute(select(Account).where(Account.username == username)).scalar_one_or_none()
    if acc is None:
        acc = Account(username=username, is_seed=seed, match_reasons=[])
        s.add(acc)
    acc.ig_id = item.get("igId") or acc.ig_id
    acc.full_name, acc.bio, acc.category = item.get("fullName"), item.get("bio"), item.get("category")
    acc.external_url = item.get("externalUrl")
    acc.followers, acc.following, acc.posts_count = item.get("followers"), item.get("following"), item.get("postsCount")
    acc.is_business, acc.is_verified, acc.is_private = item.get("isBusiness"), item.get("isVerified"), False
    # Never erase contact info we already had just because this scrape didn't find it.
    acc.email = item.get("email") or acc.email
    acc.phone = item.get("phone") or acc.phone
    acc.detected_region = item.get("detectedRegion") or acc.detected_region
    acc.detected_language = item.get("detectedLanguage") or acc.detected_language
    acc.match_reasons = list(item.get("matchReasons") or [])
    acc.is_seed = acc.is_seed or seed
    acc.raw = {k: v for k, v in item.items() if k != "posts"}
    now = datetime.now(UTC)
    if full:
        acc.last_scraped_at = now
    acc.last_enriched_at = now
    s.flush()
    return acc


def upsert_posts(s: Session, acc: Account, posts: list[dict[str, Any]], *, light: bool) -> dict[str, Post]:
    ids = [str(p["id"]) for p in posts if p.get("id")]
    existing = {p.ig_post_id: p for p in s.execute(select(Post).where(Post.ig_post_id.in_(ids))).scalars()}
    out: dict[str, Post] = {}
    for p in posts:
        pid = str(p.get("id") or "")
        if not pid:
            continue
        row = existing.get(pid)
        if row is None:
            row = Post(ig_post_id=pid, account_id=acc.id, hashtags=[], mentions=[])
            s.add(row)
        row.account_id = acc.id
        row.shortcode, row.type, row.caption = p.get("shortcode"), p.get("type") or "image", p.get("caption")
        row.posted_at = _ts(p.get("timestamp"))
        row.likes, row.comments, row.views = p.get("likes"), p.get("comments"), p.get("views")  # None stays None
        row.location_name = p.get("locationName")
        row.is_light = light and (row.is_light if row.id else True)  # a full scrape upgrades a light post
        row.fetched_at = datetime.now(UTC)
        out[pid] = row
    s.flush()
    return out


def media_kind(post_type: str, key: str, index: int, content_type: str) -> str:
    is_video = content_type.startswith("video/") or key.endswith(".mp4")
    if is_video:
        return "video"
    if post_type in ("reel", "video") and index > 0:
        return "thumbnail"  # cover frame of a video
    return "image"


def _media_dir(account_id: int, post_id: int) -> Path:
    return Path(get_settings().media_root) / "accounts" / str(account_id) / "posts" / str(post_id)


def store_post_media(s: Session, client: ScraperClient, store_id: str, post: Post, keys: list[str], stats: MediaStats) -> None:
    for index, key in enumerate(keys):
        row = s.execute(
            select(MediaAsset).where(MediaAsset.post_id == post.id, MediaAsset.slide_index == index, MediaAsset.source_key == key)
        ).scalar_one_or_none()
        root = Path(get_settings().media_root)
        if row and row.local_path and row.status in ("downloaded", "processed") and (root / row.local_path).exists():
            stats.skipped_cached += 1
            continue
        try:
            body, ctype = client.kv_record(store_id, key)
        except ApifyError as e:
            stats.errors.append(f"{key}: {e}")
            continue
        ext = _EXT.get(ctype) or Path(key).suffix or mimetypes.guess_extension(ctype) or ".bin"
        d = _media_dir(post.account_id, post.id)
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{index}{ext}"
        path.write_bytes(body)
        if row is None:
            row = MediaAsset(post_id=post.id, slide_index=index, source_key=key)
            s.add(row)
        row.kind = media_kind(post.type, key, index, ctype)
        row.local_path = str(path.relative_to(root))
        row.sha256 = hashlib.sha256(body).hexdigest()
        row.bytes = len(body)
        row.status = "downloaded"
        stats.files += 1
        stats.bytes += len(body)
    s.flush()


def store_profile_pic(s: Session, acc: Account, url: str | None, http: httpx.Client) -> bool:
    """Instagram CDN URLs expire, so this runs right after the scrape. Best effort."""
    if not url:
        return False
    try:
        r = http.get(url, timeout=20, follow_redirects=True)
        r.raise_for_status()
    except httpx.HTTPError as e:
        log.info("profile pic download failed for %s: %s", acc.username, type(e).__name__)
        return False
    root = Path(get_settings().media_root)
    d = root / "accounts" / str(acc.id)
    d.mkdir(parents=True, exist_ok=True)
    path = d / "profile.jpg"
    path.write_bytes(r.content)
    asset = s.get(MediaAsset, acc.profile_pic_asset_id) if acc.profile_pic_asset_id else None
    if asset is None:
        asset = MediaAsset(post_id=None, kind="profile_pic", slide_index=0)
        s.add(asset)
    asset.local_path, asset.status = str(path.relative_to(root)), "downloaded"
    asset.sha256, asset.bytes = hashlib.sha256(r.content).hexdigest(), len(r.content)
    s.flush()
    acc.profile_pic_asset_id = asset.id
    return True
