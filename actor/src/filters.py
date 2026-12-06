"""Lead filters. Pure functions so they're unit-testable; each returns a skip reason or None."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from src.models import Profile


@dataclass
class LeadFilters:
    business_only: bool = True
    min_followers: int | None = None
    max_followers: int | None = None
    active_within_days: int | None = None
    languages: list[str] = field(default_factory=list)
    region_keywords: list[str] = field(default_factory=list)
    require_contact: bool = False


def latest_post_at(p: Profile) -> datetime | None:
    stamps = [x.timestamp for x in (p.latest_posts or []) if x.timestamp and not x.is_pinned]
    if not stamps:  # an account with only pinned posts still counts
        stamps = [x.timestamp for x in (p.latest_posts or []) if x.timestamp]
    return max(stamps) if stamps else None


def precheck(p: Profile, f: LeadFilters, now: datetime | None = None) -> str | None:
    """Cheap checks on profile data only (before any extra work)."""
    if p.is_private:
        return "private"
    if f.business_only and p.is_business is not True:
        return "not_business"
    if f.min_followers is not None and (p.followers is None or p.followers < f.min_followers):
        return "followers_below_min"
    if f.max_followers is not None and p.followers is not None and p.followers > f.max_followers:
        return "followers_above_max"
    if f.active_within_days is not None:
        if p.latest_posts is None:
            return None  # unknown yet: needs enrichment, decided later
        last = latest_post_at(p)
        cutoff = (now or datetime.now(UTC)) - timedelta(days=f.active_within_days)
        if last is None or last < cutoff:
            return "inactive"
    return None


def language_ok(lang: str | None, f: LeadFilters) -> bool:
    return not f.languages or (lang is not None and lang.lower() in {x.lower() for x in f.languages})


def region_ok(keyword_hits: list[str], f: LeadFilters) -> bool:
    return not f.region_keywords or bool(keyword_hits)
