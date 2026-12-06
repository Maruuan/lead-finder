"""Fake Apify API for tests and offline demos (NOT used in production).

Implements only what ScraperClient calls, with the same paths/shapes as the real API
(docs.apify.com/api/openapi.json). Behaviour depends on the requested seedUsername:
  private_acc  -> no items, OUTPUT says skipped: private
  slow_acc     -> run-sync answers 408; the run finishes on the next status poll
  anything     -> success: 1 image, 1 carousel (2 slides), 1 reel (video + cover), hidden likes on one

Run:  uvicorn devtools.fake_apify:app --port 8099
"""

from __future__ import annotations

import base64
import itertools
import json
import struct
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

app = FastAPI(title="fake apify", docs_url=None, redoc_url=None)
_ids = itertools.count(1)
RUNS: dict[str, dict[str, Any]] = {}
DATASETS: dict[str, list[dict[str, Any]]] = {}
KV: dict[str, dict[str, tuple[bytes, str]]] = {}
STATE: dict[str, Any] = {"requests": [], "webhooks": []}

MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64  # fake (not decodable) video


def png(rgb: tuple[int, int, int], size: int = 320) -> bytes:
    """Solid-colour PNG with a diagonal stripe, generated without any imaging library."""
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            c = (255, 255, 255) if abs(x - y) < 6 else rgb
            row += bytes(c)
        rows.append(bytes(row))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b"")


COLORS = {"1001": (217, 119, 87), "1002": (88, 145, 196), "1003": (120, 170, 110), "pic": (60, 60, 70)}


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _post(pid: str, t: str, days: int, keys: list[str], likes: int | None, views: int | None = None) -> dict[str, Any]:
    return {
        "id": pid, "shortcode": f"SC{pid}", "type": t, "caption": f"Demo {t} post #bakery", "isPinned": False,
        "timestamp": (datetime.now(UTC) - timedelta(days=days)).isoformat(), "likes": likes, "comments": 12,
        "views": views, "locationName": "Dubai Marina", "url": f"https://www.instagram.com/p/SC{pid}/", "mediaKeys": keys, "mediaUrls": [],
    }


def _make_run(inp: dict[str, Any], base: str) -> dict[str, Any]:
    rid = f"run{next(_ids)}"
    ds, kv = f"ds_{rid}", f"kv_{rid}"
    user = str(inp.get("seedUsername") or "demo").lower()
    items: list[dict[str, Any]] = []
    output: dict[str, Any] = {"schemaVersion": "1.0", "mode": inp.get("mode"), "counts": {}, "skipped": {"byReason": {}, "items": []},
                              "errors": [], "abortedReason": None, "subActorCostUsd": 0.082, "subRuns": [{}, {}]}
    KV[kv] = {}
    if user == "private_acc":
        output["skipped"] = {"byReason": {"private": 1}, "items": [{"username": user, "reason": "private"}]}
    else:
        n = str(zlib.crc32(user.encode()) % 10**6)  # stable per account, unique across accounts (like real IG ids)
        media = {f"m-{p}{n}-{i}.{e}": (png(COLORS[p]) if e == "png" else MP4, "image/png" if e == "png" else "video/mp4")
                 for p, i, e in [("1001", 0, "png"), ("1002", 0, "png"), ("1002", 1, "png"), ("1003", 0, "mp4"), ("1003", 1, "png")]}
        KV[kv].update(media)
        items.append({
            "schemaVersion": "1.0", "username": user, "igId": f"ig_{user}", "fullName": user.replace("_", " ").title(),
            "bio": "Artisan bakery in Dubai 🇦🇪 hello@demo-bakery.ae", "followers": 12400, "following": 310, "postsCount": 812,
            "isBusiness": True, "isVerified": False, "category": "Bakery", "email": "hello@demo-bakery.ae", "phone": "+97143334444",
            "contactSources": ["email:bio", "phone:website"], "externalUrl": "https://demo-bakery.ae", "externalUrls": ["https://demo-bakery.ae"],
            "profilePicUrl": f"{base}/fake-cdn/{user}.jpg", "detectedRegion": "AE", "detectedLanguage": "en",
            "matchReasons": ["email:bio", "region:flag_emoji:AE", "language:en (bio+captions)"], "source": "input",
            "relatedUsernames": [], "mediaStoreId": kv, "actorRunId": rid, "scrapedAt": _now(),
            "posts": [
                _post(f"1003{n}", "reel", 1, [f"m-1003{n}-0.mp4", f"m-1003{n}-1.png"], 812, 15230),
                _post(f"1002{n}", "carousel", 3, [f"m-1002{n}-0.png", f"m-1002{n}-1.png"], None),
                _post(f"1001{n}", "image", 6, [f"m-1001{n}-0.png"], 240),
            ],
        })
    output["counts"] = {"output": len(items)}
    KV[kv]["OUTPUT"] = (json.dumps(output).encode(), "application/json")
    DATASETS[ds] = items
    run = {"id": rid, "status": "RUNNING" if user == "slow_acc" else "SUCCEEDED", "startedAt": _now(), "finishedAt": None,
           "defaultDatasetId": ds, "defaultKeyValueStoreId": kv, "usageTotalUsd": 0.004, "statusMessage": "", "polls": 0}
    RUNS[rid] = run
    return run


def _public(run: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in run.items() if k != "polls"}


def _auth(req: Request) -> JSONResponse | None:
    if req.headers.get("authorization", "") != "Bearer test-token":
        return JSONResponse({"error": {"type": "token-not-provided", "message": "Authentication token was not valid"}}, 401)
    return None


@app.post("/v2/actors/{actor}/run-sync-get-dataset-items")
async def run_sync(actor: str, req: Request) -> Response:
    if (bad := _auth(req)) is not None:
        return bad
    inp = await req.json()
    STATE["requests"].append({"endpoint": "run-sync", "actor": actor, "params": dict(req.query_params), "input": inp})
    run = _make_run(inp, str(req.base_url).rstrip("/"))
    if run["status"] != "SUCCEEDED":
        return JSONResponse({"error": {"type": "run-timeout", "message": "timeout"}}, 408)
    return JSONResponse(DATASETS[run["defaultDatasetId"]], 201)


@app.post("/v2/actors/{actor}/runs")
async def start(actor: str, req: Request) -> Response:
    if (bad := _auth(req)) is not None:
        return bad
    inp = await req.json()
    params = dict(req.query_params)
    STATE["requests"].append({"endpoint": "runs", "actor": actor, "params": params, "input": inp})
    if "webhooks" in params:
        STATE["webhooks"].append(json.loads(base64.b64decode(params["webhooks"])))
    run = _make_run(inp, str(req.base_url).rstrip("/"))
    run["status"] = "RUNNING"
    return JSONResponse({"data": _public(run)}, 201)


@app.get("/v2/actors/{actor}/runs")
async def list_runs(actor: str, req: Request) -> Response:
    if (bad := _auth(req)) is not None:
        return bad
    items = sorted(RUNS.values(), key=lambda r: r["startedAt"], reverse=True)[:10]
    return JSONResponse({"data": {"items": [_public(r) for r in items]}})


@app.get("/v2/actor-runs/{run_id}")
async def get_run(run_id: str, req: Request) -> Response:
    if (bad := _auth(req)) is not None:
        return bad
    run = RUNS.get(run_id)
    if run is None:
        return JSONResponse({"error": {"message": "not found"}}, 404)
    run["polls"] += 1
    if run["status"] == "RUNNING" and run["polls"] >= 3:  # finishes on the 3rd status check
        run["status"], run["finishedAt"] = "SUCCEEDED", _now()
    return JSONResponse({"data": _public(run)})


@app.get("/v2/datasets/{ds}/items")
async def items(ds: str, req: Request) -> Response:
    if (bad := _auth(req)) is not None:
        return bad
    off, lim = int(req.query_params.get("offset", 0)), int(req.query_params.get("limit", 1000))
    return JSONResponse(DATASETS.get(ds, [])[off: off + lim])


@app.get("/v2/key-value-stores/{store}/records/{key}")
async def record(store: str, key: str, req: Request) -> Response:
    if (bad := _auth(req)) is not None:
        return bad
    rec = KV.get(store, {}).get(key)
    if rec is None:
        return JSONResponse({"error": {"message": "record not found"}}, 404)
    return Response(rec[0], media_type=rec[1])


@app.get("/fake-cdn/{name}")
async def cdn(name: str) -> Response:
    return Response(png(COLORS["pic"], 150), media_type="image/png")


@app.get("/_state")
async def state() -> dict[str, Any]:
    return {"requests": STATE["requests"], "webhooks": STATE["webhooks"], "runs": list(RUNS)}
