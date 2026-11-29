"""Raw items shaped like the official actors' published dataset schemas, plus a FakeSource."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from src.budget import Budget, BudgetExhausted, SubRun
from src.config import RunInput
from src.context import RunContext
from src.detect import Contacts
from src.models import Post, Profile, SourceResult
from src.normalize import to_post, to_profile
from src.output import Summary

NOW = datetime.now(UTC)


def raw_post(pid: str, *, days_ago: float = 1, type_: str = "Image", product: str = "feed", likes: int = 100,
             comments: int = 10, plays: int | None = None, owner: str = "acme", pinned: bool = False,
             location: str | None = None, caption: str = "Fresh bread every morning in our bakery") -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": pid, "type": type_, "shortCode": f"SC{pid}", "caption": caption, "hashtags": [], "mentions": [],
        "url": f"https://www.instagram.com/p/SC{pid}/", "commentsCount": comments, "likesCount": likes,
        "displayUrl": f"https://cdn.example/{pid}.jpg", "images": [], "childPosts": [],
        "timestamp": (NOW - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z"),
        "ownerUsername": owner, "isPinned": pinned, "productType": product, "locationName": location,
    }
    if type_ == "Video":
        d["videoUrl"] = f"https://cdn.example/{pid}.mp4"
        d["videoPlayCount"] = plays
    if type_ == "Sidecar":
        d["childPosts"] = [{"displayUrl": f"https://cdn.example/{pid}-{i}.jpg"} for i in range(3)]
    return d


def raw_profile(username: str, *, followers: int = 5000, business: bool = True, private: bool = False,
                bio: str = "Artisan bakery 🍞", related: list[str] | None = None, posts_days_ago: float = 2,
                external: str | None = None, with_posts: bool = True, category: str = "Bakery") -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": f"id_{username}", "username": username, "url": f"https://www.instagram.com/{username}",
        "fullName": username.title(), "biography": bio, "externalUrl": external, "externalUrls": [],
        "followersCount": followers, "followsCount": 300, "postsCount": 120, "isBusinessAccount": business,
        "businessCategoryName": category, "private": private, "verified": False,
        "profilePicUrl": "https://cdn.example/pic.jpg", "relatedProfiles": [{"username": r} for r in (related or [])],
    }
    if with_posts:
        d["latestPosts"] = [raw_post(f"{username}{i}", days_ago=posts_days_ago + i, owner=username) for i in range(12)]
    return d


class FakeSource:
    """In-memory Source. Charges a flat price per item against the Budget like the real one."""

    def __init__(self, budget: Budget, profiles: dict[str, dict[str, Any]], *, posts: list[dict[str, Any]] | None = None,
                 search: dict[str, list[dict[str, Any]]] | None = None, hashtags: dict[str, list[dict[str, Any]]] | None = None,
                 reels: list[dict[str, Any]] | None = None, price: float = 0.0026) -> None:
        self.budget, self.raw_profiles, self.price = budget, profiles, price
        self.raw_posts, self.raw_search, self.raw_tags, self.raw_reels = posts or [], search or {}, hashtags or {}, reels or []
        self.calls: list[tuple[str, Any]] = []

    def price_per_item(self, op: str) -> tuple[float, float]:
        return self.price, 0.0

    fatal: Exception | None = None

    def _allowed(self, op: str, n_wanted: int) -> int:
        if self.fatal:
            raise self.fatal
        allowed = self.budget.affordable_items(self.price, 0.0, n_wanted)
        if allowed <= 0:
            raise BudgetExhausted(op)
        return allowed

    def _charge(self, op: str, n_wanted: int, n_got: int) -> int:
        got = min(self._allowed(op, n_wanted), n_got)
        self.budget.record(SubRun(op, None, got, got * self.price, "SUCCEEDED"))
        return got

    async def profiles(self, usernames: list[str]) -> SourceResult[Profile]:
        allowed = self._allowed("profiles", len(usernames))
        sent = usernames[:allowed]  # like the real source: only what the budget allows is requested
        self.calls.append(("profiles", list(sent)))
        found = [self.raw_profiles[u] for u in sent if u in self.raw_profiles]
        self.budget.record(SubRun("profiles", None, len(found), len(found) * self.price, "SUCCEEDED"))
        items = [p for p in (to_profile(r) for r in found) if p]
        got = {p.username for p in items}
        return SourceResult(items=items, missing=[u for u in sent if u not in got], truncated_by_budget=allowed < len(usernames))

    async def posts(self, username: str, max_items: int) -> SourceResult[Post]:
        self.calls.append(("posts", username))
        n = self._charge("posts", max_items, len(self.raw_posts))
        return SourceResult(items=[p for p in (to_post(r) for r in self.raw_posts[:n]) if p])

    async def reels_by_url(self, urls: list[str]) -> SourceResult[Post]:
        self.calls.append(("reels", list(urls)))
        n = self._charge("reels", len(urls), len(self.raw_reels))
        return SourceResult(items=[p for p in (to_post(r) for r in self.raw_reels[:n]) if p])

    async def search_users(self, keyword: str, max_items: int) -> SourceResult[Profile]:
        self.calls.append(("search", keyword))
        raw = self.raw_search.get(keyword, [])[:max_items]
        n = self._charge("search", max_items, len(raw))
        return SourceResult(items=[p for p in (to_profile(r) for r in raw[:n]) if p])

    async def hashtag_posts(self, tag: str, max_items: int) -> SourceResult[Post]:
        self.calls.append(("hashtag", tag))
        raw = self.raw_tags.get(tag, [])[:max_items]
        n = self._charge("hashtag", max_items, len(raw))
        return SourceResult(items=[p for p in (to_post(r) for r in raw[:n]) if p])


def make_ctx(inp: dict[str, Any], source_kwargs: dict[str, Any], *, budget_usd: float | None = None,
             site_contacts: dict[str, Contacts] | None = None) -> tuple[RunContext, FakeSource, list[dict[str, Any]]]:
    run_input = RunInput.model_validate({"maxBudgetUsd": budget_usd or 5.0, **inp})
    budget = Budget(max_usd=run_input.max_budget_usd, memory_mb=0)  # memory 0 -> no compute drift in tests
    src = FakeSource(budget, **source_kwargs)
    out: list[dict[str, Any]] = []

    async def push(item: dict[str, Any]) -> None:
        out.append(item)

    async def media(posts: list[Post]) -> tuple[dict[str, list[str]], dict[str, list[str]], list[str]]:
        keys = {p.id: [f"m-{p.id}-{m.index}.jpg" for m in p.media] for p in posts}
        return keys, {k: [f"https://kv/{x}" for x in v] for k, v in keys.items()}, []

    async def scan(url: str) -> Contacts:
        return (site_contacts or {}).get(url, Contacts())

    ctx = RunContext(run_input, src, budget, Summary(run_input.mode, budget), push, media, scan, media_store_id="kv1")
    return ctx, src, out
