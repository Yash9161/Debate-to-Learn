"""Automated course-catalogue collection from official sites that allow it.

Sources were chosen after reading each site's robots.txt and terms (see EXCLUDED for the
ones left out and why). Every collected record keeps its source URL and collection date
and starts unverified; the recommendation engine shows it as "collected", which scores
below data checked by a person. Records entered by hand or imported from CSV are never
overwritten: the collector only fills their empty fields.

collect() is long-running (about one page per second); it commits as it goes, records
progress in catalog_runs and stops early when an admin asks it to.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Callable

from backend.database.db import transaction
from backend.models import settings
from backend.services import catalog_parsers as cp
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.utils.http_fetch import FetchError, PoliteFetcher

log = logging.getLogger(__name__)

SOURCES = {
    "nptel": {"label": "NPTEL", "provider": "NPTEL", "site": "nptel.ac.in", "list_url": "https://nptel.ac.in/courses",
              "licence": "CC BY-NC-SA", "has_outline": True,
              "basis": "robots.txt allows all crawling; content licensed CC BY-NC-SA; no clause against automated access found."},
    "ocw": {"label": "MIT OpenCourseWare", "provider": "MIT OpenCourseWare", "site": "ocw.mit.edu",
            "list_url": "https://ocw.mit.edu/sitemap.xml", "licence": "CC BY-NC-SA 4.0", "has_outline": False,
            "basis": "robots.txt allows all and publishes a sitemap; content licensed CC BY-NC-SA 4.0; no clause against automated access."},
}
EXCLUDED = [
    {"name": "edX", "reason": "Its terms of service (section 11.6) forbid spiders, robots, crawlers and data-mining tools."},
    {"name": "Coursera", "reason": "Its terms forbid text and data mining, and robots.txt blocks its API and search."},
    {"name": "Khan Academy", "reason": "It answers automated requests with a bot challenge; getting past that is not acceptable."},
    {"name": "SWAYAM", "reason": "Its terms of use could not be read; it is not collected until they are confirmed. "
                                 "NPTEL courses offered on SWAYAM are collected from nptel.ac.in."},
]
COURSE_FIELDS = ("title", "discipline", "institute", "instructor", "duration_weeks", "level", "prerequisites_text",
                 "url", "description", "language")
CONSECUTIVE_FORMAT_ERRORS_TO_ABORT = 20
STALE_RUN_HOURS = 12
PARTIAL_RETRY_HOURS = 1
FAILED_RETRY_HOURS = 24
NOW_SQL = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"


class StopRequested(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


# ---------------------------------------------------------------- upserts
def upsert_course(conn: sqlite3.Connection, data: dict, *, source: str, now: str, details: bool = False) -> str:
    """Returns 'added', 'updated', 'unchanged', 'filled' (hand-entered record: empty fields filled) or 'skipped'."""
    cfg = SOURCES[source]
    ext = data["external_id"]
    data = {k: _clean(data.get(k)) for k in COURSE_FIELDS if k in data}
    if data.get("duration_weeks") is not None and not 1 <= int(data["duration_weeks"]) <= 52:
        data["duration_weeks"] = None
    for k, limit in (("title", 300), ("description", 5000), ("prerequisites_text", 2000)):
        if data.get(k):
            data[k] = data[k][:limit]
    row = conn.execute("SELECT * FROM nptel_courses WHERE external_id = ?", (ext,)).fetchone()
    stamp = {"collected_at": now, **({"details_collected_at": now} if details else {})}
    if row is None:
        values = {k: v for k, v in data.items() if v is not None}
        values.update(external_id=ext, provider=cfg["provider"], source="import", collector=cfg["site"],
                      collected_from=data.get("url"), self_paced=1 if source == "ocw" else 0, **stamp)
        conn.execute(f"INSERT INTO nptel_courses ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                     tuple(values.values()))
        return "added"
    if row["collector"] is None:
        # Entered by hand or imported from a file: never overwrite, only fill what is empty.
        fill = {k: v for k, v in data.items() if v is not None and k != "title" and row[k] in (None, "")}
        if not fill:
            return "unchanged"
        conn.execute(f"UPDATE nptel_courses SET {', '.join(f'{k} = ?' for k in fill)}, "
                     f"updated_at = {NOW_SQL} WHERE id = ?", (*fill.values(), row["id"]))
        return "filled"
    change = {k: v for k, v in data.items() if v is not None and row[k] != v}   # never erase with a missing value
    sets = ", ".join(f"{k} = ?" for k in [*change, *stamp]) + (f", updated_at = {NOW_SQL}" if change else "")
    conn.execute(f"UPDATE nptel_courses SET {sets} WHERE id = ?", (*change.values(), *stamp.values(), row["id"]))
    return "updated" if change else "unchanged"


def replace_outline(conn: sqlite3.Connection, course_id: int, modules: list[dict], run: dict | None,
                    next_run: dict | None = None) -> None:
    """Weekly outline, current run and announced upcoming run of a collector-owned course, as read from its page."""
    if modules:
        keep = []
        for m in modules:
            cur = conn.execute("SELECT id, topics_text FROM nptel_modules WHERE course_id = ? AND COALESCE(week_no, 0) = ? "
                               "AND title = ?", (course_id, m["week_no"] or 0, m["title"])).fetchone()
            if cur is None:
                keep.append(conn.execute("INSERT INTO nptel_modules (course_id, week_no, title, topics_text) VALUES (?, ?, ?, ?)",
                                         (course_id, m["week_no"], m["title"], m["topics_text"])).lastrowid)
            else:
                keep.append(cur["id"])
                if cur["topics_text"] != m["topics_text"]:
                    conn.execute("UPDATE nptel_modules SET topics_text = ? WHERE id = ?", (m["topics_text"], cur["id"]))
        conn.execute(f"DELETE FROM nptel_modules WHERE course_id = ? AND id NOT IN ({','.join('?' for _ in keep)})",
                     (course_id, *keep))
    for r in (run, next_run):
        if r:
            conn.execute("""INSERT INTO nptel_runs (course_id, run_period, start_date, end_date, exam_date) VALUES (?, ?, ?, ?, ?)
                            ON CONFLICT (course_id, run_period) DO UPDATE SET start_date = excluded.start_date,
                            end_date = excluded.end_date, exam_date = excluded.exam_date""",
                         (course_id, r["run_period"], r["start_date"], r["end_date"], r["exam_date"]))


# ---------------------------------------------------------------- runs
class Run:
    def __init__(self, conn: sqlite3.Connection, run_id: int):
        self.conn, self.id = conn, run_id
        self.counts = {"pages_fetched": 0, "courses_seen": 0, "courses_added": 0, "courses_updated": 0, "details_fetched": 0}
        self.errors: list[dict] = []

    def error(self, url: str, reason: str) -> None:
        self.errors.append({"url": url, "reason": reason})
        log.warning("catalog %s: %s", url, reason)

    def save(self, **extra) -> None:
        with transaction(self.conn):
            sets = {**self.counts, "errors_json": json.dumps(self.errors[-200:]), **extra}
            self.conn.execute(f"UPDATE catalog_runs SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                              (*sets.values(), self.id))

    def check_stop(self) -> None:
        if self.conn.execute("SELECT stop_requested FROM catalog_runs WHERE id = ?", (self.id,)).fetchone()[0]:
            raise StopRequested()


def _count(run: Run, outcome: str) -> None:
    run.counts["courses_seen"] += 1
    if outcome == "added":
        run.counts["courses_added"] += 1
    elif outcome in ("updated", "filled"):
        run.counts["courses_updated"] += 1


# Only these pages have a course page the parsers can read (an NPTEL course that is new next semester links to its
# enrolment page on another site until it gets a course number; it has no page to read yet).
DETAIL_PAGE_PREFIX = {"nptel": cp.NPTEL_BASE + "/courses/", "ocw": cp.OCW_BASE + "/courses/"}


def _due_for_details(conn, source: str, max_age_days: int, now: datetime) -> list[sqlite3.Row]:
    cutoff = (now - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return conn.execute(
        """SELECT id, external_id, url FROM nptel_courses WHERE collector = ? AND hidden = 0
             AND (details_collected_at IS NULL OR details_collected_at < ?) AND substr(url, 1, ?) = ?
           ORDER BY details_collected_at IS NOT NULL, details_collected_at, id""",
        (SOURCES[source]["site"], cutoff, len(DETAIL_PAGE_PREFIX[source]), DETAIL_PAGE_PREFIX[source])).fetchall()


def _collect_nptel(conn, fetcher: PoliteFetcher, run: Run, *, max_details: int, max_age_days: int) -> None:
    listing = fetcher.get(SOURCES["nptel"]["list_url"])
    run.counts["pages_fetched"] += 1
    courses = cp.parse_nptel_catalogue(listing)
    now = _now()
    for i in range(0, len(courses), 200):
        with transaction(conn):
            for c in courses[i:i + 200]:
                _count(run, upsert_course(conn, c, source="nptel", now=now))
        run.save()
    _collect_details(conn, fetcher, run, "nptel", max_details=max_details, max_age_days=max_age_days,
                     parse=lambda page, row: cp.parse_nptel_course(page))


def _collect_ocw(conn, fetcher: PoliteFetcher, run: Run, *, max_details: int, max_age_days: int) -> None:
    urls = cp.parse_ocw_sitemap(fetcher.get(SOURCES["ocw"]["list_url"]))
    run.counts["pages_fetched"] += 1
    known = {r[0] for r in conn.execute("SELECT external_id FROM nptel_courses WHERE collector = ?", (SOURCES["ocw"]["site"],))}
    new = [u for u in urls if cp.ocw_external_id(u) not in known]
    due = [r["url"] for r in _due_for_details(conn, "ocw", max_age_days, datetime.now(timezone.utc))]
    todo = new + [u for u in due if u not in new]
    if max_details:
        todo = todo[:max_details]
    run.counts["courses_seen"] = len(urls)
    _walk(conn, fetcher, run, todo, lambda page, url: _store_ocw(conn, run, cp.parse_ocw_course(page, url)))


def _store_ocw(conn, run: Run, data: dict) -> None:
    with transaction(conn):
        outcome = upsert_course(conn, data, source="ocw", now=_now(), details=True)
    if outcome == "added":
        run.counts["courses_added"] += 1
    elif outcome in ("updated", "filled"):
        run.counts["courses_updated"] += 1


def _collect_details(conn, fetcher, run: Run, source: str, *, max_details: int, max_age_days: int, parse) -> None:
    rows = _due_for_details(conn, source, max_age_days, datetime.now(timezone.utc))
    if max_details:
        rows = rows[:max_details]
    by_url = {r["url"]: r for r in rows}

    def store(page: str, url: str) -> None:
        row = by_url[url]
        d = parse(page, row)
        with transaction(conn):
            fields = {k: d[k] for k in ("description", "prerequisites_text", "level", "language", "duration_weeks") if d.get(k)}
            upsert_course(conn, {"external_id": row["external_id"], **fields}, source=source, now=_now(), details=True)
            replace_outline(conn, row["id"], d["modules"], d["run"], d.get("next_run"))
    _walk(conn, fetcher, run, list(by_url), store)


def _walk(conn, fetcher: PoliteFetcher, run: Run, urls: list[str], store: Callable[[str, str], None]) -> None:
    format_errors = 0
    for n, url in enumerate(urls, 1):
        if n % 10 == 0:
            run.check_stop()
            run.save()
        try:
            page = fetcher.get(url)
            run.counts["pages_fetched"] += 1
            store(page, url)
            run.counts["details_fetched"] += 1
            format_errors = 0
        except cp.FormatChanged as exc:
            run.error(url, f"page format not recognised: {exc}")
            format_errors += 1
            if format_errors >= CONSECUTIVE_FORMAT_ERRORS_TO_ABORT:
                raise cp.FormatChanged(f"{format_errors} pages in a row could not be read; the site layout has probably "
                                       "changed. Stopped so that no wrong data is stored.") from None
        except FetchError as exc:
            run.error(url, exc.reason)


def start_run(conn, source: str, *, trigger: str, user_id: int | None) -> int:
    if source not in SOURCES:
        raise not_found("Catalogue source")
    with transaction(conn):
        _expire_stale(conn)
        if conn.execute("SELECT 1 FROM catalog_runs WHERE source = ? AND status = 'running'", (source,)).fetchone():
            raise ServiceError("already_running", f"A {SOURCES[source]['label']} collection is already running.", 409)
        run_id = conn.execute("INSERT INTO catalog_runs (source, trigger, started_by) VALUES (?, ?, ?)",
                              (source, trigger, user_id)).lastrowid
        log_event(conn, "catalog_collection_started", user_id=user_id, entity_type="catalog_run", entity_id=run_id,
                  details={"source": source, "trigger": trigger})
    return run_id


def execute_run(conn, run_id: int, *, fetcher: PoliteFetcher) -> dict:
    """Do the work of a started run. Never raises: the outcome is stored on the run."""
    row = conn.execute("SELECT * FROM catalog_runs WHERE id = ?", (run_id,)).fetchone()
    source = row["source"]
    run = Run(conn, run_id)
    max_details = int(settings.get(conn, "catalog.max_detail_pages_per_run"))
    max_age = int(settings.get(conn, "catalog.details_max_age_days"))
    status, message = "completed", None
    try:
        (_collect_nptel if source == "nptel" else _collect_ocw)(conn, fetcher, run, max_details=max_details, max_age_days=max_age)
        if run.errors:
            status, message = "partial", f"{len(run.errors)} page(s) could not be read; they are retried next time."
    except StopRequested:
        status, message = "partial", "Stopped by an admin; the rest is collected next time."
    except cp.FormatChanged as exc:
        status, message = "failed", f"Page format not recognised: {exc}"
    except FetchError as exc:
        status, message = "failed", f"Could not read {exc.url}: {exc.reason}"
    except Exception as exc:  # noqa: BLE001 (stored on the run, shown to the admin)
        log.exception("catalog run %s failed", run_id)
        status, message = "failed", f"Unexpected error: {exc.__class__.__name__}"
    run.save(status=status, message=message, finished_at=_now())
    with transaction(conn):
        log_event(conn, "catalog_collection_finished", user_id=row["started_by"], entity_type="catalog_run", entity_id=run_id,
                  details={"source": source, "status": status, **run.counts, "errors": len(run.errors)})
    return {"status": status, "message": message, **run.counts}


def _expire_stale(conn) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=STALE_RUN_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute("UPDATE catalog_runs SET status = 'partial', finished_at = ?, message = 'Interrupted (the app stopped while it ran); continues automatically.' "
                 "WHERE status = 'running' AND started_at < ?", (_now(), cutoff))


def mark_interrupted(conn) -> None:
    """Called once at app start: runs left 'running' by a previous process cannot still be running."""
    with transaction(conn):
        conn.execute("UPDATE catalog_runs SET status = 'partial', finished_at = ?, "
                     "message = 'Interrupted (the app stopped while it ran); continues automatically.' "
                     "WHERE status = 'running'", (_now(),))


def request_stop(conn, run_id: int, *, user_id: int) -> None:
    with transaction(conn):
        cur = conn.execute("UPDATE catalog_runs SET stop_requested = 1 WHERE id = ? AND status = 'running'", (run_id,))
        if cur.rowcount == 0:
            raise ServiceError("not_running", "That collection is not running.", 409)
        log_event(conn, "catalog_collection_stop_requested", user_id=user_id, entity_type="catalog_run", entity_id=run_id)


# ---------------------------------------------------------------- schedule
def due_sources(conn, now: datetime | None = None) -> list[str]:
    """Enabled sources to collect now, judged by the latest finished collection of each:
    none yet -> due; 'completed' -> after catalog.refresh_days; 'partial' (stopped, interrupted or some
    pages unreadable) -> after 1 hour, to continue with the rest; 'failed' -> after 24 hours."""
    days = int(settings.get(conn, "catalog.refresh_days"))
    if days <= 0:
        return []
    now = now or datetime.now(timezone.utc)
    wait = {"completed": timedelta(days=days), "partial": timedelta(hours=PARTIAL_RETRY_HOURS),
            "failed": timedelta(hours=FAILED_RETRY_HOURS)}
    out = []
    for src in settings.get(conn, "catalog.sources_enabled"):
        if src not in SOURCES:
            continue
        if conn.execute("SELECT 1 FROM catalog_runs WHERE source = ? AND status = 'running'", (src,)).fetchone():
            continue
        last = conn.execute("SELECT status, finished_at FROM catalog_runs WHERE source = ? AND finished_at IS NOT NULL "
                            "ORDER BY finished_at DESC, id DESC LIMIT 1", (src,)).fetchone()
        if last is None or last["finished_at"] < (now - wait[last["status"]]).strftime("%Y-%m-%dT%H:%M:%SZ"):
            out.append(src)
    return out


# ---------------------------------------------------------------- status and settings
def status(conn) -> dict:
    enabled = settings.get(conn, "catalog.sources_enabled")
    out = []
    for key, cfg in SOURCES.items():
        last = conn.execute("SELECT * FROM catalog_runs WHERE source = ? ORDER BY id DESC LIMIT 1", (key,)).fetchone()
        counts = conn.execute(
            """SELECT COUNT(*) AS courses, SUM(details_collected_at IS NOT NULL) AS with_details, SUM(hidden) AS hidden,
                      (SELECT COUNT(*) FROM nptel_modules m JOIN nptel_courses c2 ON c2.id = m.course_id
                       WHERE c2.collector = ?) AS modules
               FROM nptel_courses WHERE collector = ?""", (cfg["site"], cfg["site"])).fetchone()
        out.append({"key": key, **{k: cfg[k] for k in ("label", "site", "licence", "basis", "has_outline")},
                    "enabled": key in enabled, "courses": counts["courses"], "with_details": counts["with_details"] or 0,
                    "modules": counts["modules"], "hidden": counts["hidden"] or 0,
                    "last_run": _run_json(last) if last else None})
    runs = [_run_json(r) for r in conn.execute(
        "SELECT r.*, u.full_name AS started_by_name FROM catalog_runs r LEFT JOIN users u ON u.id = r.started_by "
        "ORDER BY r.id DESC LIMIT 20")]
    return {"sources": out, "excluded": EXCLUDED, "runs": runs, "settings": _settings(conn),
            "due": due_sources(conn),
            "note": "Collected courses are stored as unverified, with their source URL and date, and shown as "
                    "'collected' (not checked by a person). Hand-entered and CSV records are never overwritten."}


def _run_json(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["errors"] = json.loads(d.pop("errors_json") or "[]")[-20:]
    return d


def _settings(conn) -> dict:
    return {k.split(".", 1)[1]: settings.get(conn, k) for k in (
        "catalog.sources_enabled", "catalog.refresh_days", "catalog.request_delay_seconds",
        "catalog.details_max_age_days", "catalog.max_detail_pages_per_run")}


def update_settings(conn, data: dict, *, user_id: int) -> dict:
    from backend.services.fields import Field, FieldError, clean
    data = dict(data or {})
    srcs = data.pop("sources_enabled", None)
    v = clean({"refresh_days": Field("int", required=True, minimum=0, maximum=365, label="Refresh every (days)"),
               "request_delay_seconds": Field("float", required=True, minimum=1, maximum=60, label="Pause between requests"),
               "details_max_age_days": Field("int", required=True, minimum=1, maximum=365, label="Re-read course pages after"),
               "max_detail_pages_per_run": Field("int", required=True, minimum=0, maximum=100000,
                                                 label="Course pages per collection")}, data)
    if not isinstance(srcs, list) or any(s not in SOURCES for s in srcs):
        raise FieldError("sources_enabled", "Choose sources from the list.")
    with transaction(conn):
        for k, val in {**v, "sources_enabled": sorted(set(srcs))}.items():
            conn.execute("UPDATE config_settings SET value_json = ? WHERE key = ?", (json.dumps(val), f"catalog.{k}"))
        log_event(conn, "catalog_settings_changed", user_id=user_id, details={**v, "sources_enabled": sorted(set(srcs))})
    return status(conn)


def set_hidden(conn, course_id: int, hidden: bool, *, user_id: int) -> None:
    with transaction(conn):
        cur = conn.execute("UPDATE nptel_courses SET hidden = ? WHERE id = ?", (1 if hidden else 0, course_id))
        if cur.rowcount == 0:
            raise not_found("Course")
        log_event(conn, "course_hidden" if hidden else "course_unhidden", user_id=user_id, entity_type="nptel_course",
                  entity_id=course_id)


def public_summary(conn) -> dict:
    """Totals for the public landing page, straight from the database (hidden courses excluded)."""
    totals = conn.execute(
        """SELECT COUNT(*) AS courses, COALESCE(SUM(is_verified), 0) AS verified, MAX(collected_at) AS last_collected_at
           FROM nptel_courses WHERE hidden = 0""").fetchone()
    modules = conn.execute(
        """SELECT COUNT(*) FROM nptel_modules m JOIN nptel_courses c ON c.id = m.course_id WHERE c.hidden = 0""").fetchone()[0]
    sources = [{"provider": r["provider"], "courses": r["n"]} for r in conn.execute(
        "SELECT provider, COUNT(*) AS n FROM nptel_courses WHERE hidden = 0 GROUP BY provider ORDER BY n DESC, provider")]
    return {"courses": totals["courses"], "modules": modules, "verified": totals["verified"],
            "last_collected_at": totals["last_collected_at"], "sources": sources}
