"""Map raw items of the official Apify Instagram actors to our normalized models.

Field names verified against each actor's published dataset schema (builds of 2026-11-27):
apify/instagram-profile-scraper, -post-scraper, -reel-scraper, -search-scraper, -hashtag-scraper.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from src.models import MediaRef, Post, PostType, Profile

_USERNAME_RE = re.compile(r"^[a-z0-9._]{1,30}$")
_URL_USER_RE = re.compile(r"instagram\.com/([A-Za-z0-9._]{1,30})/?(?:[?#].*)?$", re.I)
_RESERVED = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "about", "legal", "direct", "developer"}


def normalize_username(raw: str) -> str | None:
    """'@Foo', 'foo', 'https://instagram.com/foo/' -> 'foo'. None if not a valid profile handle."""
    s = raw.strip()
    m = _URL_USER_RE.search(s)
    if m:
        s = m.group(1)
    s = s.lstrip("@").lower()
    if s in _RESERVED or not _USERNAME_RE.match(s):
        return None
    return s


def _int(v: Any) -> int | None:
    """Counts: negative (e.g. -1 'hidden'), missing or non-numeric -> None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v) if v >= 0 else None
    return None


def _str(v: Any) -> str | None:
    return v if isinstance(v, str) and v.strip() else None


def _ts(v: Any) -> datetime | None:
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(v, (int, float)) and v > 0:
        return datetime.fromtimestamp(v, UTC)
    return None


def post_type(raw: dict[str, Any]) -> PostType:
    t = str(raw.get("type") or "").lower()
    product = str(raw.get("productType") or "").lower()
    if t in ("sidecar", "carousel") or (raw.get("childPosts") and t != "video"):
        return "carousel"
    if t == "video" or raw.get("videoUrl"):
        return "reel" if product == "clips" else "video"
    return "image"


def _media(raw: dict[str, Any], ptype: PostType) -> list[MediaRef]:
    refs: list[MediaRef] = []
    if ptype == "carousel":
        children = raw.get("childPosts") or []
        if children:
            for c in children:
                if isinstance(c, dict):
                    if _str(c.get("videoUrl")):
                        refs.append(MediaRef("video", c["videoUrl"], len(refs)))
                    elif _str(c.get("displayUrl")):
                        refs.append(MediaRef("image", c["displayUrl"], len(refs)))
        else:
            for u in raw.get("images") or []:
                if _str(u):
                    refs.append(MediaRef("image", u, len(refs)))
    elif ptype in ("reel", "video"):
        if _str(raw.get("videoUrl")):
            refs.append(MediaRef("video", raw["videoUrl"], 0))
        if _str(raw.get("displayUrl")):  # cover frame
            refs.append(MediaRef("image", raw["displayUrl"], len(refs)))
    elif _str(raw.get("displayUrl")):
        refs.append(MediaRef("image", raw["displayUrl"], 0))
    return refs


def to_post(raw: dict[str, Any]) -> Post | None:
    pid = raw.get("id") or raw.get("pk")
    if not pid or raw.get("error"):
        return None
    ptype = post_type(raw)
    views = None
    if ptype in ("reel", "video"):
        # videoViewCount is deprecated by Instagram (may be null/stale) -> prefer play counts.
        views = next(
            (v for v in (_int(raw.get(k)) for k in ("videoPlayCount", "igPlayCount", "videoViewCount")) if v is not None),
            None,
        )
    owner = _str(raw.get("ownerUsername"))
    return Post(
        id=str(pid),
        shortcode=_str(raw.get("shortCode")),
        type=ptype,
        caption=_str(raw.get("caption")),
        timestamp=_ts(raw.get("timestamp")),
        likes=_int(raw.get("likesCount")),
        comments=_int(raw.get("commentsCount")),
        views=views,
        owner_username=owner.lower() if owner else None,
        location_name=_str(raw.get("locationName")),
        is_pinned=bool(raw.get("isPinned")),
        url=_str(raw.get("url")),
        media=_media(raw, ptype),
    )


def to_profile(raw: dict[str, Any]) -> Profile | None:
    if raw.get("error"):
        return None
    username = normalize_username(str(raw.get("username") or ""))
    if not username:
        return None
    ext: list[str] = []
    if _str(raw.get("externalUrl")):
        ext.append(raw["externalUrl"])
    for e in raw.get("externalUrls") or []:
        u = _str(e.get("url") if isinstance(e, dict) else e)
        if u and u not in ext:
            ext.append(u)
    related = []
    for r in raw.get("relatedProfiles") or []:
        u = normalize_username(str(r.get("username") or "")) if isinstance(r, dict) else None
        if u:
            related.append(u)
    latest = raw.get("latestPosts")
    addr = raw.get("businessAddress")
    return Profile(
        username=username,
        ig_id=str(raw["id"]) if raw.get("id") else None,
        full_name=_str(raw.get("fullName")),
        bio=_str(raw.get("biography")),
        followers=_int(raw.get("followersCount")),
        following=_int(raw.get("followsCount")),
        posts_count=_int(raw.get("postsCount")),
        is_business=raw.get("isBusinessAccount") if isinstance(raw.get("isBusinessAccount"), bool) else None,
        is_private=raw.get("private") if isinstance(raw.get("private"), bool) else None,
        is_verified=raw.get("verified") if isinstance(raw.get("verified"), bool) else None,
        category=_str(raw.get("businessCategoryName")),
        external_urls=ext,
        business_address={k: str(v) for k, v in addr.items() if v} if isinstance(addr, dict) else None,
        related_usernames=related,
        latest_posts=[p for p in (to_post(x) for x in latest if isinstance(x, dict)) if p] if isinstance(latest, list) else None,
        profile_pic_url=_str(raw.get("profilePicUrlHD")) or _str(raw.get("profilePicUrl")),
    )
