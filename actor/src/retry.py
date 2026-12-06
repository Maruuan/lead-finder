from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

log = logging.getLogger(__name__)


class FatalSourceError(Exception):
    """Configuration problems (auth, invalid sub-actor input): retrying can't help, fail the run."""


async def with_retries[T](fn: Callable[[], Awaitable[T]], *, what: str, attempts: int = 3, base_delay: float = 2.0) -> T:
    """Exponential backoff with jitter for transient errors. Re-raises the last error."""
    for i in range(1, attempts + 1):
        try:
            return await fn()
        except FatalSourceError:
            raise
        except Exception as e:
            if i == attempts:
                raise
            delay = base_delay * 2 ** (i - 1) * (0.75 + random.random() / 2)
            log.warning("%s failed (attempt %d/%d): %s — retrying in %.1fs", what, i, attempts, e, delay)
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")
