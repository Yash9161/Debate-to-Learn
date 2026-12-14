"""Recommendations, prerequisites and recommendation weights."""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify

from backend.ai.embedder import get_embedder
from backend.ai.media_models import get_vision_model

from backend.database.db import get_db
from backend.models import academic
from backend.services import access, prerequisite_service, recommendation_service
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import json_body

bp = Blueprint("recommendations", __name__, url_prefix="/api")


def _models() -> dict:
    """Text and image models for the optional multimodal step (never downloaded from here)."""
    return {"text_embedder": get_embedder(current_app), "vision": get_vision_model(current_app)}


def _my_student_id(conn) -> int:
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return sid


# ---------------------------------------------------------------- recommendations
@bp.get("/student/me/recommendations")
@role_required("student")
def my_recommendations():
    conn = get_db()
    return jsonify(recommendation_service.latest(conn, _my_student_id(conn)))


@bp.post("/student/me/recommendations/run")
@role_required("student")
def my_recommendations_run():
    conn = get_db()
    sid = _my_student_id(conn)
    recommendation_service.run_for_student(conn, sid, user_id=g.user["id"], **_models())
    return jsonify(recommendation_service.latest(conn, sid)), 201


@bp.get("/students/<int:student_id>/recommendations")
@role_required("faculty", "admin")
def student_recommendations(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(recommendation_service.latest(conn, student_id))


@bp.post("/students/<int:student_id>/recommendations/run")
@role_required("faculty", "admin")
def student_recommendations_run(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    recommendation_service.run_for_student(conn, student_id, user_id=g.user["id"], **_models())
    return jsonify(recommendation_service.latest(conn, student_id)), 201


# ---------------------------------------------------------------- prerequisites
@bp.get("/prerequisites")
@role_required("faculty", "admin")
def prerequisites():
    conn = get_db()
    return jsonify({"items": prerequisite_service.list_edges(conn), "report": prerequisite_service.report(conn)})


@bp.post("/prerequisites")
@role_required("faculty", "admin")
def prerequisites_add():
    eid = prerequisite_service.add_edge(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"id": eid}), 201


@bp.delete("/prerequisites/<int:edge_id>")
@role_required("faculty", "admin")
def prerequisites_delete(edge_id: int):
    prerequisite_service.delete_edge(get_db(), edge_id, user_id=g.user["id"])
    return jsonify({"ok": True})


# ---------------------------------------------------------------- weights
@bp.get("/config/weights")
@role_required("faculty", "admin")
def weights():
    return jsonify({"items": prerequisite_service.list_weights(get_db())})


@bp.post("/config/weights")
@role_required("admin")
def weights_set():
    wid = prerequisite_service.set_weights(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"id": wid, "items": prerequisite_service.list_weights(get_db())}), 201
