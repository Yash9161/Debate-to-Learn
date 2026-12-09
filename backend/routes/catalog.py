"""Course-catalogue collection (admin)."""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify

from backend.database.db import get_db
from backend.services import catalog_runner, catalog_service
from backend.services.fields import Field, clean
from backend.utils.security import role_required
from backend.utils.validation import json_body

bp = Blueprint("catalog", __name__, url_prefix="/api/catalog")


@bp.get("/status")
@role_required("admin")
def status():
    return jsonify(catalog_service.status(get_db()))


@bp.post("/collect")
@role_required("admin")
def collect():
    v = clean({"source": Field("choice", required=True, choices=tuple(catalog_service.SOURCES), label="Source")}, json_body())
    conn = get_db()
    run_id = catalog_runner.run_now(current_app._get_current_object(), conn, v["source"], trigger="manual", user_id=g.user["id"])
    return jsonify({"run_id": run_id, "status": catalog_service.status(conn)}), 202


@bp.post("/runs/<int:run_id>/stop")
@role_required("admin")
def stop(run_id: int):
    conn = get_db()
    catalog_service.request_stop(conn, run_id, user_id=g.user["id"])
    return jsonify(catalog_service.status(conn))


@bp.post("/settings")
@role_required("admin")
def update_settings():
    return jsonify(catalog_service.update_settings(get_db(), json_body(), user_id=g.user["id"]))


@bp.post("/courses/<int:course_id>/hidden")
@role_required("admin")
def hide(course_id: int):
    v = clean({"hidden": Field("bool", required=True, label="Hidden")}, json_body())
    catalog_service.set_hidden(get_db(), course_id, bool(v["hidden"]), user_id=g.user["id"])
    return jsonify({"id": course_id, "hidden": bool(v["hidden"])})
