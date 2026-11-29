"""Typed access to the `settings` table (seeded by the web on first start)."""

from typing import Any

from app.db import session
from app.models import Setting


def get_setting(key: str, default: Any = None) -> Any:
    with session() as s:
        row = s.get(Setting, key)
        return default if row is None else row.value


def cache_window_days() -> int:
    return int(get_setting("cache_window_days", 7))


def budget() -> dict[str, float]:
    b = get_setting("budget", {}) or {}
    return {
        "monthly_cap_usd": float(b.get("monthly_cap_usd", 50)),
        "per_job_cap_usd": float(b.get("per_job_cap_usd", 5)),
        "confirm_above_usd": float(b.get("confirm_above_usd", 1)),
    }


def apify_prices() -> dict[str, Any]:
    return dict(get_setting("apify_prices", {}) or {})
