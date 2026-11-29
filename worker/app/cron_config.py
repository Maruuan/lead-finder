"""RQ cron schedule (scheduler service). Retention purge is added in Phase 9."""

from rq import cron

from app.maintenance import reap_stuck_jobs

cron.register(reap_stuck_jobs, "default", interval=300, name="reap_stuck_jobs")
