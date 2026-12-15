"""Recommendations for one student (found by USN) or for a class (year, semester, branch).

Asked for by Yash on 2026-12-15: type a USN and the student's name and faculty fill in by themselves; or pick a
year, semester and branch, tick students, run, and publish per row or all at once.

Both use the per-subject engine in v2_recommendation_service (Run proposes, Publish shows it to the student);
nothing here scores courses itself. "Year" is the year of study worked out from the student's current semester
(semesters 1-2 are year 1, 3-4 year 2, and so on). "Branch" is the student's department.

Access: admins see every student and subject; faculty only students enrolled in a subject they teach, and only
those subjects (the per-subject service checks again on every run and publish).
"""
from __future__ import annotations

from backend.database.db import transaction
from backend.models import syllabus as syllabus_model
from backend.services import v2_recommendation_service as v2
from backend.services.errors import ServiceError, not_found

OPEN = ("proposed", "published", "accepted", "change_requested")


def _year(sem):
    return (sem + 1) // 2 if sem else None


def _scope(conn, user) -> list[int] | None:
    """Course ids a faculty member teaches; None for an admin (everything)."""
    return None if user["role"] == "admin" else syllabus_model.faculty_course_ids(conn, user["id"])


def _in(ids: list[int]) -> str:
    return ",".join("?" * len(ids))


def _subjects(conn, student_ids: list[int], scope: list[int] | None) -> dict[int, list[dict]]:
    """Each student's current subjects (not withdrawn) with their faculty and the latest open recommendation."""
    if not student_ids or scope == []:
        return {}
    sql = f"""SELECT DISTINCT e.student_id, c.id AS course_id, c.code, c.title,
                     (SELECT group_concat(fu.full_name, ', ') FROM faculty_courses fc JOIN faculty f ON f.id = fc.faculty_id
                        JOIN users fu ON fu.id = f.user_id WHERE fc.course_id = c.id) AS faculty_names
              FROM enrolments e JOIN courses c ON c.id = e.course_id
              WHERE e.student_id IN ({_in(student_ids)}) AND e.status <> 'withdrawn'"""
    params: list = list(student_ids)
    if scope is not None:
        sql += f" AND c.id IN ({_in(scope)})"
        params += scope
    out: dict[int, list[dict]] = {}
    for r in conn.execute(sql + " ORDER BY c.code", params):
        out.setdefault(r["student_id"], []).append({k: r[k] for k in ("course_id", "code", "title", "faculty_names")})
    recs = {}
    for r in conn.execute(v2._SELECT + f" WHERE r.student_id IN ({_in(student_ids)}) AND r.status IN ({_in(list(OPEN))}) "
                          "ORDER BY r.round", [*student_ids, *OPEN]):
        recs[(r["student_id"], r["course_id"])] = v2._row(r)
    for sid, subs in out.items():
        for s in subs:
            s["recommendation"] = recs.get((sid, s["course_id"]))
    return out


def _student_row(r) -> dict:
    return {"id": r["id"], "full_name": r["full_name"], "roll_no": r["roll_no"], "semester": r["current_semester"],
            "year": _year(r["current_semester"]), "admission_year": r["admission_year"],
            "branch": r["dept_code"], "branch_name": r["dept_name"], "program": r["program_name"]}


_STUDENTS = """SELECT s.id, s.roll_no, s.current_semester, s.admission_year, u.full_name,
                      d.id AS dept_id, d.code AS dept_code, d.name AS dept_name, p.name AS program_name
               FROM students s JOIN users u ON u.id = s.user_id JOIN programs p ON p.id = s.program_id
               JOIN departments d ON d.id = p.department_id"""


def _visible(sql: str, params: list, scope: list[int] | None) -> tuple[str, list]:
    if scope is None:
        return sql, params
    return (sql + f" AND EXISTS (SELECT 1 FROM enrolments e WHERE e.student_id = s.id AND e.status <> 'withdrawn' "
                  f"AND e.course_id IN ({_in(scope) or 'NULL'}))", params + list(scope))


# ---------------------------------------------------------------- one student by USN
def lookup(conn, *, user, usn: str | None) -> dict:
    usn = " ".join((usn or "").split())
    if not usn:
        raise ServiceError("validation", "Type the student's USN.", 400, "usn")
    if len(usn) > 40:
        raise ServiceError("validation", "A USN is at most 40 characters.", 400, "usn")
    scope = _scope(conn, user)
    sql, params = _visible(_STUDENTS + " WHERE s.roll_no = ?", [usn], scope)
    r = conn.execute(sql, params).fetchone()
    if r is None:
        raise not_found("No student with this USN" if scope is None else "No student with this USN in your subjects")
    subs = _subjects(conn, [r["id"]], scope).get(r["id"], [])
    faculty = sorted({n.strip() for s in subs for n in (s["faculty_names"] or "").split(",") if n.strip()})
    return {"student": _student_row(r), "faculty": faculty, "subjects": subs}


# ---------------------------------------------------------------- a class
def options(conn, *, user) -> dict:
    scope = _scope(conn, user)
    sql, params = _visible(_STUDENTS + " WHERE 1 = 1", [], scope)
    rows = conn.execute(sql, params).fetchall()
    branches = sorted({(r["dept_id"], r["dept_code"], r["dept_name"]) for r in rows}, key=lambda b: b[1])
    return {"branches": [{"id": b[0], "code": b[1], "name": b[2]} for b in branches],
            "semesters": sorted({r["current_semester"] for r in rows if r["current_semester"]}),
            "years": sorted({_year(r["current_semester"]) for r in rows if r["current_semester"]}),
            "students": len(rows)}


def _int(v, field: str, lo: int, hi: int) -> int | None:
    if v in (None, ""):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ServiceError("validation", f"{field} must be a whole number.", 400, field) from None
    if not lo <= n <= hi:
        raise ServiceError("validation", f"{field} must be between {lo} and {hi}.", 400, field)
    return n


def students(conn, *, user, year=None, semester=None, branch=None) -> dict:
    year, semester, branch = _int(year, "year", 1, 6), _int(semester, "semester", 1, 12), _int(branch, "branch", 1, 10**9)
    if semester and year and _year(semester) != year:
        raise ServiceError("validation", f"Semester {semester} is not in year {year}.", 400, "semester")
    sql, params = _STUDENTS + " WHERE 1 = 1", []
    if semester:
        sql += " AND s.current_semester = ?"
        params.append(semester)
    elif year:
        sql += " AND s.current_semester IN (?, ?)"
        params += [2 * year - 1, 2 * year]
    if branch:
        sql += " AND d.id = ?"
        params.append(branch)
    sql, params = _visible(sql, params, _scope(conn, user))
    rows = conn.execute(sql + " ORDER BY s.roll_no", params).fetchall()
    subs = _subjects(conn, [r["id"] for r in rows], _scope(conn, user))
    return {"items": [{**_student_row(r), "subjects": subs.get(r["id"], [])} for r in rows], "total": len(rows)}


def _ids(data: dict, field: str, *, max_len: int = 1000) -> list[int]:
    ids = v2._ids(data, field)
    if not ids:
        raise ServiceError("validation", "Tick at least one student." if field == "student_ids"
                           else "Choose at least one recommendation.", 400, field)
    if len(ids) > max_len:
        raise ServiceError("validation", f"At most {max_len} at a time.", 400, field)
    return ids


def run(conn, data: dict, *, user, embedder, vision=None) -> dict:
    """Run recommendations for the ticked students in every subject they take (or one subject when course_id is given)."""
    data = data if isinstance(data, dict) else {}
    ids = _ids(data, "student_ids")
    scope = _scope(conn, user)
    course_id = data.get("course_id")
    if course_id is not None and (isinstance(course_id, bool) or not isinstance(course_id, int) or course_id < 1):
        raise ServiceError("validation", "course_id must be a subject id.", 400, "course_id")
    known = {r[0] for r in conn.execute(f"SELECT id FROM students WHERE id IN ({_in(ids)})", ids)}
    if len(known) != len(ids):
        raise ServiceError("validation", f"{len(ids) - len(known)} of the ticked students were not found.", 400, "student_ids")
    subs = _subjects(conn, ids, scope)
    if scope is not None and len(subs) != len(ids):
        raise ServiceError("forbidden", "Some ticked students are not in a subject you teach.", 403, "student_ids")
    by_course: dict[int, list[int]] = {}
    for sid, items in subs.items():
        for s in items:
            if course_id is None or s["course_id"] == course_id:
                by_course.setdefault(s["course_id"], []).append(sid)
    if not by_course:
        raise ServiceError("validation", "None of the ticked students takes " + ("this subject." if course_id else
                           "a subject to recommend for."), 400, "student_ids")
    not_taking = len(ids) - len({sid for sids in by_course.values() for sid in sids})
    totals = {"proposed": 0, "locked": 0, "no_option": 0, "superseded": 0, "subjects": 0}
    per_course, skipped = [], []
    codes = {r["id"]: r["code"] for r in conn.execute(f"SELECT id, code FROM courses WHERE id IN ({_in(list(by_course))})",
                                                      list(by_course))}
    for cid, sids in sorted(by_course.items()):
        try:
            out = v2.run(conn, cid, {"student_ids": sids}, user=user, embedder=embedder, vision=vision)
        except ServiceError as exc:
            # one subject that cannot be run (no approved syllabus, no kept online course, model missing) must not
            # stop the others; when only one subject was asked for, the error is the answer
            if course_id is not None or exc.status not in (400, 409, 503):
                raise
            skipped.append({"course_id": cid, "code": codes.get(cid), "students": len(sids), "reason": exc.message})
            continue
        per_course.append(out)
        totals["subjects"] += 1
        for k in ("proposed", "locked", "no_option", "superseded"):
            totals[k] += out[k]
    return {**totals, "not_taking": not_taking, "per_subject": per_course, "skipped": skipped, **results(conn, user=user, student_ids=ids, course_id=course_id)}


def results(conn, *, user, student_ids: list[int], course_id: int | None = None) -> dict:
    """One row per ticked student and subject: the current recommendation (or none yet)."""
    if not student_ids:
        return {"items": []}
    scope = _scope(conn, user)
    rows = {r["id"]: r for r in conn.execute(_STUDENTS + f" WHERE s.id IN ({_in(student_ids)})", student_ids)}
    subs = _subjects(conn, list(rows), scope)
    items = []
    for sid in student_ids:
        if sid not in rows:
            continue
        for s in subs.get(sid, []):
            if course_id is None or s["course_id"] == course_id:
                items.append({"student": _student_row(rows[sid]), "subject": {k: s[k] for k in ("course_id", "code", "title", "faculty_names")},
                              "recommendation": s["recommendation"]})
    return {"items": items}


def publish(conn, data: dict, *, user) -> dict:
    """Publish chosen proposed recommendations across subjects. All or nothing."""
    ids = _ids(data if isinstance(data, dict) else {}, "ids")
    rows = conn.execute(f"SELECT id, course_id, status FROM recommendations_v2 WHERE id IN ({_in(ids)})", ids).fetchall()
    if len(rows) != len(ids):
        raise ServiceError("validation", f"{len(ids) - len(rows)} of the chosen recommendations were not found.", 400, "ids")
    by_course: dict[int, list[int]] = {}
    for r in rows:
        by_course.setdefault(r["course_id"], []).append(r["id"])
    published = 0
    with transaction(conn):
        for cid, rids in by_course.items():
            published += v2.publish(conn, cid, {"ids": rids}, user=user)["published"]
    return {"published": published}
