"""Who may see which student's data (decided by Yash, 2026-12-14).

  * admin   - every student
  * faculty - only students enrolled in a course the faculty member is assigned to teach
              (faculty_courses), in any period
  * student - only themselves

Every route that returns or changes one student's data calls require_student(); lists of students are
filtered with visible_student_ids(). Hiding a student in the UI is never relied on.
"""
from __future__ import annotations

import sqlite3

from backend.models import academic
from backend.services.errors import ServiceError, not_found

FORBIDDEN = "This student is not enrolled in any of your courses."


def faculty_student_ids(conn, user_id: int) -> set[int]:
    return {r[0] for r in conn.execute(
        """SELECT DISTINCT e.student_id FROM enrolments e
           JOIN faculty_courses fc ON fc.course_id = e.course_id
           JOIN faculty f ON f.id = fc.faculty_id
           WHERE f.user_id = ?""", (user_id,))}


def visible_student_ids(conn, user: sqlite3.Row) -> set[int] | None:
    """None = no restriction (admin)."""
    if user["role"] == "admin":
        return None
    if user["role"] == "faculty":
        return faculty_student_ids(conn, user["id"])
    sid = academic.student_id_for_user(conn, user["id"])
    return {sid} if sid else set()


def can_view_student(conn, user: sqlite3.Row, student_id: int) -> bool:
    ids = visible_student_ids(conn, user)
    return ids is None or student_id in ids


def require_student(conn, user: sqlite3.Row, student_id: int) -> None:
    """404 if the student does not exist, 403 if this user may not see them."""
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    if not can_view_student(conn, user, student_id):
        raise ServiceError("forbidden", FORBIDDEN if user["role"] == "faculty"
                           else "You do not have permission to see this.", 403)
