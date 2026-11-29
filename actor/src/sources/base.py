"""The Source interface: every data-gathering step goes through it.

Today: ApifyOfficialSource (official Apify Instagram actors). Later: an in-house
Crawlee + residential-proxy implementation can replace any method without touching the
modes or the actor's input/output contract.

Every method receives `max_items` already sized by the Budget, and must not return more.
"""

from __future__ import annotations

from typing import Protocol

from src.models import Post, Profile, SourceResult


class Source(Protocol):
    def price_per_item(self, op: str) -> tuple[float, float]:
        """(per-item USD, fixed per-call USD) for op in: profiles, posts, reels, search, hashtag."""
        ...

    async def profiles(self, usernames: list[str]) -> SourceResult[Profile]:
        """Full public profiles, incl. related usernames and latest posts when available."""
        ...

    async def posts(self, username: str, max_items: int) -> SourceResult[Post]:
        """Newest posts (all formats) with metrics and media URLs."""
        ...

    async def reels_by_url(self, urls: list[str]) -> SourceResult[Post]:
        """Re-fetch specific reels (used when play counts are missing)."""
        ...

    async def search_users(self, keyword: str, max_items: int) -> SourceResult[Profile]:
        """Instagram user search for a keyword."""
        ...

    async def hashtag_posts(self, tag: str, max_items: int) -> SourceResult[Post]:
        """Recent posts for a hashtag (owner_username is set)."""
        ...
