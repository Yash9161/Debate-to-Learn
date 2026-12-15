"""Evaluation report."""
from __future__ import annotations

from flask import Blueprint, jsonify

from backend.database.db import get_db
from backend.services import evaluation_service
from backend.utils.security import role_required

bp = Blueprint("evaluation", __name__, url_prefix="/api")


@bp.get("/evaluation/report")
@role_required("faculty", "admin")
def report():
    return jsonify(evaluation_service.report(get_db()))
