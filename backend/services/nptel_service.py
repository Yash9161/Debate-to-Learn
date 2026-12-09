"""NPTEL courses, runs and modules: manual entry, import upserts, verification,
freshness and availability.

NPTEL data comes only from manual entry or file import (CLAUDE.md rule 2). Nothing
is fetched or invented. Freshness and availability are computed from stored dates.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date
from typing import Any

from backend.database.db import transaction
from backend.models import nptel as model
from backend.models import rows, settings
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.services.fields import CODE_PATTERN, Field, FieldError, clean

URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)

COURSE_FIELDS = {
    "external_id": Field("str", max_length=60, pattern=CODE_PATTERN, label="NPTEL course ID"),
    "title": Field("str", required=True, max_length=300, label="Title"),
    "discipline": Field("str", max_length=100, label="Discipline"),
    "institute": Field("str", max_length=200, label="Institute"),
    "instructor": Field("str", max_length=300, label="Instructor"),
    "duration_weeks": Field("int", minimum=1, maximum=52, label="Duration (weeks)"),
    "level": Field("str", max_length=60, label="Level"),
    "prerequisites_text": Field("str", max_length=2000, label="Prerequisites (as stated by NPTEL)"),
    "url": Field("str", max_length=500, label="URL"),
}
RUN_FIELDS = {
    "run_period": Field("str", required=True, max_length=40, label="Run / offering"),
    "start_date": Field("date", label="Start date"),
    "end_date": Field("date", label="End date"),
    "exam_date": Field("date", label="Exam date"),
}
MODULE_FIELDS = {
    "week_no": Field("int", minimum=1, maximum=52, label="Week"),
    "title": Field("str", required=True, max_length=300, label="Module title"),
    "topics_text": Field("str", max_length=2000, label="Module topics"),
}


def _check_url(values: dict) -> None:
    if values.get("url") and not URL_RE.match(values["url"]):
        raise FieldError("url", "URL must start with http:// or https://.")


def _check_run_dates(values: dict) -> None:
    s, e = values.get("start_date"), values.get("end_date")
    if s and e and s > e:
        raise FieldError("end_date", "End date must be on or after the start date.")


def _today() -> date:
    return date.today()


# ---------------------------------------------------------------- computed status
def freshness(course: sqlite3.Row | dict, max_age_days: int, today: date | None = None) -> dict:
    today = today or _today()
    last = course["last_verified_date"]
    if course["is_sample"]:
        return {"status": "sample", "label": "Sample (not real data)", "age_days": None}
    if not course["is_verified"] or not last:
        collected = _get(course, "collected_at")
        if collected:
            # Fetched automatically from the official page: fresher than unverified, but not checked by a person.
            age = (today - date.fromisoformat(collected[:10])).days
            src = _get(course, "collector") or "the official site"
            if age > max_age_days:
                return {"status": "stale", "label": f"Stale: collected from {src} {age} days ago", "age_days": age}
            return {"status": "collected", "label": f"Collected from {src} on {collected[:10]} (not checked by a person)",
                    "age_days": age}
        return {"status": "unverified", "label": "Not verified", "age_days": None}
    age = (today - date.fromisoformat(last)).days
    if age > max_age_days:
        return {"status": "stale", "label": f"Stale: verified {age} days ago", "age_days": age}
    return {"status": "verified", "label": f"Verified {last}", "age_days": age}


def _get(row, key):
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


def availability(runs: list, today: date | None = None, *, self_paced: bool = False) -> dict:
    """Derived only from stored run dates; 'unknown' when dates are missing. Self-paced courses
    (no fixed runs, e.g. MIT OpenCourseWare) can be started any time."""
    today = today or _today()
    iso = today.isoformat()
    if self_paced and not runs:
        return {"status": "self_paced", "label": "Self-paced: can start any time", "run_period": None}
    if not runs:
        return {"status": "unknown", "label": "No run data", "run_period": None}
    running = [r for r in runs if r["start_date"] and r["end_date"] and r["start_date"] <= iso <= r["end_date"]]
    if running:
        r = running[0]
        return {"status": "running", "label": f"Running ({r['run_period']}, ends {r['end_date']})", "run_period": r["run_period"]}
    upcoming = sorted((r for r in runs if r["start_date"] and r["start_date"] > iso), key=lambda r: r["start_date"])
    if upcoming:
        r = upcoming[0]
        return {"status": "upcoming", "label": f"Upcoming ({r['run_period']}, starts {r['start_date']})", "run_period": r["run_period"]}
    dated = [r for r in runs if r["end_date"] or r["start_date"]]
    if dated and all((r["end_date"] or r["start_date"]) < iso for r in dated) and len(dated) == len(runs):
        last = max(dated, key=lambda r: r["end_date"] or r["start_date"])
        return {"status": "ended", "label": f"No upcoming run (last: {last['run_period']})", "run_period": last["run_period"]}
    return {"status": "unknown", "label": "Run dates not recorded", "run_period": None}


def course_json(conn, c: sqlite3.Row, runs: list, *, max_age: int, detail: bool = False) -> dict:
    out = dict(c)
    out["freshness"] = freshness(c, max_age)
    out["availability"] = availability(runs, self_paced=bool(_get(c, "self_paced")))
    if detail:
        out["runs"] = [dict(r) for r in runs]
        out["modules"] = [dict(m) for m in model.modules(conn, c["id"])]
    return out


LIST_OMIT = ("description", "prerequisites_text")     # long texts: only in the course detail


def list_courses(conn, *, q: str | None, status: str | None, provider: str | None = None) -> list[dict]:
    max_age = int(settings.get(conn, "nptel.freshness_max_age_days"))
    by_course = model.runs_by_course(conn)
    items = []
    for c in model.list_courses(conn, q=q):
        if provider and c["provider"] != provider:
            continue
        item = course_json(conn, c, by_course.get(c["id"], []), max_age=max_age)
        for k in LIST_OMIT:
            item.pop(k, None)
        items.append(item)
    if status == "hidden":
        return [i for i in items if i["hidden"]]
    if status:
        items = [i for i in items if i["freshness"]["status"] == status or i["availability"]["status"] == status]
    return items


def course_detail(conn, course_id: int) -> dict:
    c = model.get_course(conn, course_id)
    if c is None:
        raise not_found("NPTEL course")
    return course_json(conn, c, model.runs(conn, course_id),
                       max_age=int(settings.get(conn, "nptel.freshness_max_age_days")), detail=True)


# ---------------------------------------------------------------- courses
def _course_conflict(exc: sqlite3.IntegrityError) -> ServiceError:
    if "UNIQUE" in str(exc):
        return FieldError("external_id", "Another NPTEL course already has this ID.")
    return ServiceError("conflict", str(exc), 409)


def create_course(conn, data: dict, *, user_id: int, source: str = "manual") -> int:
    values = clean(COURSE_FIELDS, data)
    _check_url(values)
    try:
        with transaction(conn):
            cid = rows.insert(conn, "nptel_courses", {**values, "source": source})
            log_event(conn, "nptel_course_created", user_id=user_id, entity_type="nptel_course", entity_id=cid,
                      details={"external_id": values.get("external_id"), "title": values["title"], "source": source})
    except sqlite3.IntegrityError as exc:
        raise _course_conflict(exc) from exc
    return cid


def update_course(conn, course_id: int, data: dict, *, user_id: int) -> None:
    if model.get_course(conn, course_id) is None:
        raise not_found("NPTEL course")
    values = clean(COURSE_FIELDS, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    if "title" in values and not values["title"]:
        raise FieldError("title", "Title is required.")
    _check_url(values)
    try:
        with transaction(conn):
            rows.update(conn, "nptel_courses", course_id, values)
            model.touch(conn, course_id)
            log_event(conn, "nptel_course_updated", user_id=user_id, entity_type="nptel_course", entity_id=course_id,
                      details={k: v for k, v in values.items() if v is not None})
    except sqlite3.IntegrityError as exc:
        raise _course_conflict(exc) from exc


def delete_course(conn, course_id: int, *, user_id: int) -> None:
    c = model.get_course(conn, course_id)
    if c is None:
        raise not_found("NPTEL course")
    try:
        with transaction(conn):
            rows.delete(conn, "nptel_courses", course_id)
            log_event(conn, "nptel_course_deleted", user_id=user_id, entity_type="nptel_course", entity_id=course_id,
                      details={"external_id": c["external_id"], "title": c["title"]})
    except sqlite3.IntegrityError as exc:
        raise ServiceError("in_use", "This NPTEL course is referenced by recommendations or feedback; it cannot be deleted.",
                           409) from exc


def _verification_date(raw: Any) -> str:
    if raw in (None, ""):
        return _today().isoformat()
    d = Field("date", label="Verification date")
    from backend.services.fields import clean_value
    value = clean_value("last_verified_date", d, raw)
    if value > _today().isoformat():
        raise FieldError("last_verified_date", "Verification date cannot be in the future.")
    if value < "2000-01-01":
        raise FieldError("last_verified_date", "Verification date is not plausible.")
    return value


def set_verification(conn, course_id: int, data: dict, *, user_id: int) -> None:
    """Mark a course as checked against the official NPTEL source on a date, or clear that mark."""
    c = model.get_course(conn, course_id)
    if c is None:
        raise not_found("NPTEL course")
    if not isinstance(data, dict) or not isinstance(data.get("verified"), bool):
        raise FieldError("verified", "'verified' must be true or false.")
    if data["verified"] and c["is_sample"]:
        raise ServiceError("invalid_request", "Sample records cannot be marked as verified.", 400)
    values = ({"is_verified": 1, "last_verified_date": _verification_date(data.get("last_verified_date"))}
              if data["verified"] else {"is_verified": 0})
    with transaction(conn):
        rows.update(conn, "nptel_courses", course_id, values)
        model.touch(conn, course_id)
        log_event(conn, "nptel_course_verification", user_id=user_id, entity_type="nptel_course", entity_id=course_id,
                  details=values)


# ---------------------------------------------------------------- runs & modules
def add_run(conn, course_id: int, data: dict, *, user_id: int) -> int:
    if model.get_course(conn, course_id) is None:
        raise not_found("NPTEL course")
    values = clean(RUN_FIELDS, data)
    _check_run_dates(values)
    try:
        with transaction(conn):
            rid = rows.insert(conn, "nptel_runs", {"course_id": course_id, **values})
            model.touch(conn, course_id)
            log_event(conn, "nptel_run_added", user_id=user_id, entity_type="nptel_course", entity_id=course_id,
                      details=values)
    except sqlite3.IntegrityError as exc:
        raise FieldError("run_period", "This course already has a run with that name.") from exc
    return rid


def update_run(conn, run_id: int, data: dict, *, user_id: int) -> None:
    existing = rows.get(conn, "nptel_runs", run_id)
    if existing is None:
        raise not_found("Run")
    values = clean(RUN_FIELDS, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    if "run_period" in values and not values["run_period"]:
        raise FieldError("run_period", "Run name is required.")
    _check_run_dates({**dict(existing), **values})
    try:
        with transaction(conn):
            rows.update(conn, "nptel_runs", run_id, values)
            model.touch(conn, existing["course_id"])
            log_event(conn, "nptel_run_updated", user_id=user_id, entity_type="nptel_course",
                      entity_id=existing["course_id"], details={"run_id": run_id, **values})
    except sqlite3.IntegrityError as exc:
        raise FieldError("run_period", "This course already has a run with that name.") from exc


def delete_run(conn, run_id: int, *, user_id: int) -> None:
    existing = rows.get(conn, "nptel_runs", run_id)
    if existing is None:
        raise not_found("Run")
    with transaction(conn):
        rows.delete(conn, "nptel_runs", run_id)
        model.touch(conn, existing["course_id"])
        log_event(conn, "nptel_run_deleted", user_id=user_id, entity_type="nptel_course",
                  entity_id=existing["course_id"], details={"run_period": existing["run_period"]})


def add_module(conn, course_id: int, data: dict, *, user_id: int) -> int:
    if model.get_course(conn, course_id) is None:
        raise not_found("NPTEL course")
    values = clean(MODULE_FIELDS, data)
    try:
        with transaction(conn):
            mid = rows.insert(conn, "nptel_modules", {"course_id": course_id, **values})
            model.touch(conn, course_id)
            log_event(conn, "nptel_module_added", user_id=user_id, entity_type="nptel_course", entity_id=course_id,
                      details={"week_no": values.get("week_no"), "title": values["title"]})
    except sqlite3.IntegrityError as exc:
        raise FieldError("title", "This course already has a module with that week and title.") from exc
    return mid


def update_module(conn, module_id: int, data: dict, *, user_id: int) -> None:
    existing = rows.get(conn, "nptel_modules", module_id)
    if existing is None:
        raise not_found("Module")
    values = clean(MODULE_FIELDS, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    if "title" in values and not values["title"]:
        raise FieldError("title", "Module title is required.")
    try:
        with transaction(conn):
            rows.update(conn, "nptel_modules", module_id, values)
            model.touch(conn, existing["course_id"])
            log_event(conn, "nptel_module_updated", user_id=user_id, entity_type="nptel_course",
                      entity_id=existing["course_id"], details={"module_id": module_id})
    except sqlite3.IntegrityError as exc:
        raise FieldError("title", "This course already has a module with that week and title.") from exc


def delete_module(conn, module_id: int, *, user_id: int) -> None:
    existing = rows.get(conn, "nptel_modules", module_id)
    if existing is None:
        raise not_found("Module")
    with transaction(conn):
        rows.delete(conn, "nptel_modules", module_id)
        model.touch(conn, existing["course_id"])
        log_event(conn, "nptel_module_deleted", user_id=user_id, entity_type="nptel_course",
                  entity_id=existing["course_id"], details={"title": existing["title"]})


# ---------------------------------------------------------------- import upserts (one row each)
IMPORT_COURSE_COLUMNS = {
    "nptel_course_id": "external_id", "title": "title", "discipline": "discipline", "institute": "institute",
    "instructor": "instructor", "duration_weeks": "duration_weeks", "level": "level",
    "prerequisites_text": "prerequisites_text", "url": "url",
}


def import_course_row(conn, r: dict, admin_id: int) -> dict:
    """Create or update one course (matched by NPTEL course ID), plus its run if given."""
    ext = (r.get("nptel_course_id") or "").strip()
    if not ext:
        raise FieldError("nptel_course_id", "NPTEL course ID is required.")
    payload = {field: r.get(col) for col, field in IMPORT_COURSE_COLUMNS.items() if col in r}
    values = clean(COURSE_FIELDS, payload, partial=True)
    if not values.get("title"):
        raise FieldError("title", "Title is required.")
    _check_url(values)

    sample = clean({"is_sample": Field("bool", label="is_sample")}, {"is_sample": r.get("is_sample") or "no"})["is_sample"]
    verified_raw = (r.get("verified") or "").strip()
    verified = clean({"verified": Field("bool", label="verified")}, {"verified": verified_raw})["verified"] if verified_raw else None
    vdate = (r.get("last_verified_date") or "").strip() or None
    if vdate:
        vdate = _verification_date(vdate)
    if verified == 1 and not vdate:
        raise FieldError("last_verified_date", "Give the date the course was checked when verified is yes.")
    if verified == 1 and sample:
        raise FieldError("verified", "Sample rows cannot be marked verified.")

    existing = model.course_by_external_id(conn, ext)
    action = "unchanged"
    if existing is None:
        insert = {**{k: v for k, v in values.items() if v is not None}, "external_id": ext, "source": "import",
                  "is_sample": sample, "is_verified": 1 if verified == 1 else 0,
                  "last_verified_date": vdate if verified == 1 else None}
        cid = rows.insert(conn, "nptel_courses", insert)
        action = "created"
    else:
        if existing["is_sample"] != sample:
            raise FieldError("is_sample", "The sample flag of an existing course cannot be changed by import.")
        cid = existing["id"]
        # Blank cells never erase stored values (a missing cell is not evidence the value changed).
        changes = {k: v for k, v in values.items() if k != "external_id" and v is not None and existing[k] != v}
        if verified is not None:
            if verified == 1 and (not existing["is_verified"] or existing["last_verified_date"] != vdate):
                changes.update({"is_verified": 1, "last_verified_date": vdate})
            elif verified == 0 and existing["is_verified"]:
                changes["is_verified"] = 0
        if changes:
            rows.update(conn, "nptel_courses", cid, changes)
            model.touch(conn, cid)
            action = "updated"

    run_period = (r.get("run_period") or "").strip()
    run_values = {k: r.get(k) for k in ("start_date", "end_date", "exam_date") if k in r}
    if run_period:
        rv = clean(RUN_FIELDS, {"run_period": run_period, **run_values})
        _check_run_dates(rv)
        run = model.run_by_period(conn, cid, run_period)
        if run is None:
            rows.insert(conn, "nptel_runs", {"course_id": cid, "is_sample": sample, **rv})
            action = "updated" if action == "unchanged" else action
        else:
            rchanges = {k: v for k, v in rv.items() if k != "run_period" and v is not None and run[k] != v}
            if rchanges:
                rows.update(conn, "nptel_runs", run["id"], rchanges)
                action = "updated" if action == "unchanged" else action
    elif any((v or "").strip() for v in run_values.values()):
        raise FieldError("run_period", "Give run_period when start, end or exam dates are filled.")

    if action != "unchanged":
        log_event(conn, f"nptel_course_{'created' if action == 'created' else 'updated'}", user_id=admin_id,
                  entity_type="nptel_course", entity_id=cid, details={"external_id": ext, "source": "import"})
    return {"action": action}


def import_module_row(conn, r: dict, admin_id: int) -> dict:
    ext = (r.get("nptel_course_id") or "").strip()
    if not ext:
        raise FieldError("nptel_course_id", "NPTEL course ID is required.")
    course = model.course_by_external_id(conn, ext)
    if course is None:
        raise FieldError("nptel_course_id", f"NPTEL course '{ext}' does not exist. Import the course first.")
    values = clean(MODULE_FIELDS, {"week_no": r.get("week_no"), "title": r.get("module_title"),
                                   "topics_text": r.get("module_topics")})
    existing = model.module_by_key(conn, course["id"], values.get("week_no"), values["title"])
    if existing is None:
        rows.insert(conn, "nptel_modules", {"course_id": course["id"], "is_sample": course["is_sample"], **values})
        action = "created"
    elif (existing["topics_text"] or None) != values.get("topics_text"):
        rows.update(conn, "nptel_modules", existing["id"], {"topics_text": values.get("topics_text")})
        action = "updated"
    else:
        action = "unchanged"
    if action != "unchanged":
        model.touch(conn, course["id"])
        log_event(conn, f"nptel_module_{'added' if action == 'created' else 'updated'}", user_id=admin_id,
                  entity_type="nptel_course", entity_id=course["id"], details={"title": values["title"], "source": "import"})
    return {"action": action}

