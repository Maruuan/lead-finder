"""Lead filters (spec §5.3 / §10). Pure: returns the reason an account is skipped."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.detect import Detection
from src.models import ActorInput, Profile


def utcnow() -> datetime:
    """Seam for tests."""
    return datetime.now(UTC)


def last_post_at(profile: Profile) -> datetime | None:
    stamps = [p.timestamp for p in profile.latest_posts if p.timestamp and not p.is_pinned]
    if not stamps:  # an account with only pinned posts: fall back to them
        stamps = [p.timestamp for p in profile.latest_posts if p.timestamp]
    return max(stamps) if stamps else None


def skip_reason(
    profile: Profile,
    inp: ActorInput,
    detection: Detection | None = None,
    has_contact: bool | None = None,
    now: datetime | None = None,
) -> str | None:
    """None if the account passes; otherwise a short machine-readable reason."""
    if profile.error:
        return f"error:{profile.error}"
    if profile.is_private:
        return "private"
    if inp.business_only and profile.is_business is not True:
        return "not_business"
    if inp.min_followers is not None and (profile.followers or 0) < inp.min_followers:
        return "below_min_followers"
    if (
        inp.max_followers is not None
        and profile.followers is not None
        and profile.followers > inp.max_followers
    ):
        return "above_max_followers"
    if inp.active_within_days is not None:
        last = last_post_at(profile)
        cutoff = (now or utcnow()) - timedelta(days=inp.active_within_days)
        if last is None or last < cutoff:
            return "inactive"
    if detection is not None:
        if inp.region_keywords and not detection.region_matched:
            return "region_mismatch"
        # Undetectable language (e.g. emoji-only bios) passes rather than drops a lead.
        if inp.languages and detection.language and not detection.language_matched:
            return "language_mismatch"
    if inp.require_contact and has_contact is False:
        return "no_contact"
    return None
