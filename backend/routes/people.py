"""/api faculty, students, enrolments and student records.

Lists and records: admin and faculty. Changes: admin only.
A student reads their own record through /api/student/me/record.
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from backend.database.db import get_db
from backend.models import academic
from backend.services import academic_service, access
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import json_body, query_int

bp = Blueprint("people", __name__, url_prefix="/api")


def _faculty_json(conn, fid: int) -> dict:
    row = academic.get_faculty(conn, fid)
    if row is None:
        raise not_found("Faculty member")
    return {**dict(row), "courses": [dict(c) for c in academic.faculty_courses(conn, fid)]}


# ---------------------------------------------------------------- faculty
@bp.get("/faculty")
@role_required("admin", "faculty")
def faculty_list():
    return jsonify({"items": [dict(r) for r in academic.list_faculty(get_db())]})


@bp.get("/faculty/<int:faculty_id>")
@role_required("admin", "faculty")
def faculty_get(faculty_id: int):
    return jsonify({"item": _faculty_json(get_db(), faculty_id)})


@bp.post("/faculty")
@role_required("admin")
def faculty_create():
    conn = get_db()
    res = academic_service.create_faculty(conn, json_body(), admin_id=g.user["id"])
    return jsonify({**res, "item": _faculty_json(conn, res["id"])}), 201


@bp.patch("/faculty/<int:faculty_id>")
@role_required("admin")
def faculty_update(faculty_id: int):
    conn = get_db()
    academic_service.update_faculty(conn, faculty_id, json_body(), admin_id=g.user["id"])
    return jsonify({"item": _faculty_json(conn, faculty_id)})


@bp.delete("/faculty/<int:faculty_id>")
@role_required("admin")
def faculty_delete(faculty_id: int):
    return jsonify(academic_service.delete_faculty(get_db(), faculty_id, admin_id=g.user["id"]))


@bp.post("/faculty/bulk-delete")
@role_required("admin")
def faculty_bulk_delete():
    """Permanently delete the selected faculty members (all-or-nothing). Body: {"ids": [...]}."""
    return jsonify(academic_service.delete_faculty_many(get_db(), json_body(), admin_id=g.user["id"]))


@bp.post("/faculty/<int:faculty_id>/courses")
@role_required("admin")
def faculty_assign(faculty_id: int):
    conn = get_db()
    academic_service.assign_course(conn, faculty_id, json_body(), admin_id=g.user["id"])
    return jsonify({"item": _faculty_json(conn, faculty_id)}), 201


@bp.delete("/faculty/<int:faculty_id>/courses/<int:course_id>/<int:period_id>")
@role_required("admin")
def faculty_unassign(faculty_id: int, course_id: int, period_id: int):
    conn = get_db()
    academic_service.unassign_course(conn, faculty_id, course_id, period_id, admin_id=g.user["id"])
    return jsonify({"item": _faculty_json(conn, faculty_id)})


# ---------------------------------------------------------------- students
@bp.get("/students")
@role_required("admin", "faculty")
def students_list():
    program = query_int("program_id", default=0, minimum=0, maximum=10**9) or None
    q = (request.args.get("q") or "").strip()[:100] or None
    conn = get_db()
    visible = access.visible_student_ids(conn, g.user)   # faculty: only students in their courses
    return jsonify({"items": [dict(r) for r in academic.list_students(conn, program_id=program, q=q)
                              if visible is None or r["id"] in visible]})


@bp.post("/students")
@role_required("admin")
def students_create():
    conn = get_db()
    res = academic_service.create_student(conn, json_body(), admin_id=g.user["id"])
    return jsonify({**res, "item": dict(academic.get_student(conn, res["id"]))}), 201


@bp.patch("/students/<int:student_id>")
@role_required("admin")
def students_update(student_id: int):
    conn = get_db()
    academic_service.update_student(conn, student_id, json_body(), admin_id=g.user["id"])
    return jsonify({"item": dict(academic.get_student(conn, student_id))})


@bp.delete("/students/<int:student_id>")
@role_required("admin")
def students_delete(student_id: int):
    return jsonify(academic_service.delete_student(get_db(), student_id, admin_id=g.user["id"]))


@bp.post("/students/bulk-delete")
@role_required("admin")
def students_bulk_delete():
    """Permanently delete the selected students (all-or-nothing). Body: {"ids": [...]}."""
    return jsonify(academic_service.delete_students(get_db(), json_body(), admin_id=g.user["id"]))


@bp.get("/students/<int:student_id>/record")
@role_required("admin", "faculty")
def students_record(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(academic_service.student_record(conn, student_id))


# ---------------------------------------------------------------- enrolments
@bp.post("/enrolments")
@role_required("admin")
def enrolments_create():
    eid = academic_service.create_enrolment(get_db(), json_body(), admin_id=g.user["id"])
    return jsonify({"id": eid}), 201


@bp.patch("/enrolments/<int:enrolment_id>")
@role_required("admin")
def enrolments_update(enrolment_id: int):
    academic_service.update_enrolment(get_db(), enrolment_id, json_body(), admin_id=g.user["id"])
    return jsonify({"ok": True})


@bp.delete("/enrolments/<int:enrolment_id>")
@role_required("admin")
def enrolments_delete(enrolment_id: int):
    academic_service.delete_enrolment(get_db(), enrolment_id, admin_id=g.user["id"])
    return jsonify({"ok": True})
