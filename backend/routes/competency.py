"""Competency and topic evidence.

/api/student/me/competency            student (own)
/api/students/<id>/competency         faculty, admin
/api/competency/courses/<course_id>   faculty teaching the course, admin
/api/evidence ...                     faculty teaching the course, admin (checked in the service)
"""
from __future__ import annotations

import csv
import io

from flask import Blueprint, Response, g, jsonify, request
from werkzeug.utils import secure_filename

from backend.database.db import get_db
from backend.models import academic
from backend.services import access, competency_service, import_service
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, json_body, query_int

bp = Blueprint("competency", __name__, url_prefix="/api")

# Cells starting with these could run as spreadsheet formulas; they are prefixed with an apostrophe (OWASP).
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


@bp.get("/student/me/competency")
@role_required("student")
def my_competency():
    conn = get_db()
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return jsonify(competency_service.student_competency(conn, sid))


@bp.get("/students/<int:student_id>/competency")
@role_required("faculty", "admin")
def student_competency(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(competency_service.student_competency(conn, student_id, viewer=g.user))


@bp.get("/competency/courses/<int:course_id>")
@role_required("faculty", "admin")
def course_summary(course_id: int):
    vid = query_int("version_id", default=0, minimum=0, maximum=10**9) or None
    return jsonify(competency_service.course_summary(get_db(), course_id, user=g.user, version_id=vid))


@bp.post("/evidence")
@role_required("faculty", "admin")
def evidence_add():
    ids = competency_service.record_evidence(get_db(), json_body(), user=g.user)
    return jsonify({"ids": ids, "records": len(ids)}), 201


@bp.delete("/evidence/<int:evidence_id>")
@role_required("faculty", "admin")
def evidence_delete(evidence_id: int):
    competency_service.delete_evidence(get_db(), evidence_id, user=g.user)
    return jsonify({"ok": True})


@bp.post("/evidence/import")
@role_required("faculty", "admin")
def evidence_import():
    mode = request.args.get("mode", "preview")
    if mode not in ("preview", "commit"):
        raise ValidationError("'mode' must be preview or commit.", "mode")
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise ValidationError("Choose a CSV or Excel file to upload.", "file")
    if not upload.filename.lower().endswith((".csv", ".xlsx")):
        raise ValidationError("Only .csv and .xlsx files are accepted.", "file")
    return jsonify(import_service.run_import(get_db(), "topic_evidence", upload.read(), commit=mode == "commit",
                                             admin_id=g.user["id"], filename=upload.filename))


@bp.get("/evidence/template")
@role_required("faculty", "admin")
def evidence_template():
    data, mimetype, name = import_service.template("topic_evidence", request.args.get("format", "csv"))
    return Response(data, mimetype=mimetype, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.get("/evidence/topics")
@role_required("faculty", "admin")
def topic_reference():
    """Topic IDs of a syllabus version (JSON, or CSV with ?format=csv) to fill the topic_id column."""
    vid = query_int("version_id", default=0, minimum=0, maximum=10**9)
    if not vid:
        raise ValidationError("'version_id' is required.", "version_id")
    items = competency_service.topic_reference(get_db(), vid)
    if request.args.get("format") != "csv":
        return jsonify({"items": items})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["course_code", "version_label", "topic_id", "unit_no", "topic", "outcomes"])
    w.writeheader()
    for it in items:
        w.writerow({k: (("'" + v) if isinstance(v, str) and v[:1] in FORMULA_START else v) for k, v in it.items()})
    name = secure_filename(f"topics_{items[0]['course_code']}_{items[0]['version_label']}.csv" if items else "topics.csv") or "topics.csv"
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
