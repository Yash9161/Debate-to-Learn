"""Explanations, why-not, and Honours eligibility / rule management."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from backend.database.db import get_db
from backend.models import academic
from backend.services import access, evaluation_service, explanation_service, honours_service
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


# ---------------------------------------------------------------- Honours
@bp.get("/student/me/honours")
@role_required("student")
def my_honours():
    conn = get_db()
    return jsonify(honours_service.evaluate(conn, _my_student_id(conn)))


@bp.get("/students/<int:student_id>/honours")
@role_required("faculty", "admin")
def student_honours(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(honours_service.evaluate(conn, student_id))


@bp.get("/honours/sets")
@role_required("faculty", "admin")
def honours_sets():
    return jsonify({"items": honours_service.list_sets(get_db()), "criteria": honours_service.CRITERIA,
                    "operators": list(honours_service.OPS)})


@bp.post("/honours/sets")
@role_required("admin")
def honours_set_create():
    sid = honours_service.create_set(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"id": sid, "items": honours_service.list_sets(get_db())}), 201


@bp.post("/honours/sets/<int:set_id>/rules")
@role_required("admin")
def honours_rule_add(set_id: int):
    honours_service.add_rule(get_db(), set_id, json_body(), user_id=g.user["id"])
    return jsonify({"items": honours_service.list_sets(get_db())}), 201


@bp.delete("/honours/rules/<int:rule_id>")
@role_required("admin")
def honours_rule_delete(rule_id: int):
    honours_service.delete_rule(get_db(), rule_id, user_id=g.user["id"])
    return jsonify({"items": honours_service.list_sets(get_db())})


@bp.post("/honours/sets/<int:set_id>/confirm")
@role_required("admin")
def honours_set_confirm(set_id: int):
    honours_service.confirm_set(get_db(), set_id, json_body(), user_id=g.user["id"])
    return jsonify({"items": honours_service.list_sets(get_db())})


@bp.post("/honours/sets/<int:set_id>/activate")
@role_required("admin")
def honours_set_activate(set_id: int):
    honours_service.activate_set(get_db(), set_id, user_id=g.user["id"])
    return jsonify({"items": honours_service.list_sets(get_db())})


@bp.post("/honours/sets/<int:set_id>/retire")
@role_required("admin")
def honours_set_retire(set_id: int):
    honours_service.retire_set(get_db(), set_id, user_id=g.user["id"])
    return jsonify({"items": honours_service.list_sets(get_db())})
