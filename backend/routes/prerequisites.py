"""Prerequisite edges between courses and topics (NetworkX graph checks live in the service)."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from backend.database.db import get_db
from backend.services import prerequisite_service
from backend.utils.security import role_required
from backend.utils.validation import json_body

bp = Blueprint("prerequisites", __name__, url_prefix="/api")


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
