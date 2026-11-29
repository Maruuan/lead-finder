"""Mode analyze_account: profile + N posts/reels with full metrics + media in the KV store."""

from __future__ import annotations

import logging

from src.budget import BudgetExhausted
from src.context import RunContext
from src.detect import contacts_from_profile, detect_language, detect_region
from src.models import Post
from src.modes.common import merge_contacts
from src.output import account_item, post_item

log = logging.getLogger(__name__)


async def analyze_account(ctx: RunContext) -> None:
    inp, s = ctx.inp, ctx.summary
    username = inp.seed_username
    assert username
    if username in inp.exclude_usernames:
        s.skip(username, "excluded")
        return

    res = await ctx.source.profiles([username])
    for e in res.errors:
        s.error(e.step, e.message, e.username)
    if not res.items:
        s.skip(username, "not_found_or_unavailable")
        return
    profile = res.items[0]
    s.inc("profiles")
    if profile.is_private:
        s.skip(username, "private")
        return

    posts: list[Post] = []
    try:
        pres = await ctx.source.posts(username, inp.max_posts_per_account)
        for e in pres.errors:
            s.error(e.step, e.message, username)
        posts = _dedupe(pres.items, inp.max_posts_per_account)
        s.inc("posts", len(posts))
        if pres.truncated_by_budget:
            s.aborted_reason = "budget"
        await _fill_missing_views(ctx, posts)
    except BudgetExhausted:
        s.aborted_reason = "budget"
        log.warning("budget exhausted while fetching posts; returning partial result")
        posts = posts or _dedupe(profile.latest_posts or [], inp.max_posts_per_account)

    keys: dict[str, list[str]] = {}
    urls: dict[str, list[str]] = {}
    if inp.download_media and posts and not ctx.stopped:
        keys, urls, media_errors = await ctx.download_media(posts)
        s.inc("media_files", sum(len(v) for v in keys.values()))
        for msg in media_errors:
            s.error("media", msg, username)

    contacts = contacts_from_profile(profile)
    if inp.scan_website_for_contacts and not (contacts.email and contacts.phone) and profile.external_urls:
        contacts = merge_contacts(contacts, await ctx.scan_website(profile.external_urls[0]))
    region = detect_region(profile, inp.region_keywords, phones=[contacts.phone] if contacts.phone else None)
    profile.latest_posts = posts or profile.latest_posts  # captions of all fetched posts for language
    lang, lang_reasons = detect_language(profile)

    await ctx.emit(
        account_item(
            profile,
            source="input",
            contacts=contacts,
            region=region.region,
            language=lang,
            reasons=contacts.sources + region.reasons + lang_reasons,
            posts=[post_item(p, keys.get(p.id), urls.get(p.id)) for p in posts],
            media_store_id=ctx.media_store_id,
        )
    )


def _dedupe(posts: list[Post], limit: int) -> list[Post]:
    seen: dict[str, Post] = {}
    for p in posts:
        seen.setdefault(p.id, p)
    ordered = sorted(seen.values(), key=lambda p: p.timestamp.timestamp() if p.timestamp else 0, reverse=True)
    return ordered[:limit]


async def _fill_missing_views(ctx: RunContext, posts: list[Post]) -> None:
    """Re-fetch only the reels whose play count came back empty (DECISIONS D-11)."""
    missing = [p for p in posts if p.type in ("reel", "video") and p.views is None and p.url]
    if not missing:
        return
    res = await ctx.source.reels_by_url([p.url for p in missing if p.url])
    by_code = {r.shortcode: r for r in res.items if r.shortcode}
    by_id = {r.id: r for r in res.items}
    filled = 0
    for p in missing:
        r = by_id.get(p.id) or (by_code.get(p.shortcode) if p.shortcode else None)
        if r and r.views is not None:
            p.views = r.views
            filled += 1
    ctx.summary.inc("reel_views_filled", filled)
