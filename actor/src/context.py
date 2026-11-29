"""Everything a mode needs, injected so modes are testable without the Apify platform."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from src.budget import Budget
from src.config import RunInput
from src.detect import Contacts
from src.models import Post
from src.output import Summary
from src.sources.base import Source

PushFn = Callable[[dict[str, Any]], Awaitable[None]]
# posts -> ({post_id: [keys]}, {post_id: [urls]}, errors)
MediaFn = Callable[[list[Post]], Awaitable[tuple[dict[str, list[str]], dict[str, list[str]], list[str]]]]
ScanFn = Callable[[str], Awaitable[Contacts]]


@dataclass
class RunContext:
    inp: RunInput
    source: Source
    budget: Budget
    summary: Summary
    push: PushFn
    download_media: MediaFn
    scan_website: ScanFn
    media_store_id: str | None = None
    stopped: bool = False  # set on ABORTING
    pushed: set[str] = field(default_factory=set)

    async def emit(self, item: dict[str, Any]) -> None:
        await self.push(item)
        self.pushed.add(item["username"])
        self.summary.inc("output")
