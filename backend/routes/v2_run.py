"""/api/v2: Run, Publish, Rerun and Decline per-subject recommendations, and list them with filters.

Access: admin for every course; faculty only for courses they are assigned to (checked in the service).
"""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from backend.ai.embedder import get_embedder
from backend.ai.media_models import get_vision_model
from backend.database.db import get_db
from backend.services import v2_recommendation_service as svc
from backend.utils.security import role_required
from backend.utils.validation import json_body, query_int

bp = Blueprint("v2_run", __name__, url_prefix="/api/v2")


@bp.post("/courses/<int:course_id>/run")
@role_required("faculty", "admin")
def run(course_id: int):
    out = svc.run(get_db(), course_id, json_body(), user=g.user, embedder=get_embedder(current_app),
                  vision=get_vision_model(current_app))
    return jsonify(out), 201


@bp.post("/courses/<int:course_id>/publish")
@role_required("faculty", "admin")
def publish(course_id: int):
    return jsonify(svc.publish(get_db(), course_id, json_body(), user=g.user))


@bp.post("/recommendations/<int:rec_id>/decline")
@role_required("faculty", "admin")
def decline(rec_id: int):
    return jsonify({"item": svc.decline(get_db(), rec_id, json_body(), user=g.user)})


@bp.get("/recommendations")
@role_required("faculty", "admin")
def listing():
    a = request.args
    return jsonify(svc.list_recommendations(
        get_db(), user=g.user, course_id=query_int("course_id", default=0, minimum=1, maximum=10**9) or None,
        faculty=a.get("faculty"), student=a.get("student"), usn=a.get("usn"), status=a.get("status") or None,
        history=a.get("history") in ("1", "true")))


@bp.get("/recommendations/<int:rec_id>/events")
@role_required("faculty", "admin")
def events(rec_id: int):
    return jsonify({"items": svc.events(get_db(), rec_id, user=g.user)})
