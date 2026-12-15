"""Use cases for academic data: grade scales, faculty, students, enrolments,
student records (CGPA) and faculty teaching needs."""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.database.db import transaction
from backend.models import academic, rows, users
from backend.services import auth_service, cgpa
from backend.services.audit_service import log_event
from backend.services.crud import check_foreign_keys
from backend.services.errors import ServiceError, not_found
from backend.services.fields import CODE_PATTERN, Field, FieldError, clean, clean_value

# ---------------------------------------------------------------- grade scales
GRADE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+\-]{0,4}$")


def _clean_points(points: Any) -> list[dict]:
    if not isinstance(points, list) or not points:
        raise FieldError("points", "At least one grade is required.")
    if len(points) > 30:
        raise FieldError("points", "At most 30 grades are allowed.")
    out, seen = [], set()
    for i, p in enumerate(points, start=1):
        if not isinstance(p, dict):
            raise FieldError("points", f"Grade row {i} is invalid.")
        grade = p.get("grade")
        if not isinstance(grade, str) or not GRADE_RE.match(grade.strip()):
            raise FieldError("points", f"Grade row {i}: grade must be 1-5 characters, e.g. A+ or B.")
        grade = grade.strip()
        if grade in seen:
            raise FieldError("points", f"Grade '{grade}' is listed twice.")
        seen.add(grade)
        pts = clean_value("points", Field("float", required=True, minimum=0, maximum=100,
                                          label=f"Points for {grade}"), p.get("points"))
        passed = clean_value("points", Field("bool", required=True, label=f"Pass flag for {grade}"),
                             p.get("counts_as_pass"))
        out.append({"grade": grade, "points": pts, "counts_as_pass": passed})
    return out


def grade_scale_json(conn: sqlite3.Connection, scale: sqlite3.Row) -> dict:
    return {**dict(scale), "points": [dict(r) for r in academic.grade_points(conn, scale["id"])]}


def create_grade_scale(conn: sqlite3.Connection, data: dict, *, user_id: int) -> int:
    if not isinstance(data, dict):
        raise ServiceError("invalid_request", "Request body must be a JSON object.")
    values = clean({"name": Field("str", required=True, max_length=200, label="Name"),
                    "source_document": Field("str", max_length=300, label="Source document")},
                   {k: v for k, v in data.items() if k != "points"})
    points = _clean_points(data.get("points"))
    with transaction(conn):
        if conn.execute("SELECT 1 FROM grade_scales WHERE name = ?", (values["name"],)).fetchone():
            raise ServiceError("duplicate", "A grade scale with this name already exists.", 409)
        scale_id = rows.insert(conn, "grade_scales", {"name": values["name"],
                                                      "source_document": values.get("source_document"),
                                                      "status": "awaiting_confirmation"})
        for p in points:
            rows_insert_point(conn, scale_id, p)
        log_event(conn, "grade_scale_created", user_id=user_id, entity_type="grade_scale", entity_id=scale_id,
                  details={"name": values["name"], "grades": [p["grade"] for p in points]})
    return scale_id


def rows_insert_point(conn: sqlite3.Connection, scale_id: int, p: dict) -> None:
    conn.execute("INSERT INTO grade_points (scale_id, grade, points, counts_as_pass) VALUES (?, ?, ?, ?)",
                 (scale_id, p["grade"], p["points"], p["counts_as_pass"]))


def replace_grade_points(conn: sqlite3.Connection, scale_id: int, points: Any, *, user_id: int) -> None:
    scale = rows.get(conn, "grade_scales", scale_id)
    if scale is None:
        raise not_found("Grade scale")
    if scale["status"] == "confirmed":
        raise ServiceError("locked", "A confirmed grade scale cannot be changed.", 409)
    cleaned = _clean_points(points)
    used = {r[0] for r in conn.execute(
        "SELECT DISTINCT e.grade FROM enrolments e JOIN students s ON s.id = e.student_id "
        "WHERE s.grade_scale_id = ? AND e.grade IS NOT NULL", (scale_id,))}
    missing = sorted(used - {p["grade"] for p in cleaned})
    if missing:
        raise FieldError("points", f"Grades already awarded cannot be removed: {', '.join(missing)}.")
    with transaction(conn):
        conn.execute("DELETE FROM grade_points WHERE scale_id = ?", (scale_id,))
        for p in cleaned:
            rows_insert_point(conn, scale_id, p)
        log_event(conn, "grade_points_replaced", user_id=user_id, entity_type="grade_scale", entity_id=scale_id,
                  details={"grades": [p["grade"] for p in cleaned]})


def set_grade_scale_status(conn: sqlite3.Connection, scale_id: int, data: dict, *, user_id: int) -> None:
    scale = rows.get(conn, "grade_scales", scale_id)
    if scale is None:
        raise not_found("Grade scale")
    values = clean({"status": Field("choice", required=True, choices=("awaiting_confirmation", "confirmed", "retired"),
                                    label="Status"),
                    "source_document": Field("str", max_length=300, label="Source document")}, data)
    if scale["status"] == "confirmed" and values["status"] == "awaiting_confirmation":
        raise ServiceError("locked", "A confirmed grade scale cannot be reopened; create a new scale.", 409)
    source = values.get("source_document") or scale["source_document"]
    if values["status"] == "confirmed" and not source:
        raise FieldError("source_document",
                         "Name the official document that defines this scale before confirming it.")
    with transaction(conn):
        rows.update(conn, "grade_scales", scale_id, {"status": values["status"], "source_document": source})
        log_event(conn, "grade_scale_status_changed", user_id=user_id, entity_type="grade_scale",
                  entity_id=scale_id, details={"status": values["status"], "source_document": source})


# ---------------------------------------------------------------- accounts shared by faculty/students
ACCOUNT_FIELDS = {
    "username": Field("str", max_length=64, label="Username"),
    "full_name": Field("str", required=True, max_length=200, label="Full name"),
    "email": Field("str", max_length=200, label="Email"),
    "password": Field("str", max_length=128, label="Password", strip=False),
    "generate_password": Field("bool", label="Generate password"),
}

FACULTY_FIELDS = {
    "department_id": Field("fk", fk_table="departments", label="Department"),
    "employee_code": Field("str", max_length=40, pattern=CODE_PATTERN, label="Employee code"),
    "designation": Field("str", max_length=100, label="Designation"),
    "expertise": Field("str", max_length=1000, label="Expertise"),
}

STUDENT_FIELDS = {
    "program_id": Field("fk", required=True, fk_table="programs", label="Program"),
    "roll_no": Field("str", required=True, max_length=40, pattern=CODE_PATTERN, label="Roll number"),
    "admission_year": Field("int", minimum=1950, maximum=2100, label="Admission year"),
    "current_semester": Field("int", minimum=1, maximum=12, label="Current semester"),
    "grade_scale_id": Field("fk", fk_table="grade_scales", label="Grade scale"),
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_email(values: dict) -> None:
    if values.get("email") and not EMAIL_RE.match(values["email"]):
        raise FieldError("email", "Email address is not valid.")


def username_from_roll(roll_no: str) -> str:
    return re.sub(r"[^a-z0-9._-]", "-", roll_no.lower())


def _create_account(conn, values: dict, role: str, admin_id: int | None) -> tuple[int, str | None]:
    password = values.get("password")
    generated = None
    if password is None and values.get("generate_password"):
        password = generated = auth_service.generate_temporary_password()
    user_id = auth_service.create_user(
        conn, username=values["username"], password=password, role=role, full_name=values["full_name"],
        email=values.get("email"), created_by=admin_id, must_change_password=password is not None)
    return user_id, generated


def create_faculty(conn: sqlite3.Connection, data: dict, *, admin_id: int | None) -> dict:
    values = clean({**ACCOUNT_FIELDS, **FACULTY_FIELDS}, data)
    if not values.get("username"):
        raise FieldError("username", "Username is required.")
    _check_email(values)
    check_foreign_keys(conn, FACULTY_FIELDS, {k: values.get(k) for k in FACULTY_FIELDS})
    with transaction(conn):
        if values.get("employee_code") and rows.find_id(conn, "faculty", "employee_code", values["employee_code"]):
            raise FieldError("employee_code", "Another faculty member already has this employee code.")
        user_id, generated = _create_account(conn, values, "faculty", admin_id)
        fid = rows.insert(conn, "faculty", {"user_id": user_id, **{k: values.get(k) for k in FACULTY_FIELDS}})
        log_event(conn, "faculty_created", user_id=admin_id, entity_type="faculty", entity_id=fid,
                  details={"username": values["username"]})
    return {"id": fid, "user_id": user_id, "username": values["username"], "temporary_password": generated}


def create_student(conn: sqlite3.Connection, data: dict, *, admin_id: int | None) -> dict:
    values = clean({**ACCOUNT_FIELDS, **STUDENT_FIELDS}, data)
    values["username"] = values.get("username") or username_from_roll(values["roll_no"])
    _check_email(values)
    check_foreign_keys(conn, STUDENT_FIELDS, {k: values.get(k) for k in STUDENT_FIELDS})
    with transaction(conn):
        if rows.find_id(conn, "students", "roll_no", values["roll_no"]):
            raise FieldError("roll_no", f"Roll number {values['roll_no']} already exists.")
        user_id, generated = _create_account(conn, values, "student", admin_id)
        sid = rows.insert(conn, "students", {"user_id": user_id, **{k: values.get(k) for k in STUDENT_FIELDS}})
        log_event(conn, "student_created", user_id=admin_id, entity_type="student", entity_id=sid,
                  details={"roll_no": values["roll_no"]})
    return {"id": sid, "user_id": user_id, "username": values["username"], "temporary_password": generated}


_PROFILE_UPDATE_ACCOUNT = {k: ACCOUNT_FIELDS[k] for k in ("full_name", "email")}


def _update_person(conn, table: str, row_id: int, data: dict, profile_fields: dict, admin_id: int,
                   label: str) -> None:
    existing = rows.get(conn, table, row_id)
    if existing is None:
        raise not_found(label)
    values = clean({**_PROFILE_UPDATE_ACCOUNT, **profile_fields}, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    if "full_name" in values and not values["full_name"]:
        raise FieldError("full_name", "Full name is required.")
    _check_email(values)
    profile = {k: v for k, v in values.items() if k in profile_fields}
    for name, spec in profile_fields.items():
        if spec.required and name in profile and profile[name] is None:
            raise FieldError(name, f"{spec.label} is required.")
    check_foreign_keys(conn, profile_fields, profile)
    account = {k: v for k, v in values.items() if k in _PROFILE_UPDATE_ACCOUNT}
    try:
        with transaction(conn):
            if profile:
                rows.update(conn, table, row_id, profile)
            if account:
                users.update_profile(conn, existing["user_id"], account)
            log_event(conn, f"{table}_updated", user_id=admin_id, entity_type=table, entity_id=row_id,
                      details={k: v for k, v in values.items() if v is not None})
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            raise ServiceError("duplicate", f"Another {label.lower()} already uses that value.", 409) from exc
        raise


def update_faculty(conn, faculty_id: int, data: dict, *, admin_id: int) -> None:
    _update_person(conn, "faculty", faculty_id, data, FACULTY_FIELDS, admin_id, "Faculty member")


def update_student(conn, student_id: int, data: dict, *, admin_id: int) -> None:
    if "grade_scale_id" in data:
        graded = conn.execute("SELECT 1 FROM enrolments WHERE student_id = ? AND grade IS NOT NULL LIMIT 1",
                              (student_id,)).fetchone()
        current = rows.get(conn, "students", student_id)
        if graded and current is not None and str(data["grade_scale_id"]) != str(current["grade_scale_id"]):
            raise FieldError("grade_scale_id", "The grade scale cannot change after grades have been recorded.")
    _update_person(conn, "students", student_id, data, STUDENT_FIELDS, admin_id, "Student")


def update_own_faculty_profile(conn, user_id: int, data: dict) -> None:
    fid = academic.faculty_id_for_user(conn, user_id)
    if fid is None:
        raise not_found("Faculty profile")
    values = clean({"designation": FACULTY_FIELDS["designation"], "expertise": FACULTY_FIELDS["expertise"]},
                   data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    with transaction(conn):
        rows.update(conn, "faculty", fid, values)
        log_event(conn, "faculty_profile_updated", user_id=user_id, entity_type="faculty", entity_id=fid)


# ---------------------------------------------------------------- teaching assignments
ASSIGNMENT_FIELDS = {
    "course_id": Field("fk", required=True, fk_table="courses", label="Course"),
    "period_id": Field("fk", required=True, fk_table="academic_periods", label="Period"),
}


def assign_course(conn, faculty_id: int, data: dict, *, admin_id: int) -> None:
    if not rows.exists(conn, "faculty", faculty_id):
        raise not_found("Faculty member")
    values = clean(ASSIGNMENT_FIELDS, data)
    check_foreign_keys(conn, ASSIGNMENT_FIELDS, values)
    try:
        with transaction(conn):
            conn.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)",
                         (faculty_id, values["course_id"], values["period_id"]))
            log_event(conn, "teaching_assigned", user_id=admin_id, entity_type="faculty", entity_id=faculty_id,
                      details=values)
    except sqlite3.IntegrityError as exc:
        raise ServiceError("duplicate", "This course is already assigned for that period.", 409) from exc


def unassign_course(conn, faculty_id: int, course_id: int, period_id: int, *, admin_id: int) -> None:
    with transaction(conn):
        n = conn.execute("DELETE FROM faculty_courses WHERE faculty_id = ? AND course_id = ? AND period_id = ?",
                         (faculty_id, course_id, period_id)).rowcount
        if not n:
            raise not_found("Teaching assignment")
        log_event(conn, "teaching_unassigned", user_id=admin_id, entity_type="faculty", entity_id=faculty_id,
                  details={"course_id": course_id, "period_id": period_id})


# ---------------------------------------------------------------- enrolments & grades
ENROLMENT_FIELDS = {
    "student_id": Field("fk", required=True, fk_table="students", label="Student"),
    "course_id": Field("fk", required=True, fk_table="courses", label="Course"),
    "period_id": Field("fk", required=True, fk_table="academic_periods", label="Period"),
    "attempt_no": Field("int", minimum=1, maximum=20, label="Attempt", default=1),
    "grade": Field("str", max_length=5, label="Grade"),
    "withdrawn": Field("bool", label="Withdrawn"),
}


def _status_for(conn, student_id: int, grade: str | None, withdrawn: bool) -> str:
    if withdrawn:
        if grade:
            raise FieldError("grade", "A withdrawn enrolment cannot have a grade.")
        return "withdrawn"
    if grade is None:
        return "enrolled"
    row = conn.execute(
        "SELECT gp.counts_as_pass FROM students s JOIN grade_points gp ON gp.scale_id = s.grade_scale_id "
        "WHERE s.id = ? AND gp.grade = ?", (student_id, grade)).fetchone()
    if row is None:
        scale = conn.execute("SELECT grade_scale_id FROM students WHERE id = ?", (student_id,)).fetchone()
        if scale is None or scale[0] is None:
            raise FieldError("grade", "Assign a grade scale to this student before recording grades.")
        allowed = [r[0] for r in conn.execute("SELECT grade FROM grade_points WHERE scale_id = ? ORDER BY points DESC",
                                              (scale[0],))]
        raise FieldError("grade", f"Grade '{grade}' is not in the student's grade scale ({', '.join(allowed)}).")
    return "completed" if row[0] else "failed"


def create_enrolment(conn, data: dict, *, admin_id: int | None) -> int:
    values = clean(ENROLMENT_FIELDS, data)
    check_foreign_keys(conn, ENROLMENT_FIELDS, values)
    status = _status_for(conn, values["student_id"], values.get("grade"), bool(values.pop("withdrawn", 0)))
    try:
        with transaction(conn):
            eid = rows.insert(conn, "enrolments", {**values, "status": status})
            log_event(conn, "enrolment_created", user_id=admin_id, entity_type="enrolment", entity_id=eid,
                      details={**values, "status": status})
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            raise ServiceError("duplicate", "This student already has this attempt for the course in that period.",
                               409) from exc
        raise
    return eid


def update_enrolment(conn, enrolment_id: int, data: dict, *, admin_id: int) -> None:
    existing = rows.get(conn, "enrolments", enrolment_id)
    if existing is None:
        raise not_found("Enrolment")
    values = clean({"grade": ENROLMENT_FIELDS["grade"], "withdrawn": ENROLMENT_FIELDS["withdrawn"]}, data,
                   partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    grade = values["grade"] if "grade" in values else existing["grade"]
    withdrawn = bool(values["withdrawn"]) if "withdrawn" in values else existing["status"] == "withdrawn"
    status = _status_for(conn, existing["student_id"], grade, withdrawn)
    with transaction(conn):
        rows.update(conn, "enrolments", enrolment_id, {"grade": grade, "status": status})
        log_event(conn, "enrolment_updated", user_id=admin_id, entity_type="enrolment", entity_id=enrolment_id,
                  details={"grade": grade, "status": status, "previous_grade": existing["grade"]})


def delete_enrolment(conn, enrolment_id: int, *, admin_id: int) -> None:
    if not rows.exists(conn, "enrolments", enrolment_id):
        raise not_found("Enrolment")
    with transaction(conn):
        rows.delete(conn, "enrolments", enrolment_id)
        log_event(conn, "enrolment_deleted", user_id=admin_id, entity_type="enrolment", entity_id=enrolment_id)


# ---------------------------------------------------------------- student record
def student_record(conn, student_id: int) -> dict:
    student = academic.get_student(conn, student_id)
    if student is None:
        raise not_found("Student")
    enrolments = academic.student_enrolments(conn, student_id)
    period_order = {}
    for e in enrolments:  # query is already chronological
        period_order.setdefault(e["period_code"], len(period_order))
    attempts = [cgpa.Attempt(course_id=e["course_id"], course_code=e["course_code"], credits=e["credits"],
                             period_code=e["period_code"], period_order=period_order[e["period_code"]],
                             attempt_no=e["attempt_no"], grade=e["grade"], points=e["points"],
                             counts_as_pass=e["counts_as_pass"]) for e in enrolments]
    if student["grade_scale_id"] is None:
        summary = {**cgpa.compute([]), "cgpa_reason": "No grade scale is assigned to this student."}
    else:
        summary = cgpa.compute(attempts)
    return {
        "student": dict(student),
        "enrolments": [dict(e) for e in enrolments],
        "summary": summary,
        "grade_scale_status": student["grade_scale_status"],
        "mastery_note": "CGPA and course grades do not show topic-level mastery.",
    }


# ---------------------------------------------------------------- faculty teaching needs (Q-12)
NEED_FIELDS = {
    "topic_id": Field("fk", required=True, fk_table="topics", label="Topic"),
    "priority": Field("int", minimum=1, maximum=3, label="Priority", default=1),
    "note": Field("str", max_length=500, label="Note"),
}


def add_need(conn, user_id: int, data: dict) -> int:
    fid = academic.faculty_id_for_user(conn, user_id)
    if fid is None:
        raise not_found("Faculty profile")
    values = clean(NEED_FIELDS, data)
    check_foreign_keys(conn, NEED_FIELDS, values)
    if not academic.topic_is_approved(conn, values["topic_id"]):
        raise FieldError("topic_id", "Only topics from an approved syllabus can be selected.")
    try:
        with transaction(conn):
            nid = rows.insert(conn, "faculty_needs", {"faculty_id": fid, **values})
            log_event(conn, "teaching_need_added", user_id=user_id, entity_type="faculty_need", entity_id=nid,
                      details={"topic_id": values["topic_id"], "priority": values["priority"]})
    except sqlite3.IntegrityError as exc:
        raise ServiceError("duplicate", "You have already flagged this topic.", 409) from exc
    return nid


def remove_need(conn, user_id: int, need_id: int) -> None:
    fid = academic.faculty_id_for_user(conn, user_id)
    with transaction(conn):
        n = conn.execute("DELETE FROM faculty_needs WHERE id = ? AND faculty_id = ?", (need_id, fid)).rowcount
        if not n:
            raise not_found("Teaching need")  # also covers another faculty member's need
        log_event(conn, "teaching_need_removed", user_id=user_id, entity_type="faculty_need", entity_id=need_id)


# ---------------------------------------------------------------- user administration
def update_user_account(conn, user_id: int, data: dict, *, admin_id: int) -> None:
    target = users.get_by_id(conn, user_id)
    if target is None:
        raise not_found("User")
    values = clean({"full_name": ACCOUNT_FIELDS["full_name"], "email": ACCOUNT_FIELDS["email"],
                    "is_active": Field("bool", label="Active")}, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    if "full_name" in values and not values["full_name"]:
        raise FieldError("full_name", "Full name is required.")
    _check_email(values)
    if values.get("is_active") == 0:
        if user_id == admin_id:
            raise ServiceError("forbidden", "You cannot deactivate your own account.", 400)
        if target["role"] == "admin" and target["is_active"] and users.count_active_admins(conn) <= 1:
            raise ServiceError("forbidden", "At least one active admin account must remain.", 400)
    with transaction(conn):
        users.update_profile(conn, user_id, values)
        if values.get("is_active") == 0:
            auth_service.revoke_sessions(conn, user_id)
        log_event(conn, "user_updated", user_id=admin_id, entity_type="user", entity_id=user_id,
                  details={k: v for k, v in values.items() if v is not None})


def set_users_active(conn, data: Any, *, admin_id: int) -> dict:
    """Deactivate or reactivate several accounts at once (the Users page's "Deactivate selected" / "Reactivate selected").

    Body: {"ids": [user ids], "is_active": true|false}. All-or-nothing, with the same safeguards as
    update_user_account: unknown ids, your own account, or leaving no active admin refuse the whole request."""
    ids = _bulk_ids(data, "user", "users", verb="changed")
    active = data.get("is_active")
    if not isinstance(active, bool):
        raise FieldError("is_active", "'is_active' must be true or false.")
    targets, missing = [], []
    for uid in ids:
        u = users.get_by_id(conn, uid)
        (targets.append(u) if u is not None else missing.append(uid))
    if missing:
        raise ServiceError("not_found", f"{len(missing)} of the selected users no longer exist. "
                           "Reload the list and try again; nothing was changed.", 404)
    if not active:
        if any(u["id"] == admin_id for u in targets):
            raise ServiceError("forbidden", "You cannot deactivate your own account. Unselect it; nothing was changed.", 400)
        losing = sum(1 for u in targets if u["role"] == "admin" and u["is_active"])
        if losing and users.count_active_admins(conn) - losing < 1:
            raise ServiceError("forbidden", "At least one active admin account must remain; nothing was changed.", 400)
    changed = [u for u in targets if bool(u["is_active"]) != active]
    with transaction(conn):
        for u in changed:
            users.update_profile(conn, u["id"], {"is_active": int(active)})
            if not active:
                auth_service.revoke_sessions(conn, u["id"])
            log_event(conn, "user_updated", user_id=admin_id, entity_type="user", entity_id=u["id"],
                      details={"is_active": int(active), "bulk": True})
        log_event(conn, "users_bulk_activated" if active else "users_bulk_deactivated", user_id=admin_id,
                  entity_type="user", entity_id=None,
                  details={"selected": len(targets), "changed": len(changed), "usernames": [u["username"] for u in changed]})
    return {"selected": len(targets), "changed": len(changed), "is_active": active}


def create_admin_account(conn, data: dict, *, admin_id: int) -> dict:
    values = clean({k: ACCOUNT_FIELDS[k] for k in ("username", "full_name", "email", "password",
                                                   "generate_password")}, data)
    if not values.get("username"):
        raise FieldError("username", "Username is required.")
    if values.get("password") is None and not values.get("generate_password"):
        raise FieldError("password", "Enter a password or choose to generate one.")
    _check_email(values)
    user_id, generated = _create_account(conn, values, "admin", admin_id)
    return {"id": user_id, "username": values["username"], "temporary_password": generated}


# ---------------------------------------------------------------- deleting people
def _count(conn, sql: str, *params) -> int:
    return conn.execute(sql, params).fetchone()[0]


def _student_removal_counts(conn, student_id: int) -> dict:
    return {
        "enrolments": _count(conn, "SELECT COUNT(*) FROM enrolments WHERE student_id = ?", student_id),
        "topic_marks": _count(conn, "SELECT COUNT(*) FROM topic_evidence WHERE student_id = ?", student_id),
        "recommendation_runs": _count(conn, "SELECT COUNT(*) FROM legacy_recommendation_runs WHERE student_id = ?", student_id),
        "learning_paths": _count(conn, "SELECT COUNT(*) FROM legacy_learning_paths WHERE student_id = ?", student_id),
    }


def _delete_student_rows(conn, s, removed: dict, *, admin_id: int, bulk: bool = False) -> None:
    """Delete one student inside the caller's transaction and log it."""
    uid = s["user_id"]
    conn.execute("DELETE FROM legacy_explanation_ratings WHERE rated_by = ?", (uid,))   # the student's own (v1) ratings
    conn.execute("DELETE FROM students WHERE id = ?", (s["id"],))                 # cascades the rows counted in `removed`
    conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    details = {"roll_no": s["roll_no"], "username": s["username"], **removed}
    if bulk:
        details["bulk"] = True
    log_event(conn, "student_deleted", user_id=admin_id, entity_type="student", entity_id=s["id"], details=details)


def delete_student(conn, student_id: int, *, admin_id: int) -> dict:
    """Permanently delete a student: the profile, the login account and everything recorded about the student
    (enrolments, topic-level marks, recommendations, learning paths, the student's own ratings). Admin only."""
    s = academic.get_student(conn, student_id)
    if s is None:
        raise not_found("Student")
    removed = _student_removal_counts(conn, student_id)
    with transaction(conn):
        _delete_student_rows(conn, s, removed, admin_id=admin_id)
    return {"deleted": True, "removed": removed}


BULK_DELETE_MAX = 5000


def _bulk_ids(data: Any, noun: str, nouns: str, verb: str = "deleted") -> list[int]:
    """The {"ids": [...]} body of a bulk action: a non-empty list of positive whole numbers, duplicates dropped.

    Shared by the three bulk endpoints (students, faculty, users), so the record name and the verb are parameters;
    the students' messages are exactly what they were before ("student", "students", "deleted")."""
    if not isinstance(data, dict):
        raise ServiceError("invalid_request", "Request body must be a JSON object.")
    ids = data.get("ids")
    if not isinstance(ids, list) or not ids:
        raise FieldError("ids", f"Select at least one {noun}.")
    if len(ids) > BULK_DELETE_MAX:
        raise FieldError("ids", f"At most {BULK_DELETE_MAX} {nouns} can be {verb} at once.")
    if any(isinstance(i, bool) or not isinstance(i, int) or i < 1 for i in ids):
        raise FieldError("ids", f"{noun[0].upper() + noun[1:]} ids must be positive whole numbers.")
    return list(dict.fromkeys(ids))                                               # drop duplicates, keep order


def delete_students(conn, data: Any, *, admin_id: int) -> dict:
    """Permanently delete several students at once (the admin's "Delete selected" / "Delete all").

    Body: {"ids": [student ids]}. All-or-nothing: if any id is unknown, nothing is deleted. Each student is removed
    exactly as delete_student does and gets its own activity-log entry; one extra entry records the bulk action."""
    ids = _bulk_ids(data, "student", "students")
    students, missing = [], []
    for sid in ids:
        s = academic.get_student(conn, sid)
        (students.append(s) if s is not None else missing.append(sid))
    if missing:
        raise ServiceError("not_found", f"{len(missing)} of the selected students no longer exist. "
                           "Reload the list and try again; nothing was deleted.", 404)
    totals = {"enrolments": 0, "topic_marks": 0, "recommendation_runs": 0, "learning_paths": 0}
    with transaction(conn):
        for s in students:
            removed = _student_removal_counts(conn, s["id"])
            for k, v in removed.items():
                totals[k] += v
            _delete_student_rows(conn, s, removed, admin_id=admin_id, bulk=True)
        log_event(conn, "students_bulk_deleted", user_id=admin_id, entity_type="student", entity_id=None,
                  details={"count": len(students), "roll_nos": [s["roll_no"] for s in students], **totals})
    return {"deleted": len(students), "removed": totals}


def delete_faculty(conn, faculty_id: int, *, admin_id: int) -> dict:
    """Permanently delete a faculty member (profile, login account, teaching assignments and needs). Refused, with the
    reasons, when the person has authored or approved syllabi or given labels, feedback or ratings: that history must
    keep its author, so the account should be deactivated instead."""
    f = academic.get_faculty(conn, faculty_id)
    if f is None:
        raise not_found("Faculty member")
    blockers = _faculty_blockers(conn, f["user_id"])
    if blockers:
        raise ServiceError("has_history", f"{f['full_name']} cannot be deleted: the account has {_listed(blockers)}. "
                           "That history must keep its author. Deactivate the account on the Users page instead.", 409,
                           extra={"blockers": blockers})
    removed = _faculty_removal_counts(conn, faculty_id)
    with transaction(conn):
        _delete_faculty_rows(conn, f, removed, admin_id=admin_id)
    return {"deleted": True, "removed": removed}


def _faculty_blockers(conn, uid: int) -> dict:
    """History that must keep its author, so the faculty account cannot be deleted (only deactivated)."""
    history = {
        "syllabus versions": _count(conn, "SELECT COUNT(*) FROM syllabus_versions WHERE created_by = ? OR approved_by = ?", uid, uid),
        "match labels": _count(conn, "SELECT COUNT(*) FROM alignment_labels WHERE labelled_by = ?", uid),
        "recommendation feedback": _count(conn, "SELECT COUNT(*) FROM legacy_recommendation_feedback WHERE faculty_user_id = ?", uid),
        "explanation ratings": _count(conn, "SELECT COUNT(*) FROM legacy_explanation_ratings WHERE rated_by = ?", uid),
    }
    return {k: v for k, v in history.items() if v}


def _listed(blockers: dict) -> str:
    return ", ".join(f"{v} {k if v != 1 else k.rstrip('s')}" for k, v in blockers.items())


def _faculty_removal_counts(conn, faculty_id: int) -> dict:
    return {
        "teaching_assignments": _count(conn, "SELECT COUNT(*) FROM faculty_courses WHERE faculty_id = ?", faculty_id),
        "teaching_needs": _count(conn, "SELECT COUNT(*) FROM faculty_needs WHERE faculty_id = ?", faculty_id),
    }


def _delete_faculty_rows(conn, f, removed: dict, *, admin_id: int, bulk: bool = False) -> None:
    """Delete one faculty member inside the caller's transaction and log it."""
    conn.execute("DELETE FROM faculty WHERE id = ?", (f["id"],))                      # cascades assignments and needs
    conn.execute("DELETE FROM users WHERE id = ?", (f["user_id"],))
    details = {"username": f["username"], "employee_code": f["employee_code"], **removed}
    if bulk:
        details["bulk"] = True
    log_event(conn, "faculty_deleted", user_id=admin_id, entity_type="faculty", entity_id=f["id"], details=details)


def delete_faculty_many(conn, data: Any, *, admin_id: int) -> dict:
    """Permanently delete several faculty members at once (the admin's "Delete selected" / "Delete all").

    Body: {"ids": [faculty ids]}. All-or-nothing: if any id is unknown, or any selected person has history that must
    keep its author (as in delete_faculty), nothing is deleted and the reason names them."""
    ids = _bulk_ids(data, "faculty member", "faculty members")
    found, missing = [], []
    for fid in ids:
        f = academic.get_faculty(conn, fid)
        (found.append(f) if f is not None else missing.append(fid))
    if missing:
        raise ServiceError("not_found", f"{len(missing)} of the selected faculty members no longer exist. "
                           "Reload the list and try again; nothing was deleted.", 404)
    blocked = [(f, b) for f in found if (b := _faculty_blockers(conn, f["user_id"]))]
    if blocked:
        names = "; ".join(f"{f['full_name']} ({_listed(b)})" for f, b in blocked[:5])
        more = f" and {len(blocked) - 5} more" if len(blocked) > 5 else ""
        raise ServiceError("has_history", f"Nothing was deleted: {len(blocked)} of the selected faculty members have history "
                           f"that must keep its author: {names}{more}. Unselect them, or deactivate those accounts on the "
                           "Users page instead.", 409, extra={"blocked": [f["id"] for f, _ in blocked]})
    totals = {"teaching_assignments": 0, "teaching_needs": 0}
    with transaction(conn):
        for f in found:
            removed = _faculty_removal_counts(conn, f["id"])
            for k, v in removed.items():
                totals[k] += v
            _delete_faculty_rows(conn, f, removed, admin_id=admin_id, bulk=True)
        log_event(conn, "faculty_bulk_deleted", user_id=admin_id, entity_type="faculty", entity_id=None,
                  details={"count": len(found), "usernames": [f["username"] for f in found], **totals})
    return {"deleted": len(found), "removed": totals}
