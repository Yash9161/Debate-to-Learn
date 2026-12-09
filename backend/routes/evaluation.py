"""Evaluation report and explanation-quality ratings."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from backend.database.db import get_db
from backend.services import evaluation_service
from backend.utils.security import role_required
from backend.utils.validation import json_body

bp = Blueprint("evaluation", __name__, url_prefix="/api")


@bp.get("/evaluation/report")
@role_required("faculty", "admin")
def report():
    return jsonify(evaluation_service.report(get_db()))


@bp.put("/recommendations/<int:rec_id>/explanation-rating")
@role_required("student", "faculty")
def rate(rec_id: int):
    out = evaluation_service.rate_explanation(get_db(), rec_id, json_body(), viewer=g.user)
    return jsonify(out), 200 if out["updated"] else 201
