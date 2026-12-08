"""Data access for users. Parameterized SQL only."""
from __future__ import annotations

import sqlite3

_PUBLIC_COLUMNS = "id, username, role, full_name, email, is_active, is_sample, created_at, last_login_at"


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


def insert(conn: sqlite3.Connection, *, username: str, password_hash: str, role: str,
           full_name: str, email: str | None = None) -> int:
    return conn.execute(
        "INSERT INTO users (username, password_hash, role, full_name, email) VALUES (?, ?, ?, ?, ?)",
        (username, password_hash, role, full_name, email),
    ).lastrowid


def set_password_hash(conn: sqlite3.Connection, user_id: int, password_hash: str) -> None:
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))


def set_session_nonce(conn: sqlite3.Connection, user_id: int, nonce: str) -> None:
    conn.execute("UPDATE users SET session_nonce = ? WHERE id = ?", (nonce, user_id))


def touch_last_login(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("UPDATE users SET last_login_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (user_id,))


def exists(conn: sqlite3.Connection, username: str) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone() is not None
