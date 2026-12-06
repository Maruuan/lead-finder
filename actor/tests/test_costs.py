from types import SimpleNamespace

import pytest

from src.sources import apify_official as mod

pytestmark = pytest.mark.asyncio


def test_charged_usd_prefers_event_totals() -> None:
    run = SimpleNamespace(event_usage={"post": SimpleNamespace(event_total_usd=0.0085), "post-details": SimpleNamespace(event_total_usd=0.005)},
                          usage_total_usd=0.0)
    assert mod.charged_usd(run) == pytest.approx(0.0135)
    assert mod.charged_usd(SimpleNamespace(event_usage=None, usage_total_usd=0.0026)) == 0.0026


async def test_settled_cost_waits_for_charges_then_falls_back_to_worst_case() -> None:
    seq = [SimpleNamespace(event_usage=None, usage_total_usd=0), SimpleNamespace(event_usage=None, usage_total_usd=0.0135)]

    async def get_run(_id: str) -> object:
        return seq.pop(0) if seq else SimpleNamespace(event_usage=None, usage_total_usd=0)

    assert await mod.settled_cost("r1", 0.0, worst_case=0.02, delay_s=0, get_run=get_run) == (0.0135, "SUCCEEDED")
    cost, status = await mod.settled_cost("r2", 0.0, worst_case=0.02, delay_s=0, get_run=get_run)  # never shows: book worst case
    assert cost == 0.02 and "estimated" in status
    assert await mod.settled_cost("r3", 0.5, worst_case=0.02) == (0.5, "SUCCEEDED")
