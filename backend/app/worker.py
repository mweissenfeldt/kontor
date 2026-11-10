"""Background worker: processes the sync queue and advances reminders once a day.

Runs as a daemon thread inside the backend container when KONTOR_WORKER_ENABLED
is set. n8n can trigger the same work via POST /api/integrations/run.
"""

import logging
import threading
from datetime import date

from app.config import get_settings
from app.db import SessionLocal
from app.services import sync

log = logging.getLogger("kontor.worker")


def run_once(refresh_day: list[date | None]) -> dict:
    """One pass; `refresh_day` remembers when reminders were last refreshed."""
    with SessionLocal() as db:
        if refresh_day[0] != date.today():
            sync.refresh_reminders(db)
            refresh_day[0] = date.today()
        return sync.process(db, sync.clients_from_settings())


def start() -> threading.Event | None:
    settings = get_settings()
    if not settings.worker_enabled:
        return None
    stop = threading.Event()
    refresh_day: list[date | None] = [None]

    def loop() -> None:
        while not stop.is_set():
            try:
                result = run_once(refresh_day)
                if result["done"] or result["failed"]:
                    log.info("sync: %s", result)
            except Exception:  # noqa: BLE001 - keep the worker alive
                log.exception("sync run failed")
            stop.wait(settings.worker_interval_seconds)

    threading.Thread(target=loop, name="kontor-sync", daemon=True).start()
    log.info("sync worker started (every %ss)", settings.worker_interval_seconds)
    return stop
