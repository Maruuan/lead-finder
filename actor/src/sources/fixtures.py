"""Offline runner for local development and tests (no token, no cost).

Replays raw items shaped like the official actors' datasets from JSON files in a
directory (one file per actor, e.g. instagram-profile-scraper.json), filtered by
the same input fields the real actors take. Enabled only when the environment
variable IG_LEAD_FINDER_FIXTURES points at such a directory; never used on the
Apify platform unless set there explicitly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.budget import Budget
from src.models import normalize_username


class FixtureRunner:
    def __init__(self, directory: str | Path, budget: Budget) -> None:
        self.dir = Path(directory)
        self.budget = budget
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def _load(self, actor_id: str) -> list[dict[str, Any]]:
        path = self.dir / f"{actor_id.split('/')[-1]}.json"
        if not path.exists():
            return []
        data: list[dict[str, Any]] = json.loads(path.read_text())
        return data

    async def run(
        self, actor_id: str, run_input: dict[str, Any], events: dict[str, int]
    ) -> list[dict[str, Any]]:
        self.budget.reserve(actor_id, events)
        self.calls.append((actor_id, run_input))
        items = self._load(actor_id)
        name = actor_id.split("/")[-1]
        if name == "instagram-profile-scraper":
            wanted = {normalize_username(u) for u in run_input["usernames"]}
            items = [i for i in items if normalize_username(i.get("username", "")) in wanted]
        elif name in ("instagram-post-scraper", "instagram-reel-scraper"):
            wanted = {normalize_username(u) for u in run_input["username"]}
            items = [i for i in items if normalize_username(i.get("ownerUsername", "")) in wanted]
            items = items[: run_input.get("resultsLimit", len(items))]
        elif name == "instagram-search-scraper":
            q = run_input["search"].lower()
            items = [i for i in items if q in str(i.get("searchTerm", "")).lower()]
            items = items[: run_input.get("searchLimit", len(items))]
        elif name == "instagram-hashtag-scraper":
            tags = {t.lower() for t in run_input["hashtags"]}
            items = [i for i in items if str(i.get("queryTag", "")).lower() in tags]
            items = items[: run_input.get("resultsLimit", len(items))]
        # Charge what the real actor would bill for the items actually returned.
        billed = {
            e: min(n, len(items)) if e not in ("actor-start",) else n for e, n in events.items()
        }
        self.budget.record(actor_id, billed, None, run_id=None)
        return items
