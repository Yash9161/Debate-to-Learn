"""/api/dashboard/<role>: aggregates for each role's home page."""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify

from backend.ai.embedder import get_embedder
from backend.database.db import get_db
from backend.models import academic
from backend.services import dashboard_service
from backend.services.errors import not_found
from backend.utils.security import role_required

bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@bp.get("/student")
@role_required("student")
def student():
    conn = get_db()
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return jsonify(dashboard_service.student(conn, sid))


@bp.get("/faculty")
@role_required("faculty")
def faculty():
    return jsonify(dashboard_service.faculty(get_db(), g.user))


@bp.get("/admin")
@role_required("admin")
def admin():
    return jsonify(dashboard_service.admin(get_db(), get_embedder(current_app).status()))
