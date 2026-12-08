"""System-level queries used by the health endpoint."""
from __future__ import annotations

import sqlite3

SAMPLE_CHECK_TABLES = ("users", "courses", "nptel_courses", "students")


def sample_data_present(conn: sqlite3.Connection) -> bool:
    # Table names come from the constant above, never from input.
    return any(
        conn.execute(f"SELECT 1 FROM {t} WHERE is_sample = 1 LIMIT 1").fetchone()
        for t in SAMPLE_CHECK_TABLES
    )
