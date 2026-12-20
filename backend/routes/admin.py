"""/api/admin: admin-only endpoints."""
from __future__ import annotations

import json

from flask import Blueprint, Response, g, jsonify, request

from backend.database.db import get_db
from backend.models import activity_log, users
from backend.services import academic_service, advanced_service, auth_service, import_service
from backend.services.errors import ServiceError, not_found
from backend.utils.errors import error_response
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, json_body, query_int

bp = Blueprint("admin", __name__, url_prefix="/api/admin")

_USER_FIELDS = ("id", "username", "role", "full_name", "email", "is_active", "created_at",
                "last_login_at", "must_change_password")


def _user_json(row) -> dict:
    out = {k: row[k] for k in _USER_FIELDS}
    for k in ("has_password", "faculty_id", "student_id"):
        if k in row.keys():
            out[k] = row[k]
    return out


# ---------------------------------------------------------------- users
@bp.get("/users")
@role_required("admin")
def users_list():
    role = request.args.get("role") or None
    if role is not None and role not in auth_service.ROLES:
        raise ValidationError("'role' must be student, faculty or admin.", "role")
    active_raw = request.args.get("active")
    if active_raw not in (None, "", "0", "1"):
        raise ValidationError("'active' must be 0 or 1.", "active")
    active = int(active_raw) if active_raw else None
    q = (request.args.get("q") or "").strip()[:100] or None
    return jsonify({"items": [_user_json(r) for r in users.list_users(get_db(), role=role, active=active, q=q)]})


@bp.post("/users")
@role_required("admin")
def users_create_admin():
    """Creates admin accounts. Faculty and student accounts are created with their
    profiles via /api/faculty and /api/students."""
    body = json_body()
    if body.get("role", "admin") != "admin":
        raise ServiceError("invalid_request",
                           "Create faculty and student accounts from the Faculty and Students pages.", 400, "role")
    body.pop("role", None)
    res = academic_service.create_admin_account(get_db(), body, admin_id=g.user["id"])
    return jsonify(res), 201


@bp.patch("/users/<int:user_id>")
@role_required("admin")
def users_update(user_id: int):
    conn = get_db()
    academic_service.update_user_account(conn, user_id, json_body(), admin_id=g.user["id"])
    row = users.get_by_id(conn, user_id)
    return jsonify({"item": _user_json(row)})


@bp.post("/users/bulk-status")
@role_required("admin")
def users_bulk_status():
    """Deactivate or reactivate the selected accounts (all-or-nothing). Body: {"ids": [...], "is_active": bool}."""
    return jsonify(academic_service.set_users_active(get_db(), json_body(), admin_id=g.user["id"]))


@bp.post("/users/<int:user_id>/password")
@role_required("admin")
def users_set_password(user_id: int):
    """Body: {"password": "..."} or {"generate": true}. The user must change it at next sign-in."""
    body = json_body()
    password = body.get("password")
    if password is not None and not isinstance(password, str):
        raise ValidationError("'password' must be text.", "password")
    if password is None and body.get("generate") is not True:
        raise ValidationError("Provide a password or set generate to true.", "password")
    generated = auth_service.admin_set_password(get_db(), user_id, password, admin_id=g.user["id"])
    return jsonify({"ok": True, "temporary_password": generated})


# ---------------------------------------------------------------- CSV import
@bp.post("/import/<kind>")
@role_required("admin")
def import_csv(kind: str):
    mode = request.args.get("mode", "preview")
    if mode not in ("preview", "commit"):
        raise ValidationError("'mode' must be preview or commit.", "mode")
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise ValidationError("Choose a CSV file to upload.", "file")
    if not upload.filename.lower().endswith((".csv", ".xlsx")):
        raise ValidationError("Only .csv and .xlsx files are accepted.", "file")
    generate = request.form.get("generate_passwords") in ("1", "true", "on")
    result = import_service.run_import(get_db(), kind, upload.read(), commit=mode == "commit",
                                       admin_id=g.user["id"], generate_passwords=generate,
                                       filename=upload.filename)
    return jsonify(result)


@bp.get("/import/<kind>/template")
@role_required("admin")
def import_template(kind: str):
    data, mimetype, name = import_service.template(kind, request.args.get("format", "csv"))
    return Response(data, mimetype=mimetype, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.get("/import/<kind>/columns")
@role_required("admin")
def import_columns(kind: str):
    k = import_service.KINDS.get(kind)
    if k is None:
        raise not_found("Import type")
    return jsonify({"kind": kind, "required": list(k.required), "optional": list(k.optional)})


@bp.get("/audit-log")
@role_required("admin")
def audit_log():
    try:
        limit = query_int("limit", default=50, minimum=1, maximum=200)
        offset = query_int("offset", default=0, minimum=0, maximum=10_000_000)
    except ValidationError as exc:
        return error_response(400, "invalid_request", exc.message)
    action = (request.args.get("action") or "").strip() or None
    if action is not None and len(action) > 64:
        return error_response(400, "invalid_request", "'action' is too long.")

    conn = get_db()
    items = []
    for r in activity_log.list_recent(conn, limit=limit, offset=offset, action=action):
        items.append({
            "id": r["id"], "created_at": r["created_at"], "action": r["action"],
            "user_id": r["user_id"], "username": r["username"], "role": r["role"],
            "entity_type": r["entity_type"], "entity_id": r["entity_id"],
            "details": json.loads(r["details_json"]) if r["details_json"] else None,
            "ip_address": r["ip_address"],
        })
    return jsonify({
        "items": items, "total": activity_log.count(conn, action), "limit": limit, "offset": offset,
        "actions": activity_log.distinct_actions(conn),
    })


# ---------------------------------------------------------------- Advanced (v2 tuning values)
@bp.get("/advanced-settings")
@role_required("admin")
def advanced_settings():
    return jsonify({"items": advanced_service.list_settings(get_db())})


@bp.patch("/advanced-settings")
@role_required("admin")
def advanced_settings_update():
    return jsonify({"items": advanced_service.update(get_db(), json_body(), user=g.user)})
