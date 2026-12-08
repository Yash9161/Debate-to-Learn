"""Data access for login attempts (rate limiting)."""
from __future__ import annotations

import sqlite3


def record(conn: sqlite3.Connection, username: str, ip: str | None, success: bool) -> None:
    conn.execute(
        "INSERT INTO login_attempts (username, ip_address, success) VALUES (?, ?, ?)",
        (username, ip, 1 if success else 0),
    )


def recent_failures_for_user(conn: sqlite3.Connection, username: str, window_minutes: int) -> int:
    """Failures in the window that happened after the user's last successful login."""
    return conn.execute(
        """
        SELECT COUNT(*) FROM login_attempts
        WHERE username = :u AND success = 0
          AND attempted_at > strftime('%Y-%m-%dT%H:%M:%SZ', 'now', :window)
          -- ids are monotonic; timestamps only have 1-second resolution
          AND id > COALESCE(
                (SELECT MAX(id) FROM login_attempts WHERE username = :u AND success = 1), 0)
        """,
        {"u": username, "window": f"-{int(window_minutes)} minutes"},
    ).fetchone()[0]


def recent_failures_for_ip(conn: sqlite3.Connection, ip: str | None, window_minutes: int) -> int:
    if not ip:
        return 0
    return conn.execute(
        "SELECT COUNT(*) FROM login_attempts WHERE ip_address = ? AND success = 0 "
        "AND attempted_at > strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)",
        (ip, f"-{int(window_minutes)} minutes"),
    ).fetchone()[0]
