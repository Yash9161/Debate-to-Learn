"""Data access for the activity (audit) log."""
from __future__ import annotations

import sqlite3


def insert(conn: sqlite3.Connection, *, action: str, user_id: int | None, entity_type: str | None,
           entity_id: int | None, details_json: str | None, ip: str | None) -> int:
    return conn.execute(
        "INSERT INTO activity_log (user_id, action, entity_type, entity_id, details_json, ip_address) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, action, entity_type, entity_id, details_json, ip),
    ).lastrowid


def list_recent(conn: sqlite3.Connection, *, limit: int, offset: int, action: str | None = None) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT a.id, a.created_at, a.action, a.entity_type, a.entity_id, a.details_json, a.ip_address,
               a.user_id, u.username, u.role
        FROM activity_log a LEFT JOIN users u ON u.id = a.user_id
        WHERE (:action IS NULL OR a.action = :action)
        ORDER BY a.id DESC
        LIMIT :limit OFFSET :offset
        """,
        {"action": action, "limit": limit, "offset": offset},
    ).fetchall()


def count(conn: sqlite3.Connection, action: str | None = None) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM activity_log WHERE (:action IS NULL OR action = :action)", {"action": action}
    ).fetchone()[0]


def distinct_actions(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT action FROM activity_log ORDER BY action")]
