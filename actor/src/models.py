"""Normalized data types shared by every Source implementation.

Sources (official Apify actors today, in-house scrapers later) must return these types,
so the actor's input/output contract never depends on a particular scraper.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

PostType = Literal["image", "carousel", "reel", "video"]
LeadSource = Literal["relatedProfiles", "search", "hashtag", "input"]


@dataclass
class MediaRef:
    kind: Literal["image", "video"]
    url: str
    index: int


@dataclass
class Post:
    id: str
    shortcode: str | None
    type: PostType
    caption: str | None
    timestamp: datetime | None
    likes: int | None  # None = hidden/unknown, never 0
    comments: int | None
    views: int | None
    owner_username: str | None = None
    location_name: str | None = None
    is_pinned: bool = False
    url: str | None = None
    media: list[MediaRef] = field(default_factory=list)


@dataclass
class Profile:
    username: str
    ig_id: str | None = None
    full_name: str | None = None
    bio: str | None = None
    followers: int | None = None
    following: int | None = None
    posts_count: int | None = None
    is_business: bool | None = None
    is_private: bool | None = None
    is_verified: bool | None = None
    category: str | None = None
    external_urls: list[str] = field(default_factory=list)
    business_address: dict[str, str] | None = None
    related_usernames: list[str] = field(default_factory=list)
    latest_posts: list[Post] | None = None  # None = source didn't include posts
    profile_pic_url: str | None = None


@dataclass
class SourceError:
    step: str
    message: str
    username: str | None = None


@dataclass
class SourceResult[T]:
    items: list[T]
    cost_usd: float = 0.0
    errors: list[SourceError] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # requested but not returned (deleted/not found)
    truncated_by_budget: bool = False  # fewer items requested than wanted because the budget ran low
