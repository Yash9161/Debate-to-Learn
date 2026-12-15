"""/api/v2: knowledge base and the six "why this course" features per student and subject.

Access: admin for every course; faculty only for courses they are assigned to (checked in the service).
"""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify

from backend.ai.embedder import get_embedder
from backend.ai.media_models import get_vision_model
from backend.database.db import get_db
from backend.services import access, course_match_service, kb_service
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, query_int

bp = Blueprint("kb", __name__, url_prefix="/api/v2")


@bp.post("/courses/<int:course_id>/features")
@role_required("faculty", "admin")
def compute(course_id: int):
    out = kb_service.compute_for_course(get_db(), course_id, user=g.user, embedder=get_embedder(current_app),
                                        vision=get_vision_model(current_app))
    return jsonify(out), 201


@bp.get("/courses/<int:course_id>/features")
@role_required("faculty", "admin")
def list_features(course_id: int):
    return jsonify(kb_service.features_for_course(get_db(), course_id, user=g.user))


@bp.get("/courses/<int:course_id>/paths")
@role_required("faculty", "admin")
def paths(course_id: int):
    conn = get_db()
    course_match_service.require_course(conn, g.user, course_id)
    sid = query_int("student_id", default=0, minimum=1, maximum=10**9)
    ext = query_int("nptel_course_id", default=0, minimum=1, maximum=10**9)
    if not sid or not ext:
        raise ValidationError("Give student_id and nptel_course_id.", "student_id" if not sid else "nptel_course_id")
    access.require_student(conn, g.user, sid)
    return jsonify({"items": kb_service.student_paths(conn, course_id, sid, ext)})
