"""Mode find_leads: lookalike business accounts (spec §5.2).

Cheapest channel first, and each channel only if still short of maxLeads:
  1. relatedProfiles of the seed (depth 1, optionally 2)
  2. keyword search (Instagram user search)
  3. hashtag post owners
Candidates are deduped by username, excludeUsernames are honored, and profile
lookups stop as soon as maxLeads accounts pass the filters.
"""

from __future__ import annotations

import logging
import math
from collections import OrderedDict

from src.budget import BudgetExceeded
from src.context import RunContext
from src.enrichment import evaluate, output_item
from src.models import Candidate, LeadSource, Profile
from src.sources.apify_official import PROFILE, PROFILE_BATCH

log = logging.getLogger(__name__)

CANDIDATE_FACTOR = 3  # look at up to maxLeads × 3 candidates
MAX_SEARCH_LIMIT = 250  # instagram-search-scraper searchLimit maximum


class LeadFinder:
    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx
        self.inp = ctx.inp
        self.cands: OrderedDict[str, Candidate] = OrderedDict()
        self.done: set[str] = set()  # evaluated (passed or skipped)
        self.excluded = set(self.inp.exclude_usernames) | (
            {self.inp.seed_username} if self.inp.seed_username else set()
        )
        self.found = 0
        self.passing: list[Profile] = []

    @property
    def cap(self) -> int:
        return self.inp.max_leads * CANDIDATE_FACTOR

    @property
    def satisfied(self) -> bool:
        return self.found >= self.inp.max_leads

    def add(
        self, username: str, source: LeadSource, reason: str, profile: Profile | None = None
    ) -> None:
        if not username or username in self.excluded:
            return
        if username in self.cands:
            c = self.cands[username]
            if reason not in c.reasons:
                c.reasons.append(reason)  # found again through another channel
            if profile and c.profile is None:
                c.profile = profile
            return
        if len(self.cands) >= self.cap:
            return
        self.cands[username] = Candidate(username, source, [reason], profile)
        self.ctx.summary.counts[f"candidates_{source}"] += 1

    async def process_pending(self) -> None:
        """Look up and evaluate candidates in order until maxLeads pass."""
        while not self.satisfied:
            pending = [c for u, c in self.cands.items() if u not in self.done]
            if not pending:
                return
            # Candidates that already carry a complete profile (search results) cost nothing more.
            ready = [c for c in pending if c.profile and c.profile.followers is not None]
            if ready:
                for c in ready:
                    await self.evaluate(c)
                    if self.satisfied:
                        return
                continue
            need = self.inp.max_leads - self.found
            # Fetch a bit more than needed, since some will be filtered out.
            size = min(PROFILE_BATCH, len(pending), max(10, need * 2))
            fits = self.ctx.budget.affordable_count(PROFILE, {"profile": 1})
            if fits <= 0:
                raise BudgetExceeded("no budget left for more profile lookups")
            batch = pending[: min(size, fits)]
            profiles = {
                p.username: p
                for p in await self.ctx.source.get_profiles([c.username for c in batch])
            }
            for c in batch:
                c.profile = profiles.get(c.username)
                await self.evaluate(c)
                if self.satisfied:
                    return

    async def evaluate(self, c: Candidate) -> None:
        self.done.add(c.username)
        s = self.ctx.summary
        if c.profile is None:
            s.skip(c.username, "not_found")
            return
        reason, detection, found = await evaluate(c.profile, self.inp)
        if reason:
            s.skip(c.username, reason)
            return
        await self.ctx.push(output_item(c.profile, c.source, c.reasons, detection, found))
        self.found += 1
        self.passing.append(c.profile)
        s.counts["leads"] = self.found

    async def related_channel(self) -> None:
        seed = self.inp.seed_username
        if not seed or self.inp.related_depth < 1:
            return
        profiles = await self.ctx.source.get_profiles([seed])
        if not profiles:
            self.ctx.summary.error(f"seed @{seed} not found")
            return
        for u in profiles[0].related_usernames:
            self.add(u, "relatedProfiles", f"related_to:@{seed}")
        await self.process_pending()
        if self.inp.related_depth >= 2 and not self.satisfied:
            for p in list(self.passing):
                for u in p.related_usernames:
                    self.add(u, "relatedProfiles", f"related_to:@{p.username}")
            await self.process_pending()

    async def search_channel(self) -> None:
        kws = [k.strip() for k in self.inp.niche_keywords if k.strip()]
        if not kws or self.satisfied:
            return
        per_kw = min(
            MAX_SEARCH_LIMIT, max(5, math.ceil((self.inp.max_leads - self.found) * 2 / len(kws)))
        )
        for kw in kws:
            if self.satisfied:
                return
            for p in await self.ctx.source.search_accounts(kw, per_kw):
                self.add(p.username, "search", f"keyword_search:{kw}", p)
            await self.process_pending()

    async def hashtag_channel(self) -> None:
        if not self.inp.hashtags or self.satisfied:
            return
        per_tag = min(
            100, max(10, math.ceil((self.inp.max_leads - self.found) * 3 / len(self.inp.hashtags)))
        )
        for tag in self.inp.hashtags:
            if self.satisfied:
                return
            for u in await self.ctx.source.hashtag_post_owners(tag, per_tag):
                self.add(u, "hashtag", f"hashtag:#{tag}")
            await self.process_pending()


async def run(ctx: RunContext) -> None:
    finder = LeadFinder(ctx)
    for channel in (finder.related_channel, finder.search_channel, finder.hashtag_channel):
        if finder.satisfied:
            break
        try:
            await channel()
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001 - one failed channel never kills the run
            log.exception("channel %s failed", channel.__name__)
            ctx.summary.error(f"{channel.__name__}: {exc}")
    ctx.summary.counts["candidates_total"] = len(finder.cands)
