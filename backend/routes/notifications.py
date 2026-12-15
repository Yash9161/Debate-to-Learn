"""/api/notifications: messages, tickets and app notices for every signed-in role.

Access: any signed-in user sees only conversations they are part of (checked in notification_service). Who may
raise a ticket to whom is enforced in the service: students to faculty only; faculty to admins or faculty.
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from backend.database.db import get_db
from backend.models import academic
from backend.services import notification_service as svc
from backend.utils.security import login_required, role_required
from backend.utils.validation import json_body

bp = Blueprint("notifications", __name__, url_prefix="/api")


def _student_check(conn) -> None:
    """A student's own Minor Degree notice is sent the first time they look (once per rule set)."""
    if g.user["role"] == "student":
        sid = academic.student_id_for_user(conn, g.user["id"])
        if sid is not None:
            svc.notify_minor_degree(conn, student_ids=[sid])


@bp.get("/notifications")
@login_required
def listing():
    conn = get_db()
    _student_check(conn)
    return jsonify(svc.conversations(conn, user=g.user, kind=request.args.get("kind") or None))


@bp.get("/notifications/unread-count")
@login_required
def unread():
    conn = get_db()
    _student_check(conn)
    return jsonify({"unread": svc.unread_count(conn, g.user["id"])})


@bp.get("/notifications/recipients")
@login_required
def recipients():
    return jsonify(svc.recipients(get_db(), user=g.user, q=request.args.get("q")))


@bp.post("/notifications")
@login_required
def send():
    conn = get_db()
    mid = svc.send(conn, json_body(), user=g.user)
    return jsonify({"id": mid, **svc.conversation(conn, mid, user=g.user)}), 201


@bp.post("/notifications/read-all")
@login_required
def read_all():
    return jsonify({"marked": svc.mark_all_read(get_db(), user=g.user)})


@bp.get("/notifications/<int:message_id>")
@login_required
def one(message_id: int):
    return jsonify(svc.conversation(get_db(), message_id, user=g.user))


@bp.post("/notifications/<int:message_id>/read")
@login_required
def read(message_id: int):
    conn = get_db()
    return jsonify({"marked": svc.mark_read(conn, message_id, user=g.user), "unread": svc.unread_count(conn, g.user["id"])})


@bp.post("/notifications/<int:message_id>/reply")
@login_required
def reply(message_id: int):
    conn = get_db()
    svc.reply(conn, message_id, json_body(), user=g.user)
    return jsonify(svc.conversation(conn, message_id, user=g.user)), 201


@bp.post("/notifications/<int:message_id>/status")
@login_required
def status(message_id: int):
    conn = get_db()
    svc.set_status(conn, message_id, json_body(), user=g.user)
    return jsonify(svc.conversation(conn, message_id, user=g.user))


@bp.post("/minor-degree/notify")
@role_required("admin")
def minor_degree_notify():
    return jsonify(svc.notify_minor_degree(get_db(), actor_id=g.user["id"]))
