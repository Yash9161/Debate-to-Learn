"""Data access for NPTEL courses, runs (availability) and modules."""
from __future__ import annotations

import sqlite3


def list_courses(conn: sqlite3.Connection, *, q: str | None) -> list[sqlite3.Row]:
    like = f"%{q}%" if q else None
    return conn.execute(
        """SELECT n.*, (SELECT COUNT(*) FROM nptel_modules m WHERE m.course_id = n.id) AS module_count,
                  (SELECT COUNT(*) FROM nptel_runs r WHERE r.course_id = n.id) AS run_count
           FROM nptel_courses n
           WHERE (:like IS NULL OR n.title LIKE :like OR n.external_id LIKE :like OR n.discipline LIKE :like
                  OR n.institute LIKE :like OR n.instructor LIKE :like)
           ORDER BY n.title""", {"like": like}).fetchall()


def get_course(conn: sqlite3.Connection, course_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM nptel_courses WHERE id = ?", (course_id,)).fetchone()


def course_by_external_id(conn: sqlite3.Connection, external_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM nptel_courses WHERE external_id = ?", (external_id,)).fetchone()


def runs(conn: sqlite3.Connection, course_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM nptel_runs WHERE course_id = ? ORDER BY COALESCE(start_date, '9999'), run_period",
                        (course_id,)).fetchall()


def runs_by_course(conn: sqlite3.Connection) -> dict[int, list[sqlite3.Row]]:
    out: dict[int, list[sqlite3.Row]] = {}
    for r in conn.execute("SELECT * FROM nptel_runs ORDER BY COALESCE(start_date, '9999'), run_period"):
        out.setdefault(r["course_id"], []).append(r)
    return out


def run_by_period(conn: sqlite3.Connection, course_id: int, run_period: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM nptel_runs WHERE course_id = ? AND run_period = ?",
                        (course_id, run_period)).fetchone()


def modules(conn: sqlite3.Connection, course_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM nptel_modules WHERE course_id = ? ORDER BY COALESCE(week_no, 999), id",
                        (course_id,)).fetchall()


def module_by_key(conn: sqlite3.Connection, course_id: int, week_no: int | None, title: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM nptel_modules WHERE course_id = ? AND COALESCE(week_no, 0) = ? AND title = ?",
                        (course_id, week_no or 0, title)).fetchone()


def touch(conn: sqlite3.Connection, course_id: int) -> None:
    conn.execute("UPDATE nptel_courses SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                 (course_id,))
