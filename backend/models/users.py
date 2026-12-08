"""Data access for users. Parameterized SQL only."""
from __future__ import annotations

import sqlite3

_PUBLIC_COLUMNS = ("id, username, role, full_name, email, is_active, is_sample, created_at, last_login_at, "
                   "must_change_password")


def get_by_id(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return conn.execute(f"SELECT {_PUBLIC_COLUMNS}, session_nonce FROM users WHERE id = ?", (user_id,)).fetchone()


def get_auth_row(conn: sqlite3.Connection, username: str) -> sqlite3.Row | None:
    """Row including password_hash; only for the auth service."""
    return conn.execute(
        f"SELECT {_PUBLIC_COLUMNS}, password_hash, session_nonce FROM users WHERE username = ?", (username,)
    ).fetchone()


def get_password_hash(conn: sqlite3.Connection, user_id: int) -> str | None:
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def insert(conn: sqlite3.Connection, *, username: str, password_hash: str | None, role: str,
           full_name: str, email: str | None = None, must_change_password: bool = False) -> int:
    return conn.execute(
        "INSERT INTO users (username, password_hash, role, full_name, email, must_change_password) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (username, password_hash, role, full_name, email, 1 if must_change_password else 0),
    ).lastrowid


def set_password_hash(conn: sqlite3.Connection, user_id: int, password_hash: str, *, must_change: bool) -> None:
    conn.execute("UPDATE users SET password_hash = ?, must_change_password = ? WHERE id = ?",
                 (password_hash, 1 if must_change else 0, user_id))


def set_session_nonce(conn: sqlite3.Connection, user_id: int, nonce: str) -> None:
    conn.execute("UPDATE users SET session_nonce = ? WHERE id = ?", (nonce, user_id))


def touch_last_login(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("UPDATE users SET last_login_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (user_id,))


def exists(conn: sqlite3.Connection, username: str) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone() is not None


def list_users(conn: sqlite3.Connection, *, role: str | None, active: int | None, q: str | None) -> list[sqlite3.Row]:
    like = f"%{q}%" if q else None
    return conn.execute(
        f"""SELECT {_PUBLIC_COLUMNS}, (password_hash IS NOT NULL) AS has_password,
                   (SELECT id FROM faculty f WHERE f.user_id = users.id) AS faculty_id,
                   (SELECT id FROM students s WHERE s.user_id = users.id) AS student_id
            FROM users
            WHERE (:role IS NULL OR role = :role)
              AND (:active IS NULL OR is_active = :active)
              AND (:like IS NULL OR username LIKE :like OR full_name LIKE :like)
            ORDER BY role, username""",
        {"role": role, "active": active, "like": like},
    ).fetchall()


def update_profile(conn: sqlite3.Connection, user_id: int, values: dict) -> None:
    allowed = {"full_name", "email", "is_active"}
    cols = [c for c in values if c in allowed]
    if not cols:
        return
    conn.execute(f"UPDATE users SET {', '.join(f'{c} = ?' for c in cols)} WHERE id = ?",
                 (*[values[c] for c in cols], user_id))


def count_active_admins(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1").fetchone()[0]
