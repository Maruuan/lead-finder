"""Mode analyze_account: seed profile + N posts/reels with full metrics + media."""

from __future__ import annotations

import logging

from src.context import RunContext
from src.enrichment import evaluate, output_item
from src.media import download_post_media
from src.models import Post

log = logging.getLogger(__name__)


def merge_reel_metrics(posts: list[Post], reels: list[Post]) -> int:
    """Fill missing views from the reel scraper (matched by shortcode). Returns fills."""
    by_code = {r.shortcode: r for r in reels}
    filled = 0
    for p in posts:
        r = by_code.get(p.shortcode)
        if r is None:
            continue
        if p.views is None and r.views is not None:
            p.views = r.views
            filled += 1
        if p.type == "video" and r.type == "reel":
            p.type = "reel"
        if p.likes is None and r.likes is not None:
            p.likes = r.likes
    return filled


async def run(ctx: RunContext) -> None:
    inp, s = ctx.inp, ctx.summary
    assert inp.seed_username
    profiles = await ctx.source.get_profiles([inp.seed_username])
    if not profiles:
        s.skip(inp.seed_username, "not_found")
        return
    profile = profiles[0]
    if profile.is_private:
        s.skip(profile.username, "private")
        log.warning("@%s is private; nothing to analyze", profile.username)
        return

    posts = await ctx.source.get_posts(profile.username, inp.max_posts_per_account)
    s.counts["posts"] = len(posts)

    missing_views = [p for p in posts if p.type in ("reel", "video") and p.views is None]
    if missing_views:
        log.info(
            "%d videos lack play counts; fetching them from the reel scraper", len(missing_views)
        )
        reels = await ctx.source.get_reels(
            profile.username, min(len(posts), inp.max_posts_per_account)
        )
        s.counts["views_filled_from_reels"] = merge_reel_metrics(posts, reels)

    media_urls: dict[str, str] = {}
    if inp.should_download_media and ctx.media_store is not None:
        media_urls, errors = await download_post_media(posts, profile.username, ctx.media_store)
        s.counts["media_files"] = len(media_urls)
        for e in errors:
            s.error(f"media {e}")

    _, detection, found = await evaluate(profile, inp, apply_filters=False)
    await ctx.push(
        output_item(
            profile, "seed", [], detection, found, posts=posts, extra={"mediaUrls": media_urls}
        )
    )
    s.counts["accounts"] = 1
