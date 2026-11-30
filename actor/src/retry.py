"""Async retry with exponential backoff and jitter (spec §5.5)."""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

from src.budget import BudgetExceeded

log = logging.getLogger(__name__)


class PermanentError(Exception):
    """Not worth retrying (bad input, not found, aborted by budget)."""


async def with_retries[T](
    fn: Callable[[], Awaitable[T]],
    *,
    what: str,
    attempts: int = 3,
    base_delay_s: float = 2.0,
    max_delay_s: float = 30.0,
) -> T:
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except (BudgetExceeded, PermanentError):
            raise
        except Exception as exc:
            if attempt == attempts:
                raise
            delay = min(max_delay_s, base_delay_s * 2 ** (attempt - 1)) * (0.5 + random.random())  # noqa: S311
            log.warning(
                "%s failed (attempt %d/%d): %s; retrying in %.1fs",
                what,
                attempt,
                attempts,
                exc,
                delay,
            )
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")
