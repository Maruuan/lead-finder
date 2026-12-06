import pytest

from src.detect import Contacts
from src.modes.analyze import analyze_account
from src.modes.enrich import enrich_leads
from src.modes.find_leads import find_leads
from tests.fakes import make_ctx, raw_post, raw_profile

pytestmark = pytest.mark.asyncio


def _profiles(*ps: dict) -> dict[str, dict]:  # type: ignore[type-arg]
    return {p["username"]: p for p in ps}


async def test_analyze_account_full_item_with_media_and_reel_view_fill() -> None:
    posts = [
        raw_post("1", type_="Video", product="clips", plays=None),  # missing play count
        raw_post("2", type_="Sidecar", days_ago=2),
        raw_post("3", likes=-1, days_ago=3),  # hidden likes
        raw_post("1", type_="Video", product="clips", plays=None),  # duplicate id
    ]
    reels = [{**raw_post("1", type_="Video", product="clips", plays=4321)}]
    ctx, src, out = make_ctx(
        {"mode": "analyze_account", "seedUsername": "seed"},
        {"profiles": _profiles(raw_profile("seed", bio="hi@seed.com")), "posts": posts, "reels": reels},
    )
    await analyze_account(ctx)
    assert len(out) == 1
    item = out[0]
    assert item["schemaVersion"] == "1.0" and item["username"] == "seed" and item["source"] == "input"
    assert item["email"] == "hi@seed.com" and item["mediaStoreId"] == "kv1"
    by_id = {p["id"]: p for p in item["posts"]}
    assert list(by_id) == ["1", "2", "3"]  # deduped, newest first
    assert by_id["1"]["views"] == 4321 and by_id["3"]["likes"] is None
    assert len(by_id["2"]["mediaKeys"]) == 3 and by_id["2"]["mediaUrls"][0].startswith("https://kv/")
    assert ("reels", ["https://www.instagram.com/p/SC1/"]) in src.calls
    assert ctx.summary.counts["reel_views_filled"] == 1


async def test_analyze_private_account_is_skipped() -> None:
    ctx, src, out = make_ctx({"mode": "analyze_account", "seedUsername": "secret"}, {"profiles": _profiles(raw_profile("secret", private=True))})
    await analyze_account(ctx)
    assert out == [] and ctx.summary.skipped == [{"username": "secret", "reason": "private"}]
    assert all(c[0] != "posts" for c in src.calls)  # never paid for posts


async def test_analyze_budget_exhausted_returns_partial() -> None:
    ctx, _, out = make_ctx(
        {"mode": "analyze_account", "seedUsername": "seed", "maxPostsPerAccount": 30},
        {"profiles": _profiles(raw_profile("seed")), "posts": [raw_post(str(i)) for i in range(30)], "price": 0.02},
        budget_usd=0.03,  # enough for the profile only
    )
    await analyze_account(ctx)
    assert ctx.summary.aborted_reason == "budget"
    assert len(out) == 1 and len(out[0]["posts"]) == 12  # fell back to latestPosts from the profile


async def test_find_leads_related_dedupe_exclude_filters_and_reasons() -> None:
    profiles = _profiles(
        raw_profile("seed", related=["a", "b", "c", "known", "seed", "a"]),
        raw_profile("a", related=["d"]),
        raw_profile("b", business=False),
        raw_profile("c", posts_days_ago=200),
        raw_profile("d"),
        raw_profile("known"),
    )
    ctx, src, out = make_ctx(
        {"mode": "find_leads", "seedUsername": "seed", "excludeUsernames": ["known"], "relatedDepth": 2, "maxLeads": 10},
        {"profiles": profiles},
    )
    await find_leads(ctx)
    names = [i["username"] for i in out]
    assert names == ["a", "d"]
    assert out[1]["matchReasons"][0] == "source:related_to:@a (depth 2)"
    assert ctx.summary.skipped_by_reason == {"not_business": 1, "inactive": 1}
    enriched = [u for op, arg in src.calls if op == "profiles" for u in arg]
    assert "known" not in enriched and enriched.count("a") == 1  # excluded never paid for; no double scrape
    assert all(len(i["posts"]) <= 9 for i in out)  # light metrics only


async def test_find_leads_stops_at_max_leads_before_expensive_channels() -> None:
    profiles = _profiles(raw_profile("seed", related=["a", "b", "c"]), raw_profile("a"), raw_profile("b"), raw_profile("c"))
    ctx, src, out = make_ctx(
        {"mode": "find_leads", "seedUsername": "seed", "maxLeads": 2, "nicheKeywords": ["bakery"], "hashtags": ["bread"]},
        {"profiles": profiles},
    )
    await find_leads(ctx)
    assert len(out) == 2 and ctx.summary.counts["stopped_at_max_leads"] == 1
    assert not any(op in ("search", "hashtag") for op, _ in src.calls)


async def test_find_leads_search_and_hashtag_channels_with_region_and_contact_filters() -> None:
    profiles = _profiles(
        raw_profile("seed"),
        raw_profile("h1", bio="Bakery in Dubai", external="https://h1.ae"),
        raw_profile("h2", bio="Bakery in Paris"),
    )
    search = {"bakery Dubai": [raw_profile("s1", bio="Dubai bakery, hello@s1.ae"), raw_profile("s2", bio="Dubai cakes", with_posts=False)]}
    profiles["s2"] = raw_profile("s2", bio="Dubai cakes")  # enrichment result (has posts)
    tags = {"dubaibakery": [raw_post("p1", owner="h1"), raw_post("p2", owner="h2"), raw_post("p3", owner="h1")]}
    ctx, src, out = make_ctx(
        {"mode": "find_leads", "seedUsername": "seed", "nicheKeywords": ["bakery"], "regionKeywords": ["Dubai"],
         "hashtags": ["dubaibakery"], "requireContact": True, "maxLeads": 10},
        {"profiles": profiles, "search": search, "hashtags": tags},
        site_contacts={"https://h1.ae": Contacts(email="sales@h1.ae", sources=["email:website"])},
    )
    await find_leads(ctx)
    got = {i["username"]: i for i in out}
    assert set(got) == {"s1", "h1"}
    assert got["s1"]["source"] == "search" and got["s1"]["contactSources"] == ["email:bio"]
    assert got["h1"]["source"] == "hashtag" and got["h1"]["email"] == "sales@h1.ae" and "email:website" in got["h1"]["contactSources"]
    assert ctx.summary.skipped_by_reason == {"no_contact": 1, "region_no_match": 1}  # s2, h2
    assert ("profiles", ["s2"]) in src.calls  # search hit without posts was enriched for the activity filter


async def test_find_leads_budget_cap_returns_partial_results() -> None:
    profiles = _profiles(raw_profile("seed", related=[f"u{i}" for i in range(60)]), *[raw_profile(f"u{i}") for i in range(60)])
    ctx, _, out = make_ctx({"mode": "find_leads", "seedUsername": "seed", "maxLeads": 100}, {"profiles": profiles, "price": 0.01}, budget_usd=0.3)
    await find_leads(ctx)
    assert ctx.summary.aborted_reason == "budget"
    assert 0 < len(out) < 60
    assert ctx.budget.spent_usd <= 0.3


async def test_enrich_leads_no_filters_but_skips_private_and_missing() -> None:
    profiles = _profiles(raw_profile("a", business=False, followers=3), raw_profile("priv", private=True))
    ctx, _, out = make_ctx({"mode": "enrich_leads", "usernames": ["a", "priv", "ghost", "x"], "excludeUsernames": ["x"]}, {"profiles": profiles})
    await enrich_leads(ctx)
    assert [i["username"] for i in out] == ["a"]
    assert ctx.summary.skipped_by_reason == {"excluded": 1, "private": 1, "not_found_or_unavailable": 1}


async def test_fatal_source_error_is_not_swallowed() -> None:
    from src.retry import FatalSourceError

    ctx, src, out = make_ctx({"mode": "find_leads", "seedUsername": "seed"}, {"profiles": _profiles(raw_profile("seed"))})
    src.fatal = FatalSourceError("auth")
    with pytest.raises(FatalSourceError):
        await find_leads(ctx)
    assert out == []


async def test_enrich_budget_truncation_marks_aborted() -> None:
    names = [f"u{i}" for i in range(20)]
    ctx, src, out = make_ctx({"mode": "enrich_leads", "usernames": names}, {"profiles": _profiles(*[raw_profile(n) for n in names]), "price": 0.01}, budget_usd=0.1)
    await enrich_leads(ctx)
    assert ctx.summary.aborted_reason == "budget" and len(out) == 9  # 0.1 * 90% / 0.01
    assert ctx.budget.spent_usd <= 0.1


async def test_find_leads_explains_missing_related_profiles() -> None:
    ctx, _, out = make_ctx({"mode": "find_leads", "seedUsername": "seed"}, {"profiles": _profiles(raw_profile("seed", related=[]))})
    await find_leads(ctx)
    assert out == [] and ctx.summary.counts["related_profiles_unavailable"] == 1
    assert [e["step"] for e in ctx.summary.errors] == ["relatedProfiles", "input"]
