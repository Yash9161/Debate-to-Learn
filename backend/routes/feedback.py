"""Faculty feedback on recommendations and the gated feedback-based weight update."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from backend.database.db import get_db
from backend.models import academic
from backend.services import feedback_service, prerequisite_service
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import json_body

bp = Blueprint("feedback", __name__, url_prefix="/api")


@bp.put("/recommendations/<int:rec_id>/feedback")
@role_required("faculty")
def give_feedback(rec_id: int):
    out = feedback_service.submit(get_db(), rec_id, json_body(), user_id=g.user["id"])
    return jsonify(out), 200 if out["updated"] else 201


@bp.get("/students/<int:student_id>/recommendations/feedback")
@role_required("faculty", "admin")
def student_feedback(student_id: int):
    conn = get_db()
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    return jsonify(feedback_service.for_latest_run(conn, student_id, viewer_id=g.user["id"]))


@bp.get("/feedback/summary")
@role_required("faculty", "admin")
def summary():
    return jsonify(feedback_service.summary(get_db()))


@bp.post("/feedback/learning/settings")
@role_required("admin")
def learning_settings():
    return jsonify(feedback_service.update_settings(get_db(), json_body(), user_id=g.user["id"]))


@bp.post("/feedback/learning/apply")
@role_required("admin")
def learning_apply():
    conn = get_db()
    wid = feedback_service.apply(conn, user_id=g.user["id"])
    return jsonify({"id": wid, "summary": feedback_service.summary(conn),
                    "items": prerequisite_service.list_weights(conn)}), 201


@bp.post("/config/weights/<int:weight_set_id>/activate")
@role_required("admin")
def activate_weights(weight_set_id: int):
    conn = get_db()
    feedback_service.activate_weight_set(conn, weight_set_id, user_id=g.user["id"])
    return jsonify({"items": prerequisite_service.list_weights(conn)})
