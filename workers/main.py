"""Background worker: same image and domain code as the API, different entry point.

Jobs claim rows with FOR UPDATE SKIP LOCKED, so running several replicas is safe (QAS-11).
Run: python -m workers.main
"""

import logging
import signal
import time
from collections.abc import Callable

from prometheus_client import Counter, start_http_server

from services.booking.api import expire_pending
from services.notification.api import SmtpSender, deliver_due
from services.platform.clock import Clock, SystemClock
from services.platform.config import get_settings
from services.platform.db import session_factory
from services.platform.logging import configure_logging

log = logging.getLogger("unireserve.worker")

JOB_RUNS = Counter("unireserve_worker_job_runs_total", "Worker job runs", ["job", "result"])
JOB_ITEMS = Counter("unireserve_worker_job_items_total", "Items processed per job", ["job"])


def run_once(clock: Clock) -> None:
    settings = get_settings()
    factory = session_factory()
    sender = SmtpSender(settings.smtp_host, settings.smtp_port, settings.mail_from)
    jobs: dict[str, Callable[[], int]] = {
        "expire_pending": lambda: expire_pending(factory, clock.now()),
        "deliver_outbox": lambda: deliver_due(factory, sender, clock.now()),
    }
    for name, job in jobs.items():
        try:
            n = job()
        except Exception:
            JOB_RUNS.labels(name, "error").inc()
            log.exception("job failed", extra={"fields": {"job": name}})
        else:
            JOB_RUNS.labels(name, "ok").inc()
            JOB_ITEMS.labels(name).inc(n)
            if n:
                log.info("job done", extra={"fields": {"job": name, "items": n}})


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    start_http_server(9100)  # Prometheus metrics of the worker
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    clock = SystemClock()
    log.info("worker started", extra={"fields": {"interval": settings.worker_interval_seconds}})
    while not stopping:
        run_once(clock)
        time.sleep(settings.worker_interval_seconds)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
