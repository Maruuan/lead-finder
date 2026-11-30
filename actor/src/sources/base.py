"""The `Source` interface (spec §5.1).

Every data step goes through this protocol and returns normalized records, so
an in-house scraper (Crawlee + residential proxy) can replace any method later
without touching the modes or the actor's input/output contract.
"""

from __future__ import annotations

from typing import Protocol

from src.models import Post, Profile


class Source(Protocol):
    async def get_profiles(self, usernames: list[str]) -> list[Profile]:
        """Full public profiles incl. related profiles and ~12 latest posts."""
        ...

    async def get_posts(self, username: str, limit: int) -> list[Post]:
        """Feed posts with full metrics and media URLs (images, carousels, videos)."""
        ...

    async def get_reels(self, username: str, limit: int) -> list[Post]:
        """Reels with play counts. Used only to fill metrics missing from get_posts."""
        ...

    async def search_accounts(self, query: str, limit: int) -> list[Profile]:
        """Accounts matching a keyword (Instagram user search)."""
        ...

    async def hashtag_post_owners(self, hashtag: str, limit: int) -> list[str]:
        """Usernames of accounts posting recently under a hashtag."""
        ...
