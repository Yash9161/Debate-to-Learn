"""Faculty course profiles (description, picture), faculty-added courses and Auto match to NPTEL / MIT courses.

Access: admin for every course; faculty only for courses they are assigned to (checked in the service).
"""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request, send_file

from backend.ai.embedder import get_embedder
from backend.ai.media_models import get_vision_model
from backend.database.db import get_db
from backend.models import settings
from backend.services import course_match_service as svc
from backend.utils.security import role_required
from backend.utils.validation import json_body

bp = Blueprint("course_match", __name__, url_prefix="/api")


def _root():
    return current_app.config["UPLOAD_DIR"]


@bp.get("/courses/<int:course_id>/profile")
@role_required("faculty", "admin")
def profile(course_id: int):
    conn = get_db()
    svc.require_course(conn, g.user, course_id)
    return jsonify({"item": svc.profile(conn, course_id)})


@bp.patch("/courses/<int:course_id>/profile")
@role_required("faculty", "admin")
def profile_update(course_id: int):
    conn = get_db()
    svc.update_description(conn, course_id, json_body(), user=g.user)
    return jsonify({"item": svc.profile(conn, course_id)})


@bp.get("/courses/<int:course_id>/image")
@role_required("faculty", "admin")
def image_get(course_id: int):
    conn = get_db()
    svc.require_course(conn, g.user, course_id)
    return send_file(svc.image_path(conn, course_id, _root()), max_age=0)


@bp.post("/courses/<int:course_id>/image")
@role_required("faculty", "admin")
def image_set(course_id: int):
    conn = get_db()
    request.max_content_length = int(settings.get(conn, "course_match.max_image_mb")) * 1024 * 1024 + 64 * 1024
    f = request.files.get("file")
    svc.set_image(conn, course_id, f.filename if f else None, f.read() if f else b"", user=g.user, upload_root=_root())
    return jsonify({"item": svc.profile(conn, course_id)}), 201


@bp.delete("/courses/<int:course_id>/image")
@role_required("faculty", "admin")
def image_delete(course_id: int):
    conn = get_db()
    svc.delete_image(conn, course_id, user=g.user, upload_root=_root())
    return jsonify({"item": svc.profile(conn, course_id)})


@bp.post("/courses/<int:course_id>/auto-match")
@role_required("faculty", "admin")
def auto_match(course_id: int):
    conn = get_db()
    out = svc.auto_match(conn, course_id, user=g.user, embedder=get_embedder(current_app),
                         vision=get_vision_model(current_app), upload_root=_root())
    return jsonify(out), 201


@bp.get("/courses/<int:course_id>/matches")
@role_required("faculty", "admin")
def matches(course_id: int):
    conn = get_db()
    svc.require_course(conn, g.user, course_id)
    return jsonify({"items": svc.list_matches(conn, course_id)})


@bp.post("/courses/<int:course_id>/matches")
@role_required("faculty", "admin")
def match_add(course_id: int):
    conn = get_db()
    mid = svc.add_manual(conn, course_id, json_body(), user=g.user)
    return jsonify({"id": mid, "items": svc.list_matches(conn, course_id)}), 201


@bp.patch("/course-matches/<int:match_id>")
@role_required("faculty", "admin")
def match_decide(match_id: int):
    return jsonify({"item": svc.decide(get_db(), match_id, json_body(), user=g.user)})


@bp.post("/faculty/me/courses")
@role_required("faculty")
def faculty_add_course():
    conn = get_db()
    cid = svc.create_own_course(conn, json_body(), user=g.user)
    return jsonify({"id": cid, "item": svc.profile(conn, cid)}), 201
