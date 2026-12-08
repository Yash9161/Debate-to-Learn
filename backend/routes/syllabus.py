"""/api/syllabus: syllabus versions (faculty and admin).

Reading: any faculty or admin. Changing: faculty assigned to the course, or admin
(checked in the service).
"""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request, send_file

from backend.database.db import get_db
from backend.models import syllabus as model
from backend.services import syllabus_service
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import json_body, query_int

bp = Blueprint("syllabus", __name__, url_prefix="/api/syllabus")


def _detail(version_id: int):
    conn = get_db()
    v = model.get_version(conn, version_id)
    if v is None:
        raise not_found("Syllabus version")
    return syllabus_service.version_json(conn, v, g.user, detail=True)


@bp.get("")
@role_required("faculty", "admin")
def list_versions():
    course = query_int("course_id", default=0, minimum=0, maximum=10**9) or None
    mine = request.args.get("mine") == "1"
    return jsonify({"items": syllabus_service.list_for_user(get_db(), g.user, course, mine)})


@bp.get("/<int:version_id>")
@role_required("faculty", "admin")
def get_version(version_id: int):
    return jsonify({"item": _detail(version_id)})


@bp.post("/manual")
@role_required("faculty", "admin")
def create_manual():
    vid = syllabus_service.create_manual(get_db(), json_body(), user=g.user)
    return jsonify({"id": vid, "item": _detail(vid)}), 201


@bp.post("/upload")
@role_required("faculty", "admin")
def upload():
    upload = request.files.get("file")
    form = {k: v for k, v in request.form.items() if k in syllabus_service.VERSION_FIELDS}
    vid = syllabus_service.create_from_pdf(
        get_db(), form, upload.filename if upload else None, upload.read() if upload else b"",
        user=g.user, upload_root=current_app.config["UPLOAD_DIR"])
    return jsonify({"id": vid, "item": _detail(vid)}), 201


@bp.put("/<int:version_id>/content")
@role_required("faculty", "admin")
def save_content(version_id: int):
    syllabus_service.save_content(get_db(), version_id, json_body(), user=g.user)
    return jsonify({"item": _detail(version_id)})


@bp.patch("/<int:version_id>")
@role_required("faculty", "admin")
def update_details(version_id: int):
    syllabus_service.update_details(get_db(), version_id, json_body(), user=g.user)
    return jsonify({"item": _detail(version_id)})


@bp.post("/<int:version_id>/approve")
@role_required("faculty", "admin")
def approve(version_id: int):
    syllabus_service.approve(get_db(), version_id, user=g.user)
    return jsonify({"item": _detail(version_id)})


@bp.post("/<int:version_id>/revise")
@role_required("faculty", "admin")
def revise(version_id: int):
    vid = syllabus_service.revise(get_db(), version_id, json_body(), user=g.user)
    return jsonify({"id": vid, "item": _detail(vid)}), 201


@bp.delete("/<int:version_id>")
@role_required("faculty", "admin")
def delete_draft(version_id: int):
    syllabus_service.delete_draft(get_db(), version_id, user=g.user, upload_root=current_app.config["UPLOAD_DIR"])
    return jsonify({"ok": True})


@bp.get("/<int:version_id>/file")
@role_required("faculty", "admin")
def download_file(version_id: int):
    path, name = syllabus_service.file_path(get_db(), version_id, current_app.config["UPLOAD_DIR"])
    return send_file(path, mimetype="application/pdf", as_attachment=True, download_name=name)
