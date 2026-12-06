"""Source backed by the official Apify Instagram actors (called with Actor.call).

Inputs follow each actor's published input schema (builds of 2026-11-27). Every call is
capped (actor limit input + `max_total_charge_usd`), retried with backoff, and its real
charge (`usageTotalUsd`) is recorded in the Budget.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from decimal import Decimal
from typing import Any

from apify import Actor
from apify_client.errors import ApifyApiError

from src.budget import Budget, BudgetExhausted, SubRun
from src.models import Post, Profile, SourceError, SourceResult
from src.normalize import normalize_username, to_post, to_profile
from src.retry import FatalSourceError, with_retries

log = logging.getLogger(__name__)

ACTORS = {
    "profiles": "apify/instagram-profile-scraper",
    "posts": "apify/instagram-post-scraper",
    "reels": "apify/instagram-reel-scraper",
    "search": "apify/instagram-search-scraper",
    "hashtag": "apify/instagram-hashtag-scraper",
}
# (primary event, extra per-item events, fixed per-run events) — from each actor's pricing info.
EVENTS: dict[str, tuple[str, list[str], list[str]]] = {
    "profiles": ("profile", [], []),
    "posts": ("post", ["post-details"], []),  # we request detailedData (metrics + media) — verify in P2
    "reels": ("reel", [], ["actor-start"]),
    "search": ("result", [], []),
    "hashtag": ("result", [], []),
}
# Conservative fallbacks (FREE tier, 2026-11-29) if the pricing lookup fails.
FALLBACK = {"profiles": (0.0026, 0.0), "posts": (0.0027, 0.0), "reels": (0.0026, 0.001), "search": (0.0027, 0.0), "hashtag": (0.0026, 0.0)}
RUN_TIMEOUT = timedelta(minutes=30)


def charged_usd(run: Any) -> float:
    """Money charged for a run: per-event totals if present, else usageTotalUsd."""
    events = getattr(run, "event_usage", None) or {}
    total = sum(float(getattr(e, "event_total_usd", 0) or 0) for e in events.values())
    return total or float(getattr(run, "usage_total_usd", 0) or 0)


async def _get_run(run_id: str) -> Any:
    return await Actor.apify_client.run(run_id).get()


async def settled_cost(run_id: str, seen: float, *, worst_case: float, tries: int = 4, delay_s: float = 2.0,
                       get_run: Callable[[str], Awaitable[Any]] = _get_run) -> tuple[float, str]:
    if seen > 0:
        return seen, "SUCCEEDED"
    for _ in range(tries):
        await asyncio.sleep(delay_s)
        fresh = await get_run(run_id)
        cost = charged_usd(fresh) if fresh else 0.0
        if cost > 0:
            return cost, "SUCCEEDED"
    return worst_case, "SUCCEEDED (cost estimated)" if worst_case > 0 else "SUCCEEDED"


class ApifyOfficialSource:
    def __init__(self, budget: Budget, tier: str = "FREE") -> None:
        self.budget = budget
        self.tier = tier
        self.prices: dict[str, tuple[float, float]] = dict(FALLBACK)

    async def load_prices(self) -> None:
        """Read current pay-per-event prices for our tier from the public actor records."""
        for op, actor_id in ACTORS.items():
            try:
                info = await Actor.apify_client.actor(actor_id).get()
                pricing = (info.model_dump(by_alias=True) if info else {}).get("pricingInfos") or []
                events = pricing[-1]["pricingPerEvent"]["actorChargeEvents"]
                primary, extras, fixed = EVENTS[op]

                def price(ev: str) -> float:
                    e = events.get(ev) or {}
                    tiers = e.get("eventTieredPricingUsd") or {}
                    t = tiers.get(self.tier) or tiers.get("FREE") or {}
                    return float(t.get("tieredEventPriceUsd") or e.get("eventPriceUsd") or 0)

                self.prices[op] = (price(primary) + sum(price(x) for x in extras), sum(price(x) for x in fixed))
            except Exception as e:  # pricing is an estimate input; fall back, never fail the run
                log.warning("price lookup failed for %s: %s (using fallback)", actor_id, e)
        log.info("sub-actor prices (per item, fixed): %s", self.prices)

    def price_per_item(self, op: str) -> tuple[float, float]:
        return self.prices[op]

    async def _call(
        self, op: str, wanted: int, make_input: Callable[[int], dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], bool]:
        """Run sub-actor `op` for at most what the budget allows. Returns (items, truncated_by_budget)."""
        per_item, fixed = self.prices[op]
        allowed = self.budget.affordable_items(per_item, fixed, wanted)
        if allowed <= 0:
            raise BudgetExhausted(f"no budget left for {op}")
        cap = Decimal(str(round(fixed + per_item * allowed + 0.001, 4)))
        run_input = make_input(allowed)

        async def once() -> Any:
            try:
                # Pay-per-event actors ignore max_items (deprecated): the item count is capped by the
                # actor's own limit input (built from `allowed`) and money by max_total_charge_usd.
                run = await Actor.call(ACTORS[op], run_input, max_total_charge_usd=cap, timeout=RUN_TIMEOUT, logger=None)
            except ApifyApiError as e:
                if 400 <= e.status_code < 500 and e.status_code != 429:
                    raise FatalSourceError(f"{ACTORS[op]}: {e.message} (HTTP {e.status_code})") from e
                raise
            if run is None:
                raise RuntimeError(f"{ACTORS[op]} returned no run")
            status = str(run.status)
            self.budget.record(SubRun(ACTORS[op], run.id, 0, charged_usd(run), status))
            if status != "SUCCEEDED":
                raise RuntimeError(f"{ACTORS[op]} run {run.id} ended {status}")
            return run

        run = await with_retries(once, what=ACTORS[op])
        page = await Actor.apify_client.dataset(run.default_dataset_id).list_items(limit=max(allowed, 1) * 2)
        items = [i for i in page.items if isinstance(i, dict)]
        sub = self.budget.sub_runs[-1]
        sub.items = len(items)
        # Charges are accounted shortly AFTER a run finishes (verified live: the run object returned by
        # Actor.call showed $0). Re-read the run; if charges never show, book the worst case, never $0.
        sub.cost_usd, sub.status = await settled_cost(run.id, sub.cost_usd, worst_case=fixed + per_item * len(items))
        return items, allowed < wanted

    async def profiles(self, usernames: list[str]) -> SourceResult[Profile]:
        res: SourceResult[Profile] = SourceResult(items=[])
        if not usernames:
            return res
        sent: list[str] = []

        def make(n: int) -> dict[str, Any]:
            sent.extend(usernames[:n])
            return {"usernames": usernames[:n], "includeAboutSection": False}

        try:
            raw, res.truncated_by_budget = await self._call("profiles", len(usernames), make)
        except (BudgetExhausted, FatalSourceError):
            raise
        except Exception as e:
            res.errors.append(SourceError("profiles", str(e)))
            return res
        got = set()
        for item in raw:
            p = to_profile(item)
            if p:
                res.items.append(p)
                got.add(p.username)
            elif item.get("error"):
                u = normalize_username(str(item.get("username") or item.get("inputUrl") or ""))
                res.errors.append(SourceError("profiles", str(item.get("errorDescription") or item["error"]), u))
        res.missing = [u for u in sent if u not in got]
        return res

    async def _posts(self, op: str, wanted: int, make: Callable[[int], dict[str, Any]], step: str) -> SourceResult[Post]:
        res: SourceResult[Post] = SourceResult(items=[])
        try:
            raw, res.truncated_by_budget = await self._call(op, wanted, make)
        except (BudgetExhausted, FatalSourceError):
            raise
        except Exception as e:
            res.errors.append(SourceError(step, str(e)))
            return res
        res.items = [p for p in (to_post(x) for x in raw) if p]
        return res

    async def posts(self, username: str, max_items: int) -> SourceResult[Post]:
        return await self._posts(
            "posts", max_items,
            lambda n: {"username": [username], "resultsLimit": n, "dataDetailLevel": "detailedData", "skipPinnedPosts": False},
            "posts",
        )

    async def reels_by_url(self, urls: list[str]) -> SourceResult[Post]:
        return await self._posts("reels", len(urls), lambda n: {"username": urls[:n], "resultsLimit": 1}, "reels")

    async def search_users(self, keyword: str, max_items: int) -> SourceResult[Profile]:
        res: SourceResult[Profile] = SourceResult(items=[])
        try:
            raw, res.truncated_by_budget = await self._call(
                "search", max_items, lambda n: {"search": keyword, "searchType": "user", "searchLimit": min(n, 250)}
            )
        except (BudgetExhausted, FatalSourceError):
            raise
        except Exception as e:
            res.errors.append(SourceError("search", f"{keyword}: {e}"))
            return res
        res.items = [p for p in (to_profile(x) for x in raw) if p]
        return res

    async def hashtag_posts(self, tag: str, max_items: int) -> SourceResult[Post]:
        return await self._posts(
            "hashtag", max_items,
            lambda n: {"hashtags": [tag.lstrip("#")], "resultsType": "posts", "resultsLimit": n},
            "hashtag",
        )
