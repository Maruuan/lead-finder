"""Map raw items from the official Apify Instagram actors to Profile / Post.

Field names verified against each actor's published dataset schema on
2026-11-30 (see actor/docs/upstream-schemas.md).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from src.models import MediaRef, Post, PostType, Profile, normalize_username

_HASHTAG = re.compile(r"#(\w+)", re.UNICODE)


def count(value: Any) -> int | None:
    """Counts from Apify: hidden likes arrive as -1 (spec: hidden → null, not 0)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def post_type(raw: dict[str, Any]) -> PostType:
    t = str(raw.get("type") or "").lower()
    product = str(raw.get("productType") or "").lower()
    if t in ("sidecar", "carousel") or raw.get("childPosts"):
        return "carousel"
    if t == "video" or raw.get("videoUrl"):
        return "reel" if product in ("clips", "reels") else "video"
    return "image"


def _media(raw: dict[str, Any], ptype: PostType) -> list[MediaRef]:
    refs: list[MediaRef] = []
    if ptype == "carousel":
        children = raw.get("childPosts") or []
        if children:
            for i, child in enumerate(children):
                if child.get("videoUrl"):
                    refs.append(MediaRef(child["videoUrl"], "video", i))
                elif child.get("displayUrl"):
                    refs.append(MediaRef(child["displayUrl"], "image", i))
        else:
            for i, url in enumerate(raw.get("images") or []):
                refs.append(MediaRef(url, "image", i))
    elif ptype in ("reel", "video"):
        if raw.get("videoUrl"):
            refs.append(MediaRef(raw["videoUrl"], "video", 0))
        if raw.get("displayUrl"):  # cover frame, useful as a thumbnail
            refs.append(MediaRef(raw["displayUrl"], "image", 0))
    elif raw.get("displayUrl"):
        refs.append(MediaRef(raw["displayUrl"], "image", 0))
    return refs


def to_post(raw: dict[str, Any]) -> Post | None:
    shortcode = raw.get("shortCode") or raw.get("shortcode")
    pid = raw.get("id") or raw.get("pk")
    if not shortcode or not pid:
        return None
    ptype = post_type(raw)
    caption = raw.get("caption")
    tags = raw.get("hashtags") or (_HASHTAG.findall(caption) if caption else [])
    views = count(raw.get("videoPlayCount"))
    if views is None:
        views = count(raw.get("videoViewCount"))
    if views is None:
        views = count(raw.get("igPlayCount"))
    owner = raw.get("ownerUsername")
    return Post(
        id=str(pid),
        shortcode=str(shortcode),
        type=ptype,
        caption=caption,
        timestamp=parse_ts(raw.get("timestamp")),
        likes=count(raw.get("likesCount")),
        comments=count(raw.get("commentsCount")),
        views=views if ptype in ("reel", "video") else None,
        owner_username=normalize_username(owner) if owner else None,
        location_name=raw.get("locationName"),
        hashtags=[str(t).lower() for t in tags],
        duration_s=float(raw["videoDuration"]) if raw.get("videoDuration") else None,
        is_pinned=bool(raw.get("isPinned")),
        media=_media(raw, ptype),
    )


def to_profile(raw: dict[str, Any]) -> Profile | None:
    username = raw.get("username")
    if not username:
        return None
    related = []
    for r in raw.get("relatedProfiles") or []:
        u = r.get("username") if isinstance(r, dict) else r
        if u:
            related.append(normalize_username(str(u)))
    posts = [p for p in (to_post(x) for x in raw.get("latestPosts") or []) if p]
    address = raw.get("businessAddress")
    if isinstance(address, dict):
        address = ", ".join(str(v) for v in address.values() if v) or None
    links = [
        str(x.get("url"))
        for x in raw.get("externalUrls") or []
        if isinstance(x, dict) and x.get("url")
    ]
    return Profile(
        username=normalize_username(str(username)),
        ig_id=str(raw["id"]) if raw.get("id") else None,
        full_name=raw.get("fullName") or raw.get("name"),
        bio=raw.get("biography"),
        followers=count(raw.get("followersCount")),
        following=count(raw.get("followsCount")),
        posts_count=count(raw.get("postsCount")),
        is_business=raw.get("isBusinessAccount"),
        is_private=bool(raw.get("private")),
        is_verified=raw.get("verified"),
        category=raw.get("businessCategoryName"),
        external_url=raw.get("externalUrl") or raw.get("website"),
        external_urls=links,
        business_address=address if isinstance(address, str) else None,
        phone=raw.get("phone"),
        related_usernames=related,
        latest_posts=posts,
        profile_pic_url=raw.get("profilePicUrlHD") or raw.get("profilePicUrl"),
        error=raw.get("error") or raw.get("errorDescription"),
    )
