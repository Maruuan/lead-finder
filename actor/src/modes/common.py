"""Shared lead evaluation: detection, filters, website contacts, output item."""

from __future__ import annotations

from typing import Any

from src.context import RunContext
from src.detect import Contacts, contacts_from_profile, detect_language, detect_region
from src.filters import language_ok, region_ok
from src.models import LeadSource, Profile
from src.output import account_item, post_item

LIGHT_POSTS = 9


async def evaluate_profile(
    ctx: RunContext,
    p: Profile,
    source: LeadSource,
    reasons: list[str],
    *,
    apply_filters: bool,
) -> dict[str, Any] | None:
    """Builds the output item, or records a skip and returns None."""
    f = ctx.inp.filters()
    contacts = contacts_from_profile(p)
    region = detect_region(p, ctx.inp.region_keywords, phones=[contacts.phone] if contacts.phone else None)
    lang, lang_reasons = detect_language(p)

    if apply_filters and not language_ok(lang, f):
        ctx.summary.skip(p.username, f"language:{lang or 'unknown'}")
        return None
    if apply_filters and not region_ok(region.keyword_hits, f):
        ctx.summary.skip(p.username, "region_no_match")
        return None

    if ctx.inp.scan_website_for_contacts and not (contacts.email and contacts.phone) and p.external_urls:
        site = await ctx.scan_website(p.external_urls[0])
        ctx.summary.inc("websites_scanned")
        contacts = merge_contacts(contacts, site)

    if apply_filters and f.require_contact and not (contacts.email or contacts.phone):
        ctx.summary.skip(p.username, "no_contact")
        return None

    posts = [post_item(x) for x in (p.latest_posts or [])[:LIGHT_POSTS]]
    return account_item(
        p,
        source=source,
        contacts=contacts,
        region=region.region,
        language=lang,
        reasons=reasons + contacts.sources + region.reasons + lang_reasons,
        posts=posts,
    )


def merge_contacts(primary: Contacts, extra: Contacts) -> Contacts:
    """Bio values win; website fills gaps."""
    out = Contacts(email=primary.email, phone=primary.phone, sources=list(primary.sources))
    if not out.email and extra.email:
        out.email = extra.email
        out.sources.append("email:website")
    if not out.phone and extra.phone:
        out.phone = extra.phone
        out.sources.append("phone:website")
    return out
