"""Internal-only HTTP API (not published outside the compose network)."""

import hmac
import shutil
import uuid
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import ping_db
from app.enqueue import EnqueueError, enqueue_job
from app.log import setup_logging
from app.maintenance import resume_by_run_id
from app.queue import ping_redis

setup_logging(get_settings().log_level)
app = FastAPI(title="igl worker-api", docs_url=None, redoc_url=None, openapi_url=None)


def require_token(x_internal_token: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().internal_api_token
    if not x_internal_token or not hmac.compare_digest(x_internal_token, expected):
        raise HTTPException(status_code=401, detail="unauthorized")


@app.get("/health")
def health() -> JSONResponse:
    checks = {"db": ping_db(), "redis": ping_redis(), "ffmpeg": shutil.which("ffmpeg") is not None}
    ok = checks["db"] and checks["redis"]
    return JSONResponse({"status": "ok" if ok else "degraded", **checks}, status_code=200 if ok else 503)


@app.post("/jobs/{job_id}/enqueue", status_code=202, dependencies=[Depends(require_token)])
def enqueue(job_id: str) -> dict[str, str]:
    try:
        jid = uuid.UUID(job_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail="job not found") from e
    try:
        queue = enqueue_job(jid)
    except EnqueueError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    return {"status": "enqueued", "queue": queue}


@app.post("/apify/runs/{run_id}/finished", dependencies=[Depends(require_token)])
def apify_run_finished(run_id: str) -> dict[str, bool]:
    """Called by the web after it verified an Apify webhook. Safe to call twice."""
    if not run_id.isalnum() or len(run_id) > 40:
        raise HTTPException(status_code=400, detail="bad run id")
    return {"resumed": resume_by_run_id(run_id)}
