"""Shared per-account steps: detection, contacts, filters, output item."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src import contacts as contacts_mod
from src.detect import Detection, detect, phones_in_text
from src.filters import skip_reason
from src.models import SCHEMA_VERSION, ActorInput, LeadSource, Post, Profile, post_to_output

LIGHT_POSTS = 9  # spec: light metrics = last 9 posts


async def gather_contacts(profile: Profile, fetch_websites: bool) -> contacts_mod.Contacts:
    found = contacts_mod.Contacts()
    contacts_mod.from_text(profile.bio, "bio", found)
    if profile.phone:
        found.add_phone(profile.phone, "instagram")
    if fetch_websites and not (found.emails and found.phones):
        for url in [profile.external_url, *profile.external_urls]:
            if not url:
                continue
            try:
                pages = await contacts_mod.from_website(url, found)
            except Exception:  # noqa: BLE001 - a broken website never fails the account
                pages = 0
            if pages:
                break
    return found


async def evaluate(
    profile: Profile, inp: ActorInput, apply_filters: bool = True
) -> tuple[str | None, Detection, contacts_mod.Contacts | None]:
    """Cheap checks first; website lookup only for accounts that pass them."""
    if apply_filters:
        pre = skip_reason(profile, inp)
        if pre:
            return pre, Detection(), None
    detection = detect(profile, inp.region_keywords, inp.languages, phones_in_text(profile.bio))
    if apply_filters:
        mid = skip_reason(profile, inp, detection)
        if mid:
            return mid, detection, None
    found = await gather_contacts(profile, inp.fetch_websites)
    if found.phones:  # phones from the website add region signals
        extra = detect(
            profile, inp.region_keywords, inp.languages, found.phones + phones_in_text(profile.bio)
        )
        detection = extra
    if apply_filters:
        final = skip_reason(profile, inp, detection, has_contact=bool(found.emails or found.phones))
        if final:
            return final, detection, found
    return None, detection, found


def output_item(
    profile: Profile,
    source: LeadSource,
    reasons: list[str],
    detection: Detection,
    found: contacts_mod.Contacts | None,
    posts: list[Post] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    chosen = posts if posts is not None else profile.latest_posts[:LIGHT_POSTS]
    match = list(dict.fromkeys([*reasons, *detection.reasons, *(found.reasons if found else [])]))
    item: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "username": profile.username,
        "igUserId": profile.ig_id,
        "fullName": profile.full_name,
        "bio": profile.bio,
        "followers": profile.followers,
        "following": profile.following,
        "postsCount": profile.posts_count,
        "isBusiness": profile.is_business,
        "isVerified": profile.is_verified,
        "category": profile.category,
        "email": found.email if found else None,
        "phone": found.phone if found else None,
        "externalUrl": profile.external_url,
        "businessAddress": profile.business_address,
        "detectedRegion": detection.region,
        "detectedLanguage": detection.language,
        "matchReasons": match,
        "source": source,
        "relatedUsernames": profile.related_usernames,
        "profilePicUrl": profile.profile_pic_url,
        "posts": [post_to_output(p) for p in chosen],
        "scrapedAt": datetime.now(UTC).isoformat(),
    }
    if extra:
        item.update(extra)
    return item
