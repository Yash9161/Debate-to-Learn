"""Explanations, why-not, and Minor Degree eligibility / rule management."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from backend.database.db import get_db
from backend.models import academic
from backend.services import access, evaluation_service, explanation_service, minor_degree_service
from backend.services.errors import not_found
from backend.utils.security import login_required, role_required
from backend.utils.validation import json_body

bp = Blueprint("explain", __name__, url_prefix="/api")


def _my_student_id(conn) -> int:
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return sid


@bp.get("/recommendations/<int:rec_id>/explanation")
@login_required
def explanation(rec_id: int):
    conn = get_db()
    out = explanation_service.explanation(conn, rec_id, viewer=g.user)
    out["my_rating"] = evaluation_service.my_rating(conn, rec_id, g.user["id"])
    out["can_rate"] = g.user["role"] in ("student", "faculty")
    return jsonify(out)


@bp.get("/student/me/why-not/<int:nptel_id>")
@role_required("student")
def my_why_not(nptel_id: int):
    conn = get_db()
    return jsonify(explanation_service.why_not(conn, _my_student_id(conn), nptel_id, viewer=g.user))


@bp.get("/students/<int:student_id>/why-not/<int:nptel_id>")
@role_required("faculty", "admin")
def why_not(student_id: int, nptel_id: int):
    return jsonify(explanation_service.why_not(get_db(), student_id, nptel_id, viewer=g.user))


# ---------------------------------------------------------------- Minor Degree
@bp.get("/student/me/minor-degree")
@role_required("student")
def my_minor_degree():
    conn = get_db()
    return jsonify(minor_degree_service.evaluate(conn, _my_student_id(conn)))


@bp.get("/students/<int:student_id>/minor-degree")
@role_required("faculty", "admin")
def student_minor_degree(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(minor_degree_service.evaluate(conn, student_id))


@bp.get("/minor-degree/sets")
@role_required("faculty", "admin")
def minor_degree_sets():
    return jsonify({"items": minor_degree_service.list_sets(get_db()), "criteria": minor_degree_service.CRITERIA,
                    "operators": list(minor_degree_service.OPS)})


@bp.post("/minor-degree/sets")
@role_required("admin")
def minor_degree_set_create():
    sid = minor_degree_service.create_set(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"id": sid, "items": minor_degree_service.list_sets(get_db())}), 201


@bp.post("/minor-degree/sets/<int:set_id>/rules")
@role_required("admin")
def minor_degree_rule_add(set_id: int):
    minor_degree_service.add_rule(get_db(), set_id, json_body(), user_id=g.user["id"])
    return jsonify({"items": minor_degree_service.list_sets(get_db())}), 201


@bp.delete("/minor-degree/rules/<int:rule_id>")
@role_required("admin")
def minor_degree_rule_delete(rule_id: int):
    minor_degree_service.delete_rule(get_db(), rule_id, user_id=g.user["id"])
    return jsonify({"items": minor_degree_service.list_sets(get_db())})


@bp.post("/minor-degree/sets/<int:set_id>/confirm")
@role_required("admin")
def minor_degree_set_confirm(set_id: int):
    minor_degree_service.confirm_set(get_db(), set_id, json_body(), user_id=g.user["id"])
    return jsonify({"items": minor_degree_service.list_sets(get_db())})


@bp.post("/minor-degree/sets/<int:set_id>/activate")
@role_required("admin")
def minor_degree_set_activate(set_id: int):
    minor_degree_service.activate_set(get_db(), set_id, user_id=g.user["id"])
    return jsonify({"items": minor_degree_service.list_sets(get_db())})


@bp.post("/minor-degree/sets/<int:set_id>/retire")
@role_required("admin")
def minor_degree_set_retire(set_id: int):
    minor_degree_service.retire_set(get_db(), set_id, user_id=g.user["id"])
    return jsonify({"items": minor_degree_service.list_sets(get_db())})
