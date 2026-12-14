"""v2 recommendations per subject: Run (propose), Publish, Rerun and Decline (faculty and admin).

Run recomputes the six features for the subject (kb_service) and proposes, for each enrolled student, the best
matched external course plus two alternatives. Courses the student asked to change away from, or that faculty
declined for that student, are left out of later rounds. A student who accepted a course is locked and skipped
(only an admin can change an accepted course; that flow belongs to the student PR).

Confidence (0-100) says how solid the data is: 60% data completeness (share of the six features that exist) and
40% the margin between the best and the second-best course. It is not a probability.
"""
from __future__ import annotations

import json
import sqlite3

from backend.database.db import transaction
from backend.models import syllabus as syllabus_model
from backend.services import course_match_service, kb_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found

OPEN = ("proposed", "published", "accepted")
STATUSES = ("proposed", "published", "accepted", "change_requested", "declined", "superseded")
REASON_MAX = 1000


def confidence(best: dict, second: dict | None) -> int:
    complete = float(best.get("completeness") or 0)
    if second is None or not best.get("score"):
        margin = 0.5                       # nothing to compare against: neither sure nor unsure
    else:
        margin = max(0.0, min(1.0, (best["score"] - (second.get("score") or 0)) / best["score"]))
    return int(round(100 * (0.6 * complete + 0.4 * margin)))


def _event(conn, rec_id: int, event: str, actor_id: int | None, reason: str | None = None) -> None:
    conn.execute("INSERT INTO recommendation_events (recommendation_id, event, actor_id, reason) VALUES (?, ?, ?, ?)",
                 (rec_id, event, actor_id, reason))


def _reason(data: dict) -> str | None:
    r = data.get("reason") if isinstance(data, dict) else None
    if r is not None and not isinstance(r, str):
        raise ServiceError("validation", "Reason must be text.", 400, "reason")
    r = " ".join((r or "").split()) or None
    if r and len(r) > REASON_MAX:
        raise ServiceError("validation", f"Reason must be at most {REASON_MAX} characters.", 400, "reason")
    return r


def _ids(data: dict, field: str) -> list[int] | None:
    v = data.get(field) if isinstance(data, dict) else None
    if v is None:
        return None
    if not isinstance(v, list) or any(isinstance(i, bool) or not isinstance(i, int) or i < 1 for i in v):
        raise ServiceError("validation", f"{field} must be a list of ids.", 400, field)
    return list(dict.fromkeys(v))


# ---------------------------------------------------------------- run / rerun
def run(conn, course_id: int, data: dict, *, user, embedder, vision=None) -> dict:
    c = course_match_service.require_course(conn, user, course_id)
    only = _ids(data or {}, "student_ids")
    enrolled = {r["id"]: r for r in kb_service._students(conn, course_id)}
    if only is not None:
        unknown = [i for i in only if i not in enrolled]
        if unknown:
            raise ServiceError("validation", f"{len(unknown)} of the chosen students are not enrolled in this course.",
                               400, "student_ids")
    kb_service.compute_for_course(conn, course_id, user=user, embedder=embedder, vision=vision)

    options: dict[int, list[dict]] = {}
    for r in conn.execute(
            """SELECT f.*, n.title, n.external_id, n.provider FROM student_course_features f
               JOIN nptel_courses n ON n.id = f.nptel_course_id WHERE f.course_id = ? ORDER BY f.student_id, f.rank""",
            (course_id,)):
        options.setdefault(r["student_id"], []).append(dict(r))

    counts = {"proposed": 0, "locked": 0, "no_option": 0, "superseded": 0}
    with transaction(conn):
        for sid in (only if only is not None else list(enrolled)):
            open_rows = conn.execute(f"SELECT * FROM recommendations_v2 WHERE student_id = ? AND course_id = ? "
                                     f"AND status IN ({','.join('?' * len(OPEN))})", (sid, course_id, *OPEN)).fetchall()
            if any(r["status"] == "accepted" for r in open_rows):
                counts["locked"] += 1
                continue
            excluded = {r[0] for r in conn.execute(
                "SELECT nptel_course_id FROM recommendations_v2 WHERE student_id = ? AND course_id = ? "
                "AND status IN ('change_requested', 'declined')", (sid, course_id))}
            opts = [o for o in options.get(sid, []) if o["nptel_course_id"] not in excluded and o["score"] is not None]
            if not opts:
                counts["no_option"] += 1
                continue
            for r in open_rows:
                conn.execute("UPDATE recommendations_v2 SET status = 'superseded', decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
                             "WHERE id = ?", (r["id"],))
                _event(conn, r["id"], "superseded", user["id"], "A new round was run.")
                counts["superseded"] += 1
            rnd = (conn.execute("SELECT MAX(round) FROM recommendations_v2 WHERE student_id = ? AND course_id = ?",
                                (sid, course_id)).fetchone()[0] or 0) + 1
            best, rest = opts[0], opts[1:]
            alts = [{"nptel_course_id": o["nptel_course_id"], "title": o["title"], "external_id": o["external_id"],
                     "provider": o["provider"], "score": o["score"]} for o in rest[:2]]
            rid = conn.execute(
                "INSERT INTO recommendations_v2 (student_id, course_id, nptel_course_id, round, score, confidence, "
                "features_json, evidence_json, alternatives_json, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sid, course_id, best["nptel_course_id"], rnd, best["score"], confidence(best, rest[0] if rest else None),
                 best["features_json"], json.dumps({**json.loads(best["evidence_json"]), "completeness": best["completeness"],
                                                    "excluded": sorted(excluded)}),
                 json.dumps(alts), user["id"])).lastrowid
            _event(conn, rid, "proposed", user["id"])
            counts["proposed"] += 1
        log_event(conn, "v2_run", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={**counts, "only_students": len(only) if only is not None else None})
    return {"course_id": course_id, "code": c["code"], **counts}


# ---------------------------------------------------------------- publish / decline
def publish(conn, course_id: int, data: dict, *, user) -> dict:
    course_match_service.require_course(conn, user, course_id)
    ids = _ids(data or {}, "ids")
    everything = bool((data or {}).get("all"))
    if ids is None and not everything:
        raise ServiceError("validation", "Choose the recommendations to publish, or publish all proposed ones.", 400, "ids")
    rows = conn.execute("SELECT id, status FROM recommendations_v2 WHERE course_id = ? AND status = 'proposed'",
                        (course_id,)).fetchall()
    proposed = {r["id"] for r in rows}
    if ids is not None:
        bad = [i for i in ids if i not in proposed]
        if bad:
            raise ServiceError("conflict", f"{len(bad)} of the chosen recommendations are not proposed for this course "
                               "any more; reload and try again. Nothing was published.", 409, "ids")
        targets = ids
    else:
        targets = sorted(proposed)
    with transaction(conn):
        for rid in targets:
            conn.execute("UPDATE recommendations_v2 SET status = 'published', "
                         "published_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (rid,))
            _event(conn, rid, "published", user["id"])
        log_event(conn, "v2_published", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"published": len(targets)})
    return {"published": len(targets)}


def decline(conn, rec_id: int, data: dict, *, user) -> dict:
    r = conn.execute("SELECT * FROM recommendations_v2 WHERE id = ?", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    course_match_service.require_course(conn, user, r["course_id"])
    if r["status"] not in ("proposed", "published"):
        raise ServiceError("conflict", f"Only proposed or published recommendations can be declined (this one is "
                           f"{r['status'].replace('_', ' ')}).", 409)
    reason = _reason(data or {})
    with transaction(conn):
        conn.execute("UPDATE recommendations_v2 SET status = 'declined', reason = ?, "
                     "decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (reason, rec_id))
        _event(conn, rec_id, "declined", user["id"], reason)
        log_event(conn, "v2_declined", user_id=user["id"], entity_type="student", entity_id=r["student_id"],
                  details={"recommendation_id": rec_id, "course_id": r["course_id"]})
    return item(conn, rec_id)


# ---------------------------------------------------------------- reading
_SELECT = """SELECT r.*, s.roll_no, u.full_name AS student_name, c.code AS course_code, c.title AS course_title,
                    n.title AS external_title, n.external_id, n.provider, n.url,
                    (SELECT group_concat(fu.full_name, ', ') FROM faculty_courses fc JOIN faculty f ON f.id = fc.faculty_id
                       JOIN users fu ON fu.id = f.user_id WHERE fc.course_id = r.course_id) AS faculty_names
             FROM recommendations_v2 r JOIN students s ON s.id = r.student_id JOIN users u ON u.id = s.user_id
             JOIN courses c ON c.id = r.course_id JOIN nptel_courses n ON n.id = r.nptel_course_id"""


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["features"] = json.loads(d.pop("features_json"))
    d["evidence"] = json.loads(d.pop("evidence_json"))
    d["alternatives"] = json.loads(d.pop("alternatives_json"))
    d["gaps_closed"] = [p["topic"] for p in d["evidence"].get("paths", [])]
    return d


def item(conn, rec_id: int) -> dict:
    r = conn.execute(_SELECT + " WHERE r.id = ?", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    return _row(r)


def _like(v: str | None) -> str | None:
    v = " ".join((v or "").split())[:100]
    return f"%{v}%" if v else None


def list_recommendations(conn, *, user, course_id: int | None = None, faculty: str | None = None,
                         student: str | None = None, usn: str | None = None, status: str | None = None,
                         history: bool = False) -> dict:
    where, params = [], []
    if user["role"] == "faculty":
        mine = syllabus_model.faculty_course_ids(conn, user["id"])
        if not mine:
            return {"items": [], "total": 0}
        where.append(f"r.course_id IN ({','.join('?' * len(mine))})")
        params += mine
    if course_id:
        where.append("r.course_id = ?")
        params.append(course_id)
    if status:
        if status not in STATUSES:
            raise ServiceError("validation", f"Status must be one of: {', '.join(STATUSES)}.", 400, "status")
        where.append("r.status = ?")
        params.append(status)
    elif not history:
        where.append("r.status <> 'superseded'")
    if (q := _like(faculty)):
        where.append("EXISTS (SELECT 1 FROM faculty_courses fc JOIN faculty f ON f.id = fc.faculty_id JOIN users fu "
                     "ON fu.id = f.user_id WHERE fc.course_id = r.course_id AND fu.full_name LIKE ?)")
        params.append(q)
    if (q := _like(student)):
        where.append("u.full_name LIKE ?")
        params.append(q)
    if (q := _like(usn)):
        where.append("s.roll_no LIKE ?")
        params.append(q)
    sql = _SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY c.code, s.roll_no, r.round DESC"
    items = [_row(r) for r in conn.execute(sql, params)]
    counts = {}
    for i in items:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    return {"items": items, "total": len(items), "by_status": counts}


def events(conn, rec_id: int, *, user) -> list[dict]:
    r = conn.execute("SELECT course_id FROM recommendations_v2 WHERE id = ?", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    course_match_service.require_course(conn, user, r["course_id"])
    return [dict(e) for e in conn.execute(
        "SELECT e.*, u.full_name AS actor_name FROM recommendation_events e LEFT JOIN users u ON u.id = e.actor_id "
        "WHERE e.recommendation_id = ? ORDER BY e.id", (rec_id,))]
