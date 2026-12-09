"""Runs catalogue collections in the background and on a schedule.

The scheduler is started only by run.py (the real server), never by tests or scripts.
It checks once an hour whether an enabled source is due (catalog.refresh_days) and
collects it in a background thread with its own database connection.
"""
from __future__ import annotations

import logging
import threading
import time

from flask import Flask

from backend.database.db import connect
from backend.models import settings
from backend.services import catalog_service
from backend.utils.http_fetch import PoliteFetcher

log = logging.getLogger(__name__)
CHECK_EVERY_SECONDS = 3600
FIRST_CHECK_AFTER_SECONDS = 120
_lock = threading.Lock()          # one collection at a time in this process (politeness)


def make_fetcher(app: Flask, conn) -> PoliteFetcher:
    factory = app.config.get("CATALOG_FETCHER_FACTORY")
    if factory is not None:
        return factory()
    return PoliteFetcher(delay=max(1.0, float(settings.get(conn, "catalog.request_delay_seconds"))))


def _work(app: Flask, run_id: int) -> None:
    conn = connect(app.config["DATABASE_PATH"], create=False)
    try:
        with _lock:
            catalog_service.execute_run(conn, run_id, fetcher=make_fetcher(app, conn))
    finally:
        conn.close()


def run_now(app: Flask, conn, source: str, *, trigger: str, user_id: int | None) -> int:
    """Start a collection; returns its run id at once (the work continues in the background).
    With CATALOG_SYNC (tests) the work is done before returning."""
    run_id = catalog_service.start_run(conn, source, trigger=trigger, user_id=user_id)
    if app.config.get("CATALOG_SYNC"):
        _work(app, run_id)
    else:
        threading.Thread(target=_work, args=(app, run_id), name=f"catalog-{source}-{run_id}", daemon=True).start()
    return run_id


def check_schedule(app: Flask) -> list[int]:
    """Start every due source (one after another, in this thread). Returns the run ids started."""
    conn = connect(app.config["DATABASE_PATH"], create=False)
    started = []
    try:
        for source in catalog_service.due_sources(conn):
            run_id = catalog_service.start_run(conn, source, trigger="schedule", user_id=None)
            started.append(run_id)
            with _lock:
                catalog_service.execute_run(conn, run_id, fetcher=make_fetcher(app, conn))
    finally:
        conn.close()
    return started


def start_scheduler(app: Flask) -> threading.Thread:
    conn = connect(app.config["DATABASE_PATH"], create=False)
    try:
        catalog_service.mark_interrupted(conn)
    finally:
        conn.close()

    def loop():
        time.sleep(FIRST_CHECK_AFTER_SECONDS)
        while True:
            try:
                started = check_schedule(app)
                if started:
                    log.info("catalogue: scheduled collection(s) finished: %s", started)
            except Exception:  # noqa: BLE001 (keep the scheduler alive; the error is logged)
                log.exception("catalogue scheduler check failed")
            time.sleep(CHECK_EVERY_SECONDS)

    t = threading.Thread(target=loop, name="catalog-scheduler", daemon=True)
    t.start()
    log.info("catalogue: scheduler started (checks hourly; refresh interval set on the Course catalogue page)")
    return t
