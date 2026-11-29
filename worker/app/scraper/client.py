"""ScraperClient: the ONLY way the app talks to Apify, and only to our own actor.

Endpoints follow Apify's OpenAPI spec (docs.apify.com/api/openapi.json, read 2026-11-29):
  POST /v2/actors/{id}/run-sync-get-dataset-items   small jobs (run must finish < 300 s, else 408)
  POST /v2/actors/{id}/runs                          large jobs (+ ad-hoc webhook)
  GET  /v2/actor-runs/{runId}?waitForFinish=60       status / polling fallback
  GET  /v2/actors/{id}/runs?desc=1                   recover a run started by run-sync
  GET  /v2/datasets/{id}/items                       results
  GET  /v2/key-value-stores/{id}/records/{key}       OUTPUT summary + downloaded media
POSTs that start runs are never blindly retried (a retry could start and pay for a 2nd run).
"""

from __future__ import annotations

import base64
import json
import logging
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import httpx

log = logging.getLogger(__name__)
SYNC_LIMIT_S = 300
TERMINAL = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}
WEBHOOK_EVENTS = ["ACTOR.RUN.SUCCEEDED", "ACTOR.RUN.FAILED", "ACTOR.RUN.ABORTED", "ACTOR.RUN.TIMED_OUT"]
WEBHOOK_SECRET_HEADER = "X-Apify-Webhook-Secret"


class ApifyError(Exception):
    def __init__(self, message: str, status_code: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class SyncTimeout(ApifyError):
    """run-sync hit Apify's 300 s limit; the run keeps going and can be picked up later."""


@dataclass
class SyncResult:
    items: list[dict[str, Any]]
    run: dict[str, Any] | None
    latency_ms: int


class ScraperClient:
    def __init__(self, token: str, actor_id: str, base_url: str = "https://api.apify.com", http: httpx.Client | None = None) -> None:
        if not token:
            raise ApifyError("APIFY_TOKEN is not set. Add it to .env (worker) and restart.")
        if not actor_id:
            raise ApifyError("APIFY_ACTOR_ID is not set (e.g. your-username/ig-lead-finder).")
        self.actor = actor_id.replace("/", "~")
        self.base = base_url.rstrip("/")
        self.http = http or httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0))
        self.headers = {"Authorization": f"Bearer {token}"}

    # ── low level ────────────────────────────────────────────────────────────
    def _send(self, method: str, path: str, *, retry: bool, timeout: float = 30.0, **kw: Any) -> httpx.Response:
        """`retry=False` (run-starting POSTs): only 429 is retried, because Apify rejected it before
        starting anything. A timeout or 5xx there may already have started a paid run."""
        attempts = 4
        for i in range(1, attempts + 1):
            try:
                r = self.http.request(method, self.base + path, headers=self.headers, timeout=timeout, **kw)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                if not retry or i == attempts:
                    raise ApifyError(f"{method} {path}: {type(e).__name__}", retryable=True) from e
                _backoff(i)
                continue
            if r.status_code < 400:
                return r
            if r.status_code == 408 and path.endswith("run-sync-get-dataset-items"):
                raise SyncTimeout("run-sync exceeded 300 s", 408)
            retryable = r.status_code == 429 or r.status_code >= 500
            if not (retryable and (retry or r.status_code == 429)) or i == attempts:
                raise ApifyError(f"{method} {path}: HTTP {r.status_code} {_msg(r)}", r.status_code, retryable)
            _backoff(i)
        raise AssertionError("unreachable")

    # ── runs ─────────────────────────────────────────────────────────────────
    def run_sync(self, run_input: dict[str, Any], *, max_charge_usd: float, timeout_s: int = 290) -> SyncResult:
        started = datetime.now().astimezone()
        t0 = time.monotonic()
        r = self._send(
            "POST", f"/v2/actors/{self.actor}/run-sync-get-dataset-items", retry=False, timeout=SYNC_LIMIT_S + 30,
            params={"timeout": timeout_s, "maxTotalChargeUsd": f"{max_charge_usd:.4f}", "clean": "true", "format": "json"},
            json=run_input,
        )
        items = [x for x in r.json() if isinstance(x, dict)]
        run_id = next((x.get("actorRunId") for x in items if x.get("actorRunId")), None)
        run = self.get_run(run_id) if run_id else self.find_recent_run(started)
        return SyncResult(items, run, int((time.monotonic() - t0) * 1000))

    def start(self, run_input: dict[str, Any], *, max_charge_usd: float, timeout_s: int = 3600,
              webhook_url: str | None = None, webhook_secret: str | None = None) -> dict[str, Any]:
        params: dict[str, str] = {"timeout": str(timeout_s), "maxTotalChargeUsd": f"{max_charge_usd:.4f}"}
        if webhook_url:
            params["webhooks"] = encode_webhooks(webhook_url, webhook_secret or "")
        r = self._send("POST", f"/v2/actors/{self.actor}/runs", retry=False, json=run_input, params=params)
        return dict(r.json()["data"])

    def get_run(self, run_id: str, wait_s: int = 0) -> dict[str, Any]:
        r = self._send("GET", f"/v2/actor-runs/{run_id}", retry=True, timeout=wait_s + 30, params={"waitForFinish": wait_s})
        return dict(r.json()["data"])

    def find_recent_run(self, started_after: datetime, *, terminal_only: bool = True) -> dict[str, Any] | None:
        """run-sync returns items only; recover the run (for cost + OUTPUT, or after a 408) by start time."""
        r = self._send("GET", f"/v2/actors/{self.actor}/runs", retry=True, params={"desc": "1", "limit": "10"})
        cutoff = started_after - timedelta(seconds=10)
        for run in r.json()["data"]["items"]:
            ts = datetime.fromisoformat(str(run["startedAt"]).replace("Z", "+00:00"))
            if ts >= cutoff and (run.get("status") in TERMINAL or not terminal_only):
                return self.get_run(str(run["id"]))
        return None

    # ── storages ─────────────────────────────────────────────────────────────
    def dataset_items(self, dataset_id: str, page: int = 1000) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        offset = 0
        while True:
            r = self._send("GET", f"/v2/datasets/{dataset_id}/items", retry=True,
                           params={"clean": "true", "format": "json", "offset": offset, "limit": page})
            batch = [x for x in r.json() if isinstance(x, dict)]
            out += batch
            if len(batch) < page:
                return out
            offset += page

    def kv_record(self, store_id: str, key: str) -> tuple[bytes, str]:
        r = self._send("GET", f"/v2/key-value-stores/{store_id}/records/{key}", retry=True, timeout=120, follow_redirects=True)
        return r.content, r.headers.get("content-type", "application/octet-stream").split(";")[0]

    def run_output(self, run: dict[str, Any]) -> dict[str, Any] | None:
        store = run.get("defaultKeyValueStoreId")
        if not store:
            return None
        try:
            body, _ = self.kv_record(str(store), "OUTPUT")
            data = json.loads(body)
            return data if isinstance(data, dict) else None
        except (ApifyError, ValueError) as e:
            log.warning("could not read OUTPUT of run %s: %s", run.get("id"), e)
            return None


def encode_webhooks(url: str, secret: str) -> str:
    hooks = [{
        "eventTypes": WEBHOOK_EVENTS,
        "requestUrl": url,
        "payloadTemplate": '{"eventType": {{eventType}}, "eventData": {{eventData}}, "resource": {{resource}}}',
        "headersTemplate": json.dumps({WEBHOOK_SECRET_HEADER: secret}),
    }]
    return base64.b64encode(json.dumps(hooks).encode()).decode()


def run_cost_usd(run: dict[str, Any] | None, output: dict[str, Any] | None) -> float | None:
    """Our actor's own charge (usageTotalUsd) + the sub-actor charges it recorded in OUTPUT."""
    if run is None:
        return None
    own = float(run.get("usageTotalUsd") or 0)
    subs = float((output or {}).get("subActorCostUsd") or 0)
    return own + subs


def _msg(r: httpx.Response) -> str:
    try:
        return str(r.json().get("error", {}).get("message", ""))[:300]
    except ValueError:
        return r.text[:300]


def _backoff(attempt: int) -> None:
    time.sleep(min(2**attempt * (0.75 + random.random() / 2), 30))
