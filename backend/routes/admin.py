"""/api/admin: admin-only endpoints."""
from __future__ import annotations

import json

from flask import Blueprint, jsonify, request

from backend.database.db import get_db
from backend.models import activity_log
from backend.utils.errors import error_response
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, query_int

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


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
