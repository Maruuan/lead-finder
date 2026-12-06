"""Versioned output contract: one dataset item per account + run summary in KV key OUTPUT."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from src.budget import Budget
from src.detect import Contacts
from src.models import LeadSource, Post, Profile

SCHEMA_VERSION = "1.0"
MAX_SKIPPED_LISTED = 1000


def post_item(p: Post, media_keys: list[str] | None = None, media_urls: list[str] | None = None) -> dict[str, Any]:
    keys = media_keys or []
    return {
        "id": p.id,
        "shortcode": p.shortcode,
        "type": p.type,
        "caption": p.caption,
        "timestamp": p.timestamp.isoformat() if p.timestamp else None,
        "likes": p.likes,
        "comments": p.comments,
        "views": p.views,
        "isPinned": p.is_pinned,
        "locationName": p.location_name,
        "url": p.url,
        "mediaKeys": keys,
        "mediaUrls": media_urls or [],
    }


def account_item(
    p: Profile,
    *,
    source: LeadSource,
    contacts: Contacts,
    region: str | None,
    language: str | None,
    reasons: list[str],
    posts: list[dict[str, Any]],
    media_store_id: str | None = None,
) -> dict[str, Any]:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "username": p.username,
        "igId": p.ig_id,
        "fullName": p.full_name,
        "bio": p.bio,
        "followers": p.followers,
        "following": p.following,
        "postsCount": p.posts_count,
        "isBusiness": p.is_business,
        "isVerified": p.is_verified,
        "category": p.category,
        "email": contacts.email,
        "phone": contacts.phone,
        "contactSources": contacts.sources,
        "externalUrl": p.external_urls[0] if p.external_urls else None,
        "externalUrls": p.external_urls,
        "profilePicUrl": p.profile_pic_url,
        "detectedRegion": region,
        "detectedLanguage": language,
        "matchReasons": reasons,
        "source": source,
        "relatedUsernames": p.related_usernames,
        "mediaStoreId": media_store_id,
        "posts": posts,
        "scrapedAt": datetime.now(UTC).isoformat(),
    }


@dataclass
class Summary:
    mode: str
    budget: Budget
    counts: dict[str, int] = field(default_factory=dict)
    skipped: list[dict[str, str]] = field(default_factory=list)
    skipped_by_reason: dict[str, int] = field(default_factory=dict)
    errors: list[dict[str, str | None]] = field(default_factory=list)
    aborted_reason: str | None = None

    def skip(self, username: str, reason: str) -> None:
        self.skipped_by_reason[reason] = self.skipped_by_reason.get(reason, 0) + 1
        if len(self.skipped) < MAX_SKIPPED_LISTED:
            self.skipped.append({"username": username, "reason": reason})

    def error(self, step: str, message: str, username: str | None = None) -> None:
        self.errors.append({"step": step, "message": message[:500], "username": username})

    def inc(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n

    def to_dict(self) -> dict[str, Any]:
        b = self.budget
        return {
            "schemaVersion": SCHEMA_VERSION,
            "mode": self.mode,
            "counts": self.counts,
            "skipped": {"byReason": self.skipped_by_reason, "items": self.skipped},
            "errors": self.errors,
            "abortedReason": self.aborted_reason,
            "maxBudgetUsd": b.max_usd,
            "estimatedCostUsd": round(b.spent_usd, 4),
            "subActorCostUsd": round(b.sub_run_usd, 4),
            "ownComputeEstimateUsd": round(b.own_compute_usd(), 4),
            "subRuns": [vars(r) for r in b.sub_runs],
        }
