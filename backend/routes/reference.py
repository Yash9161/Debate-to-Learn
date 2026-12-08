"""/api reference data: departments, programs, academic periods, courses, grade scales.

Read: any signed-in user. Write: admin only.
"""
from __future__ import annotations

from typing import Callable

from flask import Blueprint, g, jsonify, request

from backend.database.db import get_db
from backend.models import academic, rows
from backend.services import academic_service, crud
from backend.services.errors import not_found
from backend.utils.security import login_required, role_required
from backend.utils.validation import ValidationError, json_body, query_int

bp = Blueprint("reference", __name__, url_prefix="/api")


def _register(path: str, entity: crud.Entity, list_rows: Callable) -> None:
    """GET/POST /api/<path>, PATCH/DELETE /api/<path>/<id>."""
    name = path.replace("-", "_")

    @login_required
    def list_view():
        return jsonify({"items": [dict(r) for r in list_rows()]})

    @role_required("admin")
    def create_view():
        row_id = crud.create(get_db(), entity, json_body(), user_id=g.user["id"])
        return jsonify({"id": row_id, "item": dict(rows.get(get_db(), entity.table, row_id))}), 201

    @role_required("admin")
    def update_view(row_id: int):
        crud.update(get_db(), entity, row_id, json_body(), user_id=g.user["id"])
        return jsonify({"item": dict(rows.get(get_db(), entity.table, row_id))})

    @role_required("admin")
    def delete_view(row_id: int):
        crud.delete(get_db(), entity, row_id, user_id=g.user["id"])
        return jsonify({"ok": True})

    bp.add_url_rule(f"/{path}", f"{name}_list", list_view, methods=["GET"])
    bp.add_url_rule(f"/{path}", f"{name}_create", create_view, methods=["POST"])
    bp.add_url_rule(f"/{path}/<int:row_id>", f"{name}_update", update_view, methods=["PATCH"])
    bp.add_url_rule(f"/{path}/<int:row_id>", f"{name}_delete", delete_view, methods=["DELETE"])


def _list_courses():
    try:
        dept = query_int("department_id", default=0, minimum=0, maximum=10**9) or None
        sem = query_int("semester", default=0, minimum=0, maximum=12) or None
    except ValidationError:
        raise
    q = (request.args.get("q") or "").strip()[:100] or None
    return academic.list_courses(get_db(), department_id=dept, semester=sem, q=q)


_register("departments", crud.DEPARTMENT, lambda: academic.list_departments(get_db()))
_register("programs", crud.PROGRAM, lambda: academic.list_programs(get_db()))
_register("periods", crud.PERIOD, lambda: academic.list_periods(get_db()))
_register("courses", crud.COURSE, _list_courses)


# ---------------------------------------------------------------- grade scales
@bp.get("/grade-scales")
@login_required
def grade_scales_list():
    conn = get_db()
    return jsonify({"items": [academic_service.grade_scale_json(conn, s) for s in academic.list_grade_scales(conn)]})


@bp.post("/grade-scales")
@role_required("admin")
def grade_scales_create():
    conn = get_db()
    scale_id = academic_service.create_grade_scale(conn, json_body(), user_id=g.user["id"])
    return jsonify({"id": scale_id, "item": academic_service.grade_scale_json(conn, rows.get(conn, "grade_scales",
                                                                                            scale_id))}), 201


@bp.put("/grade-scales/<int:scale_id>/points")
@role_required("admin")
def grade_scales_points(scale_id: int):
    conn = get_db()
    body = json_body()
    academic_service.replace_grade_points(conn, scale_id, body.get("points"), user_id=g.user["id"])
    return jsonify({"item": academic_service.grade_scale_json(conn, rows.get(conn, "grade_scales", scale_id))})


@bp.patch("/grade-scales/<int:scale_id>")
@role_required("admin")
def grade_scales_status(scale_id: int):
    conn = get_db()
    academic_service.set_grade_scale_status(conn, scale_id, json_body(), user_id=g.user["id"])
    scale = rows.get(conn, "grade_scales", scale_id)
    if scale is None:
        raise not_found("Grade scale")
    return jsonify({"item": academic_service.grade_scale_json(conn, scale)})
