"""Mode find_leads: lookalikes via relatedProfiles (depth 1–2), user search and hashtags.

Cheapest/most relevant channel first; stops as soon as maxLeads accounts passed the filters
or the budget is exhausted, so later (more expensive) channels often never run.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from src.budget import BudgetExhausted
from src.context import RunContext
from src.filters import precheck
from src.models import LeadSource, Profile
from src.modes.common import evaluate_profile

log = logging.getLogger(__name__)
BATCH = 25
MAX_SEARCH_QUERIES = 12
EVAL_CONCURRENCY = 8


@dataclass
class Candidate:
    username: str
    source: LeadSource
    reason: str
    profile: Profile | None = None  # already known (e.g. from search results)


class LeadFinder:
    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx
        self.seen: set[str] = set(ctx.inp.exclude_usernames)
        self.sem = asyncio.Semaphore(EVAL_CONCURRENCY)

    @property
    def done(self) -> bool:
        return self.ctx.stopped or len(self.ctx.pushed) >= self.ctx.inp.max_leads

    def claim(self, username: str) -> bool:
        """True the first time a username is seen in this run (dedupe + exclude)."""
        if username in self.seen:
            return False
        self.seen.add(username)
        return True

    async def run(self) -> None:
        inp, s = self.ctx.inp, self.ctx.summary
        assert inp.seed_username
        self.seen.add(inp.seed_username)
        try:
            seed = await self.ctx.source.profiles([inp.seed_username])
            for e in seed.errors:
                s.error(e.step, e.message, e.username)
            # (username, the account it was related to)
            level = [(u, inp.seed_username) for u in (seed.items[0].related_usernames if seed.items else [])]
            if inp.related_depth > 0 and seed.items and not level:
                # Verified live (2026-12-06): Instagram doesn't show related profiles to logged-out visitors.
                s.inc("related_profiles_unavailable")
                s.error("relatedProfiles", "Instagram returned no related profiles for the seed; discovery relies on keywords and hashtags.")
            if not level and not inp.niche_keywords and not inp.hashtags:
                s.error("input", "Nothing to search: add nicheKeywords and/or hashtags (related profiles are not available).")
            for depth in range(1, inp.related_depth + 1):
                if self.done or not level:
                    break
                cands = [
                    Candidate(u, "relatedProfiles", f"related_to:@{parent} (depth {depth})") for u, parent in level if self.claim(u)
                ]
                s.inc("candidates_related", len(cands))
                enriched = await self.process(cands)
                level = [(u, p.username) for p in enriched for u in p.related_usernames] if depth < inp.related_depth else []
            if not self.done:
                await self.search_channel()
            if not self.done:
                await self.hashtag_channel()
        except BudgetExhausted:
            s.aborted_reason = "budget"
            log.warning("budget exhausted; returning %d leads", len(self.ctx.pushed))
        if len(self.ctx.pushed) >= inp.max_leads:
            s.counts["stopped_at_max_leads"] = 1

    def search_queries(self) -> list[str]:
        inp = self.ctx.inp
        if inp.region_keywords:
            qs = [f"{n} {r}" for n in inp.niche_keywords for r in inp.region_keywords]
        else:
            qs = list(inp.niche_keywords)
        return qs[:MAX_SEARCH_QUERIES]

    async def search_channel(self) -> None:
        for q in self.search_queries():
            if self.done:
                return
            res = await self.ctx.source.search_users(q, self.ctx.inp.search_limit_per_keyword)
            for e in res.errors:
                self.ctx.summary.error(e.step, e.message)
            cands = [Candidate(p.username, "search", f"search:'{q}'", p) for p in res.items if self.claim(p.username)]
            self.ctx.summary.inc("candidates_search", len(cands))
            await self.process(cands)
            if res.truncated_by_budget:
                raise BudgetExhausted("search truncated by budget")

    async def hashtag_channel(self) -> None:
        for tag in self.ctx.inp.hashtags:
            if self.done:
                return
            res = await self.ctx.source.hashtag_posts(tag, self.ctx.inp.posts_per_hashtag)
            for e in res.errors:
                self.ctx.summary.error(e.step, e.message)
            owners = list(dict.fromkeys(p.owner_username for p in res.items if p.owner_username))
            cands = [Candidate(u, "hashtag", f"hashtag:#{tag}") for u in owners if self.claim(u)]
            self.ctx.summary.inc("candidates_hashtag", len(cands))
            await self.process(cands)
            if res.truncated_by_budget:
                raise BudgetExhausted("hashtag results truncated by budget")

    async def process(self, cands: list[Candidate]) -> list[Profile]:
        """Prefilter known profiles, enrich the rest in batches, evaluate. Returns enriched profiles."""
        s, f = self.ctx.summary, self.ctx.inp.filters()
        need: list[Candidate] = []
        ready: list[tuple[Candidate, Profile]] = []
        for c in cands:
            if c.profile is None:
                need.append(c)
                continue
            reason = precheck(c.profile, f)
            if reason:
                s.skip(c.username, reason)
            elif c.profile.latest_posts is None and f.active_within_days:
                need.append(c)  # activity unknown -> enrich
            else:
                ready.append((c, c.profile))
        await self.evaluate(ready)

        enriched: list[Profile] = []
        for i in range(0, len(need), BATCH):
            if self.done:
                break
            batch = need[i : i + BATCH]
            res = await self.ctx.source.profiles([c.username for c in batch])
            s.inc("profiles_enriched", len(res.items))
            for e in res.errors:
                s.error(e.step, e.message, e.username)
            for u in res.missing:
                s.skip(u, "not_found_or_unavailable")
            by_name = {p.username: p for p in res.items}
            ok: list[tuple[Candidate, Profile]] = []
            for c in batch:
                p = by_name.get(c.username)
                if not p:
                    continue
                enriched.append(p)
                reason = precheck(p, f)
                if reason:
                    s.skip(p.username, reason)
                else:
                    ok.append((c, p))
            await self.evaluate(ok)
            if res.truncated_by_budget:
                raise BudgetExhausted("profile enrichment truncated by budget")
        return enriched

    async def evaluate(self, pairs: list[tuple[Candidate, Profile]]) -> None:
        async def one(c: Candidate, p: Profile) -> None:
            async with self.sem:
                if self.done:
                    return
                item = await evaluate_profile(self.ctx, p, c.source, [f"source:{c.reason}"], apply_filters=True)
                if item and not self.done:
                    await self.ctx.emit(item)

        await asyncio.gather(*(one(c, p) for c, p in pairs))


async def find_leads(ctx: RunContext) -> None:
    await LeadFinder(ctx).run()
