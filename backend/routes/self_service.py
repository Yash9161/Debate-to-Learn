"""Signed-in user's own data: /api/faculty/me..., /api/student/me/..."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from backend.database.db import get_db
from backend.models import academic
from backend.services import academic_service
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import json_body, query_int

bp = Blueprint("self_service", __name__, url_prefix="/api")


def _my_faculty_id(conn) -> int:
    fid = academic.faculty_id_for_user(conn, g.user["id"])
    if fid is None:
        raise not_found("Faculty profile (ask an admin to create it)")
    return fid


@bp.get("/faculty/me")
@role_required("faculty")
def faculty_me():
    conn = get_db()
    fid = _my_faculty_id(conn)
    return jsonify({"item": {**dict(academic.get_faculty(conn, fid)),
                             "courses": [dict(c) for c in academic.faculty_courses(conn, fid)]}})


@bp.patch("/faculty/me")
@role_required("faculty")
def faculty_me_update():
    academic_service.update_own_faculty_profile(get_db(), g.user["id"], json_body())
    return faculty_me()


@bp.get("/faculty/me/needs")
@role_required("faculty")
def faculty_needs():
    conn = get_db()
    return jsonify({"items": [dict(r) for r in academic.faculty_needs(conn, _my_faculty_id(conn))]})


@bp.post("/faculty/me/needs")
@role_required("faculty")
def faculty_needs_add():
    nid = academic_service.add_need(get_db(), g.user["id"], json_body())
    return jsonify({"id": nid}), 201


@bp.delete("/faculty/me/needs/<int:need_id>")
@role_required("faculty")
def faculty_needs_remove(need_id: int):
    academic_service.remove_need(get_db(), g.user["id"], need_id)
    return jsonify({"ok": True})


@bp.get("/topics/approved")
@role_required("faculty", "admin")
def approved_topics():
    course = query_int("course_id", default=0, minimum=0, maximum=10**9) or None
    return jsonify({"items": [dict(r) for r in academic.approved_topics(get_db(), course)]})


@bp.get("/student/me/record")
@role_required("student")
def student_me_record():
    conn = get_db()
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return jsonify(academic_service.student_record(conn, sid))
