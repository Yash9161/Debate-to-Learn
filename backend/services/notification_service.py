"""Notifications, messages and tickets for every role (asked for by Yash, 2026-12-15).

A conversation starts with a message, a ticket or an app notice and may have replies. Who may write to whom:

* a **message** may go from any signed-in person to any other active account;
* a **ticket** is a change request with a status (open / resolved). Students raise tickets to **faculty only**
  (never to an administrator); faculty raise tickets to administrators or other faculty; administrators handle
  tickets and do not raise them;
* a **notice** is written by the app itself (for example "you qualify for a Minor Degree").

Only the two people in a conversation can read it or reply. Only the person a ticket was sent to can mark it
resolved or open it again. Every rule is checked here, never only in the page.
"""
from __future__ import annotations

import sqlite3

from backend.database.db import transaction
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found

KINDS = ("message", "ticket", "notice")
# role of the sender -> roles a ticket may be sent to
TICKET_TO = {"student": ("faculty",), "faculty": ("admin", "faculty"), "admin": ()}
TICKET_RULE = ("Students can raise tickets to faculty only. Faculty can raise tickets to administrators or other "
               "faculty. Administrators handle tickets and do not raise them; send a message instead.")
NOW = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"
MAX_SUBJECT, MAX_BODY = 200, 4000


def _text(data: dict, field: str, max_len: int, label: str) -> str:
    v = data.get(field) if isinstance(data, dict) else None
    if not isinstance(v, str) or not v.strip():
        raise ServiceError("validation", f"{label} is required.", 400, field)
    v = v.strip()
    if len(v) > max_len:
        raise ServiceError("validation", f"{label} must be at most {max_len} characters.", 400, field)
    return v


def _user(conn, user_id) -> sqlite3.Row:
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1:
        raise ServiceError("validation", "Choose who the message is for.", 400, "recipient_id")
    u = conn.execute("SELECT id, full_name, role, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if u is None or not u["is_active"]:
        raise ServiceError("validation", "That person was not found or their account is switched off.", 400, "recipient_id")
    return u


def can_ticket(sender_role: str, recipient_role: str) -> bool:
    return recipient_role in TICKET_TO.get(sender_role, ())


# ---------------------------------------------------------------- send
def send(conn, data: dict, *, user) -> int:
    kind = data.get("kind", "message") if isinstance(data, dict) else None
    if kind not in ("message", "ticket"):
        raise ServiceError("validation", "Type must be message or ticket.", 400, "kind")
    to = _user(conn, data.get("recipient_id"))
    if to["id"] == user["id"]:
        raise ServiceError("validation", "You cannot send a message to yourself.", 400, "recipient_id")
    if kind == "ticket" and not can_ticket(user["role"], to["role"]):
        raise ServiceError("forbidden", TICKET_RULE, 403, "kind")
    subject = _text(data, "subject", MAX_SUBJECT, "Subject")
    body = _text(data, "body", MAX_BODY, "Message")
    with transaction(conn):
        mid = conn.execute(
            "INSERT INTO messages (sender_id, recipient_id, kind, subject, body, ticket_status) VALUES (?, ?, ?, ?, ?, ?)",
            (user["id"], to["id"], kind, subject, body, "open" if kind == "ticket" else None)).lastrowid
        log_event(conn, f"{kind}_sent", user_id=user["id"], entity_type="message", entity_id=mid,
                  details={"recipient_id": to["id"], "recipient_role": to["role"]})
    return mid


def notify(conn, recipient_id: int, subject: str, body: str, *, link: str | None = None, key: str | None = None) -> int | None:
    """An app notice. With a key, at most one notice is ever sent for it (returns None when it already exists)."""
    if key and conn.execute("SELECT 1 FROM messages WHERE dedupe_key = ?", (key,)).fetchone():
        return None
    return conn.execute("INSERT INTO messages (sender_id, recipient_id, kind, subject, body, link, dedupe_key) "
                        "VALUES (NULL, ?, 'notice', ?, ?, ?, ?)",
                        (recipient_id, subject[:MAX_SUBJECT], body[:MAX_BODY], link, key)).lastrowid


def open_ticket(conn, sender_id: int, recipient_id: int, subject: str, body: str, *, link: str | None = None) -> int:
    """A ticket raised by the app on someone's behalf (e.g. a student's change request goes to the subject's faculty)."""
    return conn.execute("INSERT INTO messages (sender_id, recipient_id, kind, subject, body, link, ticket_status) "
                        "VALUES (?, ?, 'ticket', ?, ?, ?, 'open')",
                        (sender_id, recipient_id, subject[:MAX_SUBJECT], body[:MAX_BODY], link)).lastrowid


# ---------------------------------------------------------------- read
def _root(conn, message_id: int, user) -> sqlite3.Row:
    m = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    if m is not None and m["parent_id"]:
        m = conn.execute("SELECT * FROM messages WHERE id = ?", (m["parent_id"],)).fetchone()
    if m is None or user["id"] not in (m["sender_id"], m["recipient_id"]):
        raise not_found("Conversation")    # 404, not 403: do not reveal that someone else's message exists
    return m


_PEOPLE = """SELECT m.*, su.full_name AS sender_name, su.role AS sender_role,
                    ru.full_name AS recipient_name, ru.role AS recipient_role
             FROM messages m LEFT JOIN users su ON su.id = m.sender_id JOIN users ru ON ru.id = m.recipient_id"""


def _who(d: dict) -> dict:
    if d["kind"] == "notice":
        d["sender_name"], d["sender_role"] = "DeepLearnEdu", "app"
    elif d["sender_id"] is None:
        d["sender_name"], d["sender_role"] = "Deleted account", None
    return d


def unread_count(conn, user_id: int) -> int:
    return conn.execute("SELECT COUNT(*) FROM messages WHERE recipient_id = ? AND read_at IS NULL", (user_id,)).fetchone()[0]


def conversations(conn, *, user, kind: str | None = None) -> dict:
    if kind is not None and kind not in KINDS:
        raise ServiceError("validation", f"Type must be one of: {', '.join(KINDS)}.", 400, "kind")
    where, params = ["m.parent_id IS NULL", "(m.sender_id = ? OR m.recipient_id = ?)"], [user["id"], user["id"]]
    if kind:
        where.append("m.kind = ?")
        params.append(kind)
    sql = (_PEOPLE.replace("SELECT m.*", """SELECT m.*,
               (SELECT COUNT(*) FROM messages r WHERE r.parent_id = m.id) AS replies,
               (SELECT COUNT(*) FROM messages x WHERE (x.id = m.id OR x.parent_id = m.id)
                   AND x.recipient_id = ? AND x.read_at IS NULL) AS unread,
               COALESCE((SELECT MAX(r.created_at) FROM messages r WHERE r.parent_id = m.id), m.created_at) AS last_at""")
           + " WHERE " + " AND ".join(where) + " ORDER BY last_at DESC, m.id DESC LIMIT 300")
    items = [_who(dict(r)) for r in conn.execute(sql, [user["id"], *params])]
    for i in items:
        i["direction"] = "sent" if i["sender_id"] == user["id"] else "received"
    return {"items": items, "unread": unread_count(conn, user["id"])}


def conversation(conn, message_id: int, *, user) -> dict:
    root = _root(conn, message_id, user)
    msgs = [_who(dict(r)) for r in conn.execute(_PEOPLE + " WHERE m.id = ? OR m.parent_id = ? ORDER BY m.created_at, m.id",
                                                (root["id"], root["id"]))]
    for m in msgs:
        m["mine"] = m["sender_id"] == user["id"]
    first = msgs[0]
    return {"item": {**first, "direction": "sent" if first["sender_id"] == user["id"] else "received"},
            "messages": msgs,
            "can_reply": root["kind"] != "notice" and root["sender_id"] is not None,
            "can_set_status": root["kind"] == "ticket" and root["recipient_id"] == user["id"]}


def mark_read(conn, message_id: int, *, user) -> int:
    root = _root(conn, message_id, user)
    with transaction(conn):
        n = conn.execute(f"UPDATE messages SET read_at = {NOW} WHERE (id = ? OR parent_id = ?) AND recipient_id = ? "
                         "AND read_at IS NULL", (root["id"], root["id"], user["id"])).rowcount
    return n


def mark_all_read(conn, *, user) -> int:
    with transaction(conn):
        return conn.execute(f"UPDATE messages SET read_at = {NOW} WHERE recipient_id = ? AND read_at IS NULL",
                            (user["id"],)).rowcount


# ---------------------------------------------------------------- reply / ticket status
def reply(conn, message_id: int, data: dict, *, user) -> int:
    root = _root(conn, message_id, user)
    if root["kind"] == "notice":
        raise ServiceError("conflict", "Notices from the app cannot be answered.", 409)
    other = root["recipient_id"] if root["sender_id"] == user["id"] else root["sender_id"]
    if other is None:
        raise ServiceError("conflict", "The other person's account was deleted, so there is no one to reply to.", 409)
    body = _text(data, "body", MAX_BODY, "Reply")
    with transaction(conn):
        rid = conn.execute("INSERT INTO messages (sender_id, recipient_id, kind, parent_id, subject, body) "
                           "VALUES (?, ?, 'reply', ?, ?, ?)",
                           (user["id"], other, root["id"], ("Re: " + root["subject"])[:MAX_SUBJECT], body)).lastrowid
        log_event(conn, "message_replied", user_id=user["id"], entity_type="message", entity_id=root["id"],
                  details={"reply_id": rid})
    return rid


def set_status(conn, message_id: int, data: dict, *, user) -> None:
    root = _root(conn, message_id, user)
    if root["kind"] != "ticket":
        raise ServiceError("conflict", "Only tickets have a status.", 409)
    if root["recipient_id"] != user["id"]:
        raise ServiceError("forbidden", "Only the person the ticket was sent to can resolve it or open it again.", 403)
    status = data.get("status") if isinstance(data, dict) else None
    if status not in ("open", "resolved"):
        raise ServiceError("validation", "Status must be open or resolved.", 400, "status")
    with transaction(conn):
        if status == "resolved":
            conn.execute(f"UPDATE messages SET ticket_status = 'resolved', resolved_by = ?, resolved_at = {NOW} WHERE id = ?",
                         (user["id"], root["id"]))
        else:
            conn.execute("UPDATE messages SET ticket_status = 'open', resolved_by = NULL, resolved_at = NULL WHERE id = ?",
                         (root["id"],))
        if root["sender_id"] is not None:
            notify(conn, root["sender_id"], f"Ticket {status}: {root['subject']}",
                   f"{user['full_name']} marked your ticket \"{root['subject']}\" as {status}.")
        log_event(conn, f"ticket_{status}", user_id=user["id"], entity_type="message", entity_id=root["id"])


# ---------------------------------------------------------------- recipients
def recipients(conn, *, user, q: str | None) -> dict:
    """People the user can write to, found by name, username, USN or staff code (at least 2 letters)."""
    q = " ".join((q or "").split())[:100]
    if len(q) < 2:
        return {"items": [], "ticket_rule": TICKET_RULE}
    like = f"%{q}%"
    items = []
    for r in conn.execute(
            """SELECT u.id, u.full_name, u.role, u.username, s.roll_no, f.employee_code, f.designation
               FROM users u LEFT JOIN students s ON s.user_id = u.id LEFT JOIN faculty f ON f.user_id = u.id
               WHERE u.is_active = 1 AND u.id <> ?
                 AND (u.full_name LIKE ? OR u.username LIKE ? OR s.roll_no LIKE ? OR f.employee_code LIKE ?)
               ORDER BY CASE u.role WHEN 'admin' THEN 0 WHEN 'faculty' THEN 1 ELSE 2 END, u.full_name LIMIT 20""",
            (user["id"], like, like, like, like)):
        detail = r["roll_no"] or r["designation"] or r["employee_code"] or ""
        items.append({"id": r["id"], "full_name": r["full_name"], "role": r["role"], "detail": detail,
                      "can_ticket": can_ticket(user["role"], r["role"])})
    return {"items": items, "ticket_rule": TICKET_RULE}


# ---------------------------------------------------------------- Minor Degree notices
def notify_minor_degree(conn, *, student_ids: list[int] | None = None, actor_id: int | None = None) -> dict:
    """Send a notice to every student who meets every rule of the active Minor Degree rule set (once per rule set)."""
    from backend.services import minor_degree_service   # local import: minor_degree_service is heavier
    s = conn.execute("SELECT id, name FROM minor_degree_rule_sets WHERE active = 1").fetchone()
    if s is None:
        return {"checked": 0, "qualify": 0, "sent": 0, "rule_set": None}
    sql = "SELECT st.id, st.user_id FROM students st JOIN users u ON u.id = st.user_id WHERE u.is_active = 1"
    params: list = []
    if student_ids is not None:
        if not student_ids:
            return {"checked": 0, "qualify": 0, "sent": 0, "rule_set": s["name"]}
        sql += f" AND st.id IN ({','.join('?' * len(student_ids))})"
        params = list(student_ids)
    out = {"checked": 0, "qualify": 0, "sent": 0, "rule_set": s["name"]}
    with transaction(conn):
        for st in conn.execute(sql, params).fetchall():
            out["checked"] += 1
            if minor_degree_service.evaluate(conn, st["id"])["status"] != "meets":
                continue
            out["qualify"] += 1
            if notify(conn, st["user_id"], "You qualify for a Minor Degree",
                      f"You meet every rule of \"{s['name']}\". Open the Minor Degree tab to see each rule and your "
                      "result, then talk to your faculty about registering. This is advice from the rules, not an "
                      "official decision.", link="/student/index.html#minor-degree",
                      key=f"minor_degree:{s['id']}:{st['user_id']}"):
                out["sent"] += 1
        if actor_id is not None:
            log_event(conn, "minor_degree_notified", user_id=actor_id, details=out)
    return out
