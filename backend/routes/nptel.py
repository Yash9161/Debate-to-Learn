"""/api/nptel: NPTEL courses, runs and modules. Read: signed-in users. Change: admin."""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from backend.database.db import get_db
from backend.services import nptel_service
from backend.utils.security import login_required, role_required
from backend.utils.validation import query_int, ValidationError, json_body

bp = Blueprint("nptel", __name__, url_prefix="/api/nptel")

STATUS_FILTERS = {"verified", "unverified", "stale", "sample", "running", "upcoming", "ended", "unknown",
                  "collected", "self_paced", "hidden"}


@bp.get("/courses")
@login_required
def courses_list():
    q = (request.args.get("q") or "").strip()[:100] or None
    status = request.args.get("status") or None
    if status is not None and status not in STATUS_FILTERS:
        raise ValidationError(f"'status' must be one of: {', '.join(sorted(STATUS_FILTERS))}.", "status")
    provider = (request.args.get("provider") or "").strip()[:100] or None
    limit = query_int("limit", default=0, minimum=0, maximum=100000)       # 0 = all (pickers need the full list)
    items = nptel_service.list_courses(get_db(), q=q, status=status, provider=provider)
    return jsonify({"items": items[:limit] if limit else items, "total": len(items)})


@bp.get("/courses/<int:course_id>")
@login_required
def courses_get(course_id: int):
    return jsonify({"item": nptel_service.course_detail(get_db(), course_id)})


@bp.post("/courses")
@role_required("admin")
def courses_create():
    cid = nptel_service.create_course(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"id": cid, "item": nptel_service.course_detail(get_db(), cid)}), 201


@bp.patch("/courses/<int:course_id>")
@role_required("admin")
def courses_update(course_id: int):
    nptel_service.update_course(get_db(), course_id, json_body(), user_id=g.user["id"])
    return jsonify({"item": nptel_service.course_detail(get_db(), course_id)})


@bp.delete("/courses/<int:course_id>")
@role_required("admin")
def courses_delete(course_id: int):
    nptel_service.delete_course(get_db(), course_id, user_id=g.user["id"])
    return jsonify({"ok": True})


@bp.post("/courses/<int:course_id>/verification")
@role_required("admin")
def courses_verify(course_id: int):
    nptel_service.set_verification(get_db(), course_id, json_body(), user_id=g.user["id"])
    return jsonify({"item": nptel_service.course_detail(get_db(), course_id)})


@bp.post("/courses/<int:course_id>/runs")
@role_required("admin")
def runs_add(course_id: int):
    nptel_service.add_run(get_db(), course_id, json_body(), user_id=g.user["id"])
    return jsonify({"item": nptel_service.course_detail(get_db(), course_id)}), 201


@bp.patch("/runs/<int:run_id>")
@role_required("admin")
def runs_update(run_id: int):
    nptel_service.update_run(get_db(), run_id, json_body(), user_id=g.user["id"])
    return jsonify({"ok": True})


@bp.delete("/runs/<int:run_id>")
@role_required("admin")
def runs_delete(run_id: int):
    nptel_service.delete_run(get_db(), run_id, user_id=g.user["id"])
    return jsonify({"ok": True})


@bp.post("/courses/<int:course_id>/modules")
@role_required("admin")
def modules_add(course_id: int):
    nptel_service.add_module(get_db(), course_id, json_body(), user_id=g.user["id"])
    return jsonify({"item": nptel_service.course_detail(get_db(), course_id)}), 201


@bp.patch("/modules/<int:module_id>")
@role_required("admin")
def modules_update(module_id: int):
    nptel_service.update_module(get_db(), module_id, json_body(), user_id=g.user["id"])
    return jsonify({"ok": True})


@bp.delete("/modules/<int:module_id>")
@role_required("admin")
def modules_delete(module_id: int):
    nptel_service.delete_module(get_db(), module_id, user_id=g.user["id"])
    return jsonify({"ok": True})
