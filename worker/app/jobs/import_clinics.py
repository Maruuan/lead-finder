"""Job `import_clinics`: CSV text in params -> clinic records. The raw CSV is removed afterwards."""

import hashlib
from dataclasses import asdict
from typing import Any

from app.clinics.importer import import_csv
from app.db import session
from app.jobs.context import JobContext

MAX_BYTES = 5 * 1024 * 1024


def run(ctx: JobContext) -> dict[str, Any]:
    content = str(ctx.params.get("csv") or "")
    filename = str(ctx.params.get("filename") or "upload.csv")[:200]
    if not content:
        raise ValueError("The uploaded file was empty.")
    if len(content.encode()) > MAX_BYTES:
        raise ValueError("File too large (max 5 MB).")
    ctx.progress(10, f"Importing {filename}…")
    with session() as s:
        report = import_csv(s, content, filename=filename, actor=f"job:{ctx.job_id}")
    # Don't keep a second copy of possibly-personal data in the jobs table.
    ctx.update_params(csv=None, csv_sha256=hashlib.sha256(content.encode()).hexdigest(), csv_bytes=len(content.encode()))
    out = asdict(report)
    out["skipped"] = out["skipped"][:200]
    return out
