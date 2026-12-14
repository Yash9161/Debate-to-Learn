"""Learning paths and the Academic Knowledge Graph API."""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from backend.database.db import get_db
from backend.models import academic
from backend.services import access, kg_service, path_service
from backend.services.errors import not_found
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, query_int

bp = Blueprint("kg", __name__, url_prefix="/api")


def _my_student_id(conn) -> int:
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return sid


# ---------------------------------------------------------------- learning paths
@bp.get("/student/me/path")
@role_required("student")
def my_path():
    conn = get_db()
    return jsonify(path_service.latest(conn, _my_student_id(conn)))


@bp.post("/student/me/path/build")
@role_required("student")
def my_path_build():
    conn = get_db()
    sid = _my_student_id(conn)
    path_service.build_for_student(conn, sid, user_id=g.user["id"])
    return jsonify(path_service.latest(conn, sid)), 201


@bp.get("/students/<int:student_id>/path")
@role_required("faculty", "admin")
def student_path(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(path_service.latest(conn, student_id))


@bp.post("/students/<int:student_id>/path/build")
@role_required("faculty", "admin")
def student_path_build(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    path_service.build_for_student(conn, student_id, user_id=g.user["id"])
    return jsonify(path_service.latest(conn, student_id)), 201


# ---------------------------------------------------------------- knowledge graph
def _key_arg(name: str) -> str:
    k = (request.args.get(name) or "").strip()
    if not k or ":" not in k or len(k) > 40:
        raise ValidationError(f"'{name}' must look like course:1.", name)
    return k


@bp.get("/kg/summary")
@role_required("faculty", "admin")
def kg_summary():
    return jsonify(kg_service.summary(get_db()))


@bp.get("/kg/node")
@role_required("faculty", "admin")
def kg_node():
    return jsonify(kg_service.node_detail(get_db(), _key_arg("key"), user=g.user))


@bp.get("/kg/graph")
@role_required("faculty", "admin")
def kg_graph():
    depth = query_int("depth", default=1, minimum=1, maximum=2)
    return jsonify(kg_service.subgraph(get_db(), _key_arg("focus"), depth, user=g.user))


@bp.get("/kg/search")
@role_required("faculty", "admin")
def kg_search():
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        raise ValidationError("Type at least 2 characters.", "q")
    return jsonify({"items": kg_service.search(get_db(), q[:100], user=g.user)})
