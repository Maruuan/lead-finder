"""Modes end to end against the offline fixtures (no Apify, no network)."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from src import filters
from src.budget import Budget, BudgetExceeded
from src.context import RunContext
from src.models import ActorInput
from src.modes import analyze_account, enrich_leads, find_leads
from src.sources.apify_official import ApifyOfficialSource
from src.sources.fixtures import FixtureRunner
from src.summary import RunSummary

FIXTURES = Path(__file__).parent / "fixtures"


class MemoryStore:
    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    async def set_value(self, key: str, value: bytes, content_type: str) -> None:
        self.data[key] = value

    async def public_url(self, key: str) -> str:
        return f"https://kv.example.invalid/{key}"


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(filters, "utcnow", lambda: datetime(2026, 11, 29, tzinfo=UTC))


def make_ctx(
    raw: dict[str, Any], budget_usd: str = "5"
) -> tuple[RunContext, list[dict[str, Any]], FixtureRunner]:
    inp = ActorInput.model_validate({"fetchWebsites": False, **raw})
    budget = Budget(cap_usd=Decimal(budget_usd))
    runner = FixtureRunner(FIXTURES, budget)
    items: list[dict[str, Any]] = []

    async def push(item: dict[str, Any]) -> None:
        items.append(item)

    ctx = RunContext(
        inp, ApifyOfficialSource(runner), budget, RunSummary(inp.mode.value), push, MemoryStore()
    )
    return ctx, items, runner


async def test_analyze_account(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx, items, runner = make_ctx(
        {"mode": "analyze_account", "seedUsername": "@Seed_Cafe", "maxPostsPerAccount": 30}
    )

    async def fake_download(posts, username, store, concurrency=4):  # type: ignore[no-untyped-def]
        urls = {}
        for p in posts:
            p.media_keys = [
                f"media__{username}__{p.shortcode}__{i:02d}" for i in range(len(p.media))
            ]
            urls.update({k: f"https://kv/{k}" for k in p.media_keys})
        return urls, []

    monkeypatch.setattr(analyze_account, "download_post_media", fake_download)
    await analyze_account.run(ctx)

    assert len(items) == 1
    item = items[0]
    assert (
        item["schemaVersion"] == "1.0"
        and item["username"] == "seed_cafe"
        and item["source"] == "seed"
    )
    assert len(item["posts"]) == 11
    types = {p["type"] for p in item["posts"]}
    assert types == {"image", "carousel", "reel"}
    reels = [p for p in item["posts"] if p["type"] == "reel"]
    assert all(r["views"] for r in reels), "views filled from the reel scraper"
    hidden = [p for p in item["posts"] if p["shortcode"] == "SEED0030"][0]
    assert hidden["likes"] is None, "hidden likes are null, not 0"
    assert all(p["mediaKeys"] for p in item["posts"]) and item["mediaUrls"]
    assert item["email"] == "hello@seedcafe.example" and "contact.email:bio" in item["matchReasons"]
    called = [a for a, _ in runner.calls]
    assert called == [
        "apify/instagram-profile-scraper",
        "apify/instagram-post-scraper",
        "apify/instagram-reel-scraper",
    ]


async def test_find_leads_related_channel_with_filters() -> None:
    ctx, items, runner = make_ctx(
        {
            "mode": "find_leads",
            "seedUsername": "seed_cafe",
            "maxLeads": 10,
            "minFollowers": 1000,
            "maxFollowers": 100_000,
            "activeWithinDays": 60,
            "regionKeywords": ["dubai", "abu dhabi"],
            "excludeUsernames": ["beanhouse.ae"],
            "nicheKeywords": ["specialty coffee dubai"],
        }
    )
    await find_leads.run(ctx)
    got = {i["username"] for i in items}
    assert got == {"roast_lab_dxb", "search_hit_cafe"}
    skipped = {s["username"]: s["reason"] for s in ctx.summary.skipped}
    assert skipped == {
        "private_brew": "private",
        "jane_personal": "not_business",
        "old_cafe_dxb": "inactive",
        "tiny_cafe": "below_min_followers",
        "mega_coffee_chain": "above_max_followers",
        "cafe_madrid": "region_mismatch",
    }
    assert "beanhouse.ae" not in got and "beanhouse.ae" not in skipped, "excluded never looked up"
    roast = next(i for i in items if i["username"] == "roast_lab_dxb")
    assert roast["source"] == "relatedProfiles" and "related_to:@seed_cafe" in roast["matchReasons"]
    assert roast["phone"] == "+97145550101" and roast["detectedRegion"] == "AE"
    assert len(roast["posts"]) == 9 and all(p["mediaKeys"] == [] for p in roast["posts"])
    search = next(i for i in items if i["username"] == "search_hit_cafe")
    assert search["source"] == "search"
    # the search hit came with a full profile, so no extra profile lookup for it
    looked_up = [
        u for a, inp in runner.calls if a.endswith("profile-scraper") for u in inp["usernames"]
    ]
    assert "search_hit_cafe" not in looked_up


async def test_find_leads_stops_at_max_leads_without_extra_channels() -> None:
    ctx, items, runner = make_ctx(
        {
            "mode": "find_leads",
            "seedUsername": "seed_cafe",
            "maxLeads": 2,
            "businessOnly": True,
            "nicheKeywords": ["specialty coffee dubai"],
            "hashtags": ["dubaicoffee"],
        }
    )
    await find_leads.run(ctx)
    assert len(items) == 2
    assert not any(a.endswith(("search-scraper", "hashtag-scraper")) for a, _ in runner.calls)


async def test_find_leads_depth_two_and_hashtags() -> None:
    ctx, items, _ = make_ctx(
        {
            "mode": "find_leads",
            "seedUsername": "seed_cafe",
            "maxLeads": 50,
            "relatedDepth": 2,
            "regionKeywords": ["dubai"],
            "minFollowers": 1000,
            "maxFollowers": 100_000,
            "hashtags": ["dubaicoffee"],
        }
    )
    await find_leads.run(ctx)
    got = {i["username"]: i["source"] for i in items}
    assert got.get("cafe_two_dxb") == "relatedProfiles"  # related of an accepted lead (depth 2)
    assert got.get("hashtag_owner_dxb") == "hashtag"
    assert list(got).count("roast_lab_dxb") == 1, "deduped across channels"


async def test_budget_cap_stops_with_partial_results() -> None:
    # $0.015 covers the seed lookup and ~4 more profiles, not the whole batch.
    ctx, items, _ = make_ctx(
        {"mode": "find_leads", "seedUsername": "seed_cafe", "maxLeads": 50, "businessOnly": False},
        budget_usd="0.0182",
    )
    with pytest.raises(BudgetExceeded):
        await find_leads.run(ctx)
    assert 0 < len(items) < 8
    assert ctx.budget.spent_usd <= Decimal("0.0182")


async def test_enrich_leads() -> None:
    ctx, items, _ = make_ctx(
        {
            "mode": "enrich_leads",
            "usernames": ["roast_lab_dxb", "private_brew", "nobody_here", "cafe_madrid"],
            "excludeUsernames": ["cafe_madrid"],
            "languages": ["en"],
        }
    )
    await enrich_leads.run(ctx)
    assert [i["username"] for i in items] == ["roast_lab_dxb"]
    assert items[0]["source"] == "input"
    assert {s["username"]: s["reason"] for s in ctx.summary.skipped} == {
        "cafe_madrid": "excluded",
        "private_brew": "private",
        "nobody_here": "not_found",
    }
