"""worker: RQ worker process for all pipelines (queues: default, media, ai)."""

import logging

from rq import Worker

from app.config import get_settings
from app.health import this_worker_name
from app.logging_setup import configure_logging
from app.queues import QUEUE_NAMES, get_redis


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.secret_values())
    logging.getLogger("worker").info("starting", extra={"queues": QUEUE_NAMES})
    worker = Worker(list(QUEUE_NAMES), name=this_worker_name(), connection=get_redis())
    # with_scheduler: RQ's scheduler enqueues delayed/periodic jobs (retention purge, Phase 9).
    worker.work(with_scheduler=True, logging_level=settings.log_level.upper())


if __name__ == "__main__":
    main()
