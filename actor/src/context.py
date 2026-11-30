"""Everything a mode needs, injected so modes can be tested without Apify."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from src.budget import Budget
from src.media import MediaStore
from src.models import ActorInput
from src.sources.base import Source
from src.summary import RunSummary


@dataclass
class RunContext:
    inp: ActorInput
    source: Source
    budget: Budget
    summary: RunSummary
    push: Callable[[dict[str, Any]], Awaitable[None]]
    media_store: MediaStore | None = None
