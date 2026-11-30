"""The actor's public contract: input, normalized internal records, output items.

Everything a `Source` returns is normalized into `Profile` / `Post`, so any data
source (official Apify actors today, an in-house scraper later) can be swapped
without changing the input schema or the dataset output (spec §5.1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0"


class Mode(StrEnum):
    ANALYZE_ACCOUNT = "analyze_account"
    FIND_LEADS = "find_leads"
    ENRICH_LEADS = "enrich_leads"


def normalize_username(value: str) -> str:
    """'@Some.Brand ' / 'https://instagram.com/some.brand/' → 'some.brand'."""
    v = value.strip()
    for prefix in ("https://", "http://"):
        if v.lower().startswith(prefix):
            v = v[len(prefix) :]
    for host in ("www.instagram.com/", "m.instagram.com/", "instagram.com/"):
        if v.lower().startswith(host):
            v = v[len(host) :]
    v = v.split("?")[0].split("#")[0].strip("/").lstrip("@")
    return v.split("/")[0].lower()


class ActorInput(BaseModel):
    """Mirrors .actor/input_schema.json (camelCase on the wire)."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    mode: Mode
    seed_username: str | None = Field(None, alias="seedUsername")
    usernames: list[str] = Field(default_factory=list)
    exclude_usernames: list[str] = Field(default_factory=list, alias="excludeUsernames")
    region_keywords: list[str] = Field(default_factory=list, alias="regionKeywords")
    languages: list[str] = Field(default_factory=list)
    niche_keywords: list[str] = Field(default_factory=list, alias="nicheKeywords")
    hashtags: list[str] = Field(default_factory=list)
    business_only: bool = Field(True, alias="businessOnly")
    min_followers: int | None = Field(None, alias="minFollowers", ge=0)
    max_followers: int | None = Field(None, alias="maxFollowers", ge=0)
    active_within_days: int | None = Field(None, alias="activeWithinDays", ge=1)
    require_contact: bool = Field(False, alias="requireContact")
    max_posts_per_account: int = Field(30, alias="maxPostsPerAccount", ge=1, le=200)
    max_leads: int = Field(100, alias="maxLeads", ge=1, le=1000)
    related_depth: int = Field(1, alias="relatedDepth", ge=0, le=2)
    download_media: bool | None = Field(None, alias="downloadMedia")
    max_budget_usd: float = Field(5.0, alias="maxBudgetUsd", gt=0)
    fetch_websites: bool = Field(True, alias="fetchWebsites")

    @field_validator("usernames", "exclude_usernames")
    @classmethod
    def _norm_list(cls, v: list[str]) -> list[str]:
        return [u for u in dict.fromkeys(normalize_username(x) for x in v) if u]

    @field_validator("seed_username")
    @classmethod
    def _norm_seed(cls, v: str | None) -> str | None:
        return normalize_username(v) if v else None

    @field_validator("hashtags")
    @classmethod
    def _norm_tags(cls, v: list[str]) -> list[str]:
        return [t for t in dict.fromkeys(x.strip().lstrip("#").lower() for x in v) if t]

    @field_validator("languages")
    @classmethod
    def _norm_langs(cls, v: list[str]) -> list[str]:
        return [x.strip().lower()[:2] for x in v if x.strip()]

    @model_validator(mode="after")
    def _check_mode_requirements(self) -> ActorInput:
        no_seed = self.mode in (Mode.ANALYZE_ACCOUNT, Mode.FIND_LEADS) and not self.seed_username
        has_other = self.mode is Mode.FIND_LEADS and bool(self.niche_keywords or self.hashtags)
        if no_seed and not has_other:
            raise ValueError(f"mode {self.mode} needs seedUsername")
        if self.mode is Mode.ENRICH_LEADS and not self.usernames:
            raise ValueError("mode enrich_leads needs usernames")
        if (
            self.min_followers is not None
            and self.max_followers is not None
            and self.min_followers > self.max_followers
        ):
            raise ValueError("minFollowers must be ≤ maxFollowers")
        return self

    @property
    def should_download_media(self) -> bool:
        # Spec: true for analyze_account, false otherwise, unless set explicitly.
        if self.download_media is not None:
            return self.download_media and self.mode is Mode.ANALYZE_ACCOUNT
        return self.mode is Mode.ANALYZE_ACCOUNT


PostType = Literal["image", "carousel", "reel", "video"]
LeadSource = Literal["relatedProfiles", "search", "hashtag", "seed", "input"]


@dataclass
class MediaRef:
    url: str
    kind: Literal["image", "video"]
    slide_index: int = 0


@dataclass
class Post:
    id: str
    shortcode: str
    type: PostType
    caption: str | None
    timestamp: datetime | None
    likes: int | None  # None = hidden or unknown, never coerced to 0
    comments: int | None
    views: int | None
    owner_username: str | None = None
    location_name: str | None = None
    hashtags: list[str] = field(default_factory=list)
    duration_s: float | None = None
    is_pinned: bool = False
    media: list[MediaRef] = field(default_factory=list)
    media_keys: list[str] = field(default_factory=list)


@dataclass
class Profile:
    username: str
    ig_id: str | None
    full_name: str | None
    bio: str | None
    followers: int | None
    following: int | None
    posts_count: int | None
    is_business: bool | None
    is_private: bool
    is_verified: bool | None
    category: str | None
    external_url: str | None
    external_urls: list[str] = field(default_factory=list)  # all bio links
    business_address: str | None = None
    phone: str | None = None  # only when a source exposes one (e.g. search "place" results)
    related_usernames: list[str] = field(default_factory=list)
    latest_posts: list[Post] = field(default_factory=list)
    profile_pic_url: str | None = None
    error: str | None = None


@dataclass
class Candidate:
    """A username found during discovery, with how it was found."""

    username: str
    source: LeadSource
    reasons: list[str] = field(default_factory=list)
    profile: Profile | None = None


def post_to_output(p: Post) -> dict[str, Any]:
    return {
        "id": p.id,
        "shortcode": p.shortcode,
        "type": p.type,
        "caption": p.caption,
        "timestamp": p.timestamp.isoformat() if p.timestamp else None,
        "likes": p.likes,
        "comments": p.comments,
        "views": p.views,
        "mediaKeys": p.media_keys,
    }
