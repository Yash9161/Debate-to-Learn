"""v2 recommendations per subject: Run (propose), Publish, Rerun and Decline (faculty and admin).

Run recomputes the six features for the subject (kb_service) and proposes, for each enrolled student, the best
matched external course plus two alternatives. Courses the student asked to change away from, or that faculty
declined for that student, are left out of later rounds. A student who accepted a course is locked and skipped
(only an admin can change an accepted course: admin_change below, enforced by triggers in migration 024).

Students see published rows for their own subjects and accept one (it is then locked) or ask for a change with a
reason. Faculty see open change requests in their Requests tab and rerun for that student.

Confidence (0-100) says how solid the data is: 60% data completeness (share of the six features that exist) and
40% the margin between the best and the second-best course. It is not a probability.
"""
from __future__ import annotations

import json
import sqlite3

from backend.database.db import transaction
from backend.models import syllabus as syllabus_model
from backend.ai import features as feat
from backend.services import course_match_service, kb_service, notification_service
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

    method = {"method": "fixed_weights"}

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
            conf, ranked = confidence(best, rest[0] if rest else None), method
            rid = conn.execute(
                "INSERT INTO recommendations_v2 (student_id, course_id, nptel_course_id, round, score, confidence, "
                "features_json, evidence_json, alternatives_json, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sid, course_id, best["nptel_course_id"], rnd, best["score"], conf,
                 best["features_json"], json.dumps({**json.loads(best["evidence_json"]), "completeness": best["completeness"],
                                                    "excluded": sorted(excluded), "ranked_by": ranked}),
                 json.dumps(alts), user["id"])).lastrowid
            _event(conn, rid, "proposed", user["id"])
            counts["proposed"] += 1
        log_event(conn, "v2_run", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={**counts, "only_students": len(only) if only is not None else None, **method})
    return {"course_id": course_id, "code": c["code"], **counts, "ranked_by": method["method"]}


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
            _notify_published(conn, rid)
        log_event(conn, "v2_published", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"published": len(targets)})
    return {"published": len(targets)}


def _notify_published(conn, rec_id: int) -> None:
    """Tell the student in their Notifications tab (once per recommendation)."""
    r = conn.execute("""SELECT s.user_id, c.code, c.title, n.title AS external_title FROM recommendations_v2 r
                        JOIN students s ON s.id = r.student_id JOIN courses c ON c.id = r.course_id
                        JOIN nptel_courses n ON n.id = r.nptel_course_id WHERE r.id = ?""", (rec_id,)).fetchone()
    notification_service.notify(
        conn, r["user_id"], f"New course recommended for {r['code']}",
        f"Your faculty recommend \"{r['external_title']}\" for {r['code']} {r['title']}. Open Subjects to see why, "
        "then accept it or ask for a different course.", link="/student/index.html#subjects", key=f"rec_published:{rec_id}")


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
                         history: bool = False, requests: bool = False) -> dict:
    where, params = [], []
    if requests:
        # the Requests tab: change requests that no newer round has answered yet
        status = "change_requested"
        where.append(f"NOT EXISTS (SELECT 1 FROM recommendations_v2 o WHERE o.student_id = r.student_id "
                     f"AND o.course_id = r.course_id AND o.status IN ({','.join('?' * len(OPEN))}))")
        params += OPEN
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


# ---------------------------------------------------------------- student: accept / request change
STUDENT_VISIBLE = ("published", "accepted", "change_requested")


def _student_id(conn, user) -> int:
    r = conn.execute("SELECT id FROM students WHERE user_id = ?", (user["id"],)).fetchone()
    if r is None:
        raise not_found("Student profile (ask an admin to create it)")
    return r["id"]


def _own(conn, rec_id: int, user) -> sqlite3.Row:
    """The student's own recommendation that has been shown to them; others look like unknown ids."""
    r = conn.execute("SELECT * FROM recommendations_v2 WHERE id = ?", (rec_id,)).fetchone()
    if r is None or r["student_id"] != _student_id(conn, user) or r["status"] not in STUDENT_VISIBLE + ("superseded",):
        raise not_found("Recommendation")
    if r["status"] == "superseded" and r["published_at"] is None:
        raise not_found("Recommendation")
    return r


def student_list(conn, *, user) -> dict:
    """The student's subjects: the published course waiting for an answer, the accepted (locked) course, and
    change requests that no newer round has answered yet."""
    sid = _student_id(conn, user)
    rows = conn.execute(
        _SELECT + f""" WHERE r.student_id = ? AND (r.status IN ('published', 'accepted') OR (r.status = 'change_requested'
            AND NOT EXISTS (SELECT 1 FROM recommendations_v2 o WHERE o.student_id = r.student_id AND o.course_id = r.course_id
                            AND o.status IN ({','.join('?' * len(OPEN))}))))
            ORDER BY c.code, r.round DESC""", (sid, *OPEN)).fetchall()
    items = []
    seen = set()
    for r in rows:
        d = _row(r)
        if r["status"] == "change_requested":
            if r["course_id"] in seen:
                continue
        seen.add(r["course_id"])
        d["locked"] = d["status"] == "accepted"
        items.append(d)
    return {"items": items, "pending": sum(1 for i in items if i["status"] == "published")}


def accept(conn, rec_id: int, *, user) -> dict:
    r = _own(conn, rec_id, user)
    if r["status"] != "published":
        raise ServiceError("conflict", "Only a published recommendation can be accepted"
                           + (" (you already accepted this one)." if r["status"] == "accepted" else "."), 409)
    with transaction(conn):
        conn.execute("UPDATE recommendations_v2 SET status = 'accepted', decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
                     "WHERE id = ?", (rec_id,))
        _event(conn, rec_id, "accepted", user["id"])
        log_event(conn, "v2_accepted", user_id=user["id"], entity_type="student", entity_id=r["student_id"],
                  details={"recommendation_id": rec_id, "course_id": r["course_id"], "nptel_course_id": r["nptel_course_id"]})
    return item(conn, rec_id)


def request_change(conn, rec_id: int, data: dict, *, user) -> dict:
    r = _own(conn, rec_id, user)
    if r["status"] != "published":
        raise ServiceError("conflict", "You can ask for a change only while the recommendation is waiting for your answer"
                           + (" (an accepted course is locked; message your faculty)." if r["status"] == "accepted" else "."), 409)
    reason = _reason(data or {})
    if not reason or len(reason) < 3:
        raise ServiceError("validation", "Tell your faculty why you want a different course.", 400, "reason")
    with transaction(conn):
        conn.execute("UPDATE recommendations_v2 SET status = 'change_requested', reason = ?, "
                     "decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (reason, rec_id))
        _event(conn, rec_id, "change_requested", user["id"], reason)
        log_event(conn, "v2_change_requested", user_id=user["id"], entity_type="student", entity_id=r["student_id"],
                  details={"recommendation_id": rec_id, "course_id": r["course_id"]})
        # a change request is a ticket (Yash, 2026-12-15): it goes to the subject's faculty, never to an admin
        c = conn.execute("SELECT code, title FROM courses WHERE id = ?", (r["course_id"],)).fetchone()
        ext = conn.execute("SELECT title FROM nptel_courses WHERE id = ?", (r["nptel_course_id"],)).fetchone()
        for f in conn.execute("SELECT DISTINCT f.user_id FROM faculty_courses fc JOIN faculty f ON f.id = fc.faculty_id "
                              "JOIN users u ON u.id = f.user_id WHERE fc.course_id = ? AND u.is_active = 1", (r["course_id"],)):
            notification_service.open_ticket(
                conn, user["id"], f["user_id"], f"Change request for {c['code']}",
                f"I would like a different course than \"{ext['title']}\" for {c['code']} {c['title']}.\n\nReason: {reason}",
                link=f"/faculty/run.html?course={r['course_id']}#req-h")
    return item(conn, rec_id)


# ---------------------------------------------------------------- admin: change an accepted course
def admin_change(conn, rec_id: int, data: dict, *, user) -> dict:
    if user["role"] != "admin":
        raise ServiceError("forbidden", "Only an administrator can change an accepted course.", 403)
    r = conn.execute("SELECT * FROM recommendations_v2 WHERE id = ?", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    if r["status"] != "accepted":
        raise ServiceError("conflict", "Only an accepted course needs an administrator to change it; "
                           "faculty can rerun or decline the others.", 409)
    reason = _reason(data or {})
    if not reason or len(reason) < 3:
        raise ServiceError("validation", "Give the reason for changing an accepted course; it is logged.", 400, "reason")
    new = data.get("nptel_course_id")
    if isinstance(new, bool) or not isinstance(new, int) or new < 1:
        raise ServiceError("validation", "Choose the new course.", 400, "nptel_course_id")
    if new == r["nptel_course_id"]:
        raise ServiceError("validation", "Choose a different course from the accepted one.", 400, "nptel_course_id")
    if conn.execute("SELECT 1 FROM course_matches WHERE course_id = ? AND nptel_course_id = ? AND status <> 'removed'",
                    (r["course_id"], new)).fetchone() is None:
        raise ServiceError("validation", "The new course must be one of this subject's matched courses.", 400, "nptel_course_id")
    f = conn.execute("SELECT * FROM student_course_features WHERE student_id = ? AND course_id = ? AND nptel_course_id = ?",
                     (r["student_id"], r["course_id"], new)).fetchone()
    with transaction(conn):
        conn.execute("UPDATE recommendations_v2 SET status = 'superseded', unlocked_by = ?, "
                     "decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (user["id"], rec_id))
        _event(conn, rec_id, "admin_changed", user["id"], reason)
        rnd = conn.execute("SELECT MAX(round) FROM recommendations_v2 WHERE student_id = ? AND course_id = ?",
                           (r["student_id"], r["course_id"])).fetchone()[0] + 1
        evidence = {**(json.loads(f["evidence_json"]) if f else {}), "admin_set": True,
                    "completeness": f["completeness"] if f else 0, "replaces": r["nptel_course_id"]}
        nid = conn.execute(
            "INSERT INTO recommendations_v2 (student_id, course_id, nptel_course_id, round, score, confidence, features_json, "
            "evidence_json, alternatives_json, status, reason, created_by, published_at, decided_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '[]', 'accepted', ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), "
            "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
            (r["student_id"], r["course_id"], new, rnd, f["score"] if f else None,
             int(round(100 * 0.6 * (f["completeness"] or 0))) if f else 0, f["features_json"] if f else "{}",
             json.dumps(evidence), reason, user["id"])).lastrowid
        _event(conn, nid, "admin_changed", user["id"], reason)
        log_event(conn, "v2_admin_changed", user_id=user["id"], entity_type="student", entity_id=r["student_id"],
                  details={"from_recommendation": rec_id, "to_recommendation": nid, "course_id": r["course_id"],
                           "from_nptel_course_id": r["nptel_course_id"], "to_nptel_course_id": new, "reason": reason})
    return item(conn, nid)


# ---------------------------------------------------------------- course detail
def _check_view(conn, rec_id: int, user) -> sqlite3.Row:
    if user["role"] == "student":
        return _own(conn, rec_id, user)
    r = conn.execute("SELECT * FROM recommendations_v2 WHERE id = ?", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    course_match_service.require_course(conn, user, r["course_id"])
    return r


def detail(conn, rec_id: int, *, user) -> dict:
    """Everything recorded about the recommended course: description, weekly outline, runs, intro video, links."""
    r = _check_view(conn, rec_id, user)
    rec = item(conn, rec_id)
    n = conn.execute("SELECT id, external_id, title, provider, institute, instructor, discipline, duration_weeks, level, "
                     "language, description, prerequisites_text, url, is_verified, last_verified_date, collected_at "
                     "FROM nptel_courses WHERE id = ?", (r["nptel_course_id"],)).fetchone()
    weeks = [dict(w) for w in conn.execute(
        "SELECT week_no, title, topics_text FROM nptel_modules WHERE course_id = ? ORDER BY week_no IS NULL, week_no, id",
        (r["nptel_course_id"],))]
    runs = [dict(x) for x in conn.execute(
        "SELECT run_period, start_date, end_date, exam_date FROM nptel_runs WHERE course_id = ? ORDER BY start_date DESC",
        (r["nptel_course_id"],))]
    videos = []
    for m in conn.execute("SELECT kind, source, source_url, youtube_video_id, title FROM course_media "
                          "WHERE course_id = ? AND kind IN ('youtube', 'video') ORDER BY id", (r["nptel_course_id"],)):
        url = (f"https://www.youtube.com/watch?v={m['youtube_video_id']}" if m["youtube_video_id"] else m["source_url"])
        if url and url.startswith("https://"):
            videos.append({"title": m["title"] or "Introduction video", "url": url})
    has_image = bool(conn.execute("SELECT image_path FROM courses WHERE id = ?", (r["course_id"],)).fetchone()[0])
    return {"item": rec, "course": dict(n), "weeks": weeks, "runs": runs, "videos": videos,
            "subject_image": has_image, "locked": rec["status"] == "accepted"}


def detail_image(conn, rec_id: int, *, user, upload_root):
    r = _check_view(conn, rec_id, user)
    return course_match_service.image_path(conn, r["course_id"], upload_root)


# ---------------------------------------------------------------- why this course
def _sentence(key: str, v: float | None, ev: dict, rec: dict, student_view: bool = True) -> str:
    s = _sentence_text(key, v, ev, rec)
    if student_view:
        return s
    return (s.replace("You meet", "The student meets").replace("your faculty", "faculty").replace("Your faculty", "Faculty")
             .replace("Your marks", "The student's marks").replace("your ", "the student's ").replace("for you", "for the student"))


def _sentence_text(key: str, v: float | None, ev: dict, rec: dict) -> str:
    pc = None if v is None else round(v * 100)
    if key == "topic_match":
        return (f"The course outline matches {rec['course_code']} at {pc}% (Auto match)." if v is not None
                else "There is no Auto match score for this course.")
    if key == "gap_coverage":
        if v is None:
            return "No weak topics are recorded for you, so gap coverage is not known."
        return f"Its weeks cover {ev.get('covered_gaps', 0)} of your {ev.get('gaps', 0)} weak topics ({pc}%)."
    if key == "prereq_readiness":
        return ("No prerequisites are recorded for this course, so readiness was not used." if v is None
                else f"You meet {pc}% of its recorded prerequisites.")
    if key == "video_match":
        return ("No analysed introduction video, so it was not used." if v is None
                else f"Its introduction video matches your weak topics at {pc}%.")
    if key == "trend_urgency":
        if v is None:
            return "There are not enough dated marks to see a trend."
        return ("Your marks in the topics it covers are falling, which makes it more urgent." if v > 0
                else "Your marks in the topics it covers are not falling.")
    if key == "faculty_priority":
        if v is None:
            return "Faculty priorities were not available."
        return ("Your faculty have not flagged any topic it covers." if v == 0
                else f"It covers topics your faculty flagged as priorities ({pc}%).")
    return ""


def why(conn, rec_id: int, *, user) -> dict:
    """The six reasons (0-100 each, None when the data does not exist), how much each one added to the ranking, one
    plain sentence per reason, and up to three 2-hop paths: you -> weak topic -> week of the course."""
    _check_view(conn, rec_id, user)
    rec = item(conn, rec_id)
    f, ev = rec["features"], rec["evidence"]
    ranked = ev.get("ranked_by") or {"method": "fixed_weights"}
    note = None
    if ranked.get("method") == "learned":   # rows ranked by the retired LightGBM model (removed in migration 027)
        note = "Ranked by a learned model that has been retired; showing the fixed-weight breakdown instead."
    w = kb_service.weights(conn)
    present = [k for k in feat.FEATURES if f.get(k) is not None]
    total = sum(w[k] for k in present) or 1.0
    axes = []
    for k in feat.FEATURES:
        v = f.get(k)
        axes.append({"key": k, "label": feat.LABELS[k], "value": None if v is None else round(v * 100),
                     "weight": w[k],
                     "contribution": None if v is None else round(100 * w[k] * v / total, 1),
                     "sentence": _sentence(k, v, ev, rec, user["role"] == "student")})
    paths = [[{"type": "student", "label": "You"},
              {"type": "topic", "label": p["topic"], "detail": f"need {round(p['need'] * 100)}%"},
              {"type": "week", "label": (f"Week {p['week_no']}: " if p.get("week_no") else "") + p["week"],
               "detail": f"similarity {round(p['similarity'] * 100)}%"}] for p in ev.get("paths", [])[:3]]
    return {"recommendation_id": rec_id, "method": "fixed_weights", "contribution_unit": "points",
            "note": note or "Ranked with fixed weights; each contribution is the points that reason added to the 0-100 fit score.",
            "score": rec["score"], "completeness": ev.get("completeness"), "missing": ev.get("missing", []),
            "axes": axes, "paths": paths, "excluded": ev.get("excluded", [])}
