"""Phase 1 smoke-test job: proves web → worker-api → RQ → worker → Postgres."""

import socket
import time
from typing import Any

from app.jobs.context import JobContext


def run(ctx: JobContext) -> dict[str, Any]:
    for step in range(1, 4):
        ctx.progress(step * 25, f"Ping step {step}/3")
        time.sleep(0.3)
    return {"pong": True, "worker": socket.gethostname()}
