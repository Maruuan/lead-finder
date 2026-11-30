"""Source backed by the official Apify Instagram actors (logged-out scraping only).

Input field names verified against each actor's published input schema on
2026-11-30 (docs/upstream-schemas.md).
"""

from __future__ import annotations

from src.models import Post, Profile, normalize_username
from src.normalize import to_post, to_profile
from src.sources.runner import ActorRunner

PROFILE = "apify/instagram-profile-scraper"
POSTS = "apify/instagram-post-scraper"
REELS = "apify/instagram-reel-scraper"
SEARCH = "apify/instagram-search-scraper"
HASHTAG = "apify/instagram-hashtag-scraper"

PROFILE_BATCH = 50


class ApifyOfficialSource:
    def __init__(self, runner: ActorRunner, post_detail_level: str = "detailedData") -> None:
        self.runner = runner
        self.post_detail_level = post_detail_level

    async def get_profiles(self, usernames: list[str]) -> list[Profile]:
        out: list[Profile] = []
        for i in range(0, len(usernames), PROFILE_BATCH):
            batch = usernames[i : i + PROFILE_BATCH]
            items = await self.runner.run(PROFILE, {"usernames": batch}, {"profile": len(batch)})
            out.extend(p for p in (to_profile(x) for x in items) if p)
        return out

    async def get_posts(self, username: str, limit: int) -> list[Post]:
        events = {"post": limit}
        if self.post_detail_level == "detailedData":
            events["post-details"] = limit
        items = await self.runner.run(
            POSTS,
            {
                "username": [username],
                "resultsLimit": limit,
                "dataDetailLevel": self.post_detail_level,
            },
            events,
        )
        return [p for p in (to_post(x) for x in items) if p]

    async def get_reels(self, username: str, limit: int) -> list[Post]:
        items = await self.runner.run(
            REELS,
            {"username": [username], "resultsLimit": limit},
            {"reel": limit, "actor-start": 1},
        )
        return [p for p in (to_post(x) for x in items) if p]

    async def search_accounts(self, query: str, limit: int) -> list[Profile]:
        items = await self.runner.run(
            SEARCH,
            {"search": query, "searchType": "user", "searchLimit": limit},
            {"result": limit},
        )
        return [p for p in (to_profile(x) for x in items) if p]

    async def hashtag_post_owners(self, hashtag: str, limit: int) -> list[str]:
        items = await self.runner.run(
            HASHTAG,
            {"hashtags": [hashtag], "resultsType": "posts", "resultsLimit": limit},
            {"result": limit},
        )
        owners = [
            normalize_username(str(x["ownerUsername"])) for x in items if x.get("ownerUsername")
        ]
        return list(dict.fromkeys(owners))
