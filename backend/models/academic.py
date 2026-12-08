"""Read queries for academic data (joins for lists and records)."""
from __future__ import annotations

import sqlite3


def list_departments(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT d.*, (SELECT COUNT(*) FROM courses c WHERE c.department_id = d.id) AS course_count,
                  (SELECT COUNT(*) FROM programs p WHERE p.department_id = d.id) AS program_count
           FROM departments d ORDER BY d.code""").fetchall()


def list_programs(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT p.*, d.code AS department_code, d.name AS department_name,
                  (SELECT COUNT(*) FROM students s WHERE s.program_id = p.id) AS student_count
           FROM programs p JOIN departments d ON d.id = p.department_id ORDER BY d.code, p.code""").fetchall()


def list_periods(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM academic_periods ORDER BY COALESCE(start_date, '9999'), code").fetchall()


def list_courses(conn: sqlite3.Connection, *, department_id: int | None, semester: int | None,
                 q: str | None) -> list[sqlite3.Row]:
    like = f"%{q}%" if q else None
    return conn.execute(
        """SELECT c.*, d.code AS department_code
           FROM courses c JOIN departments d ON d.id = c.department_id
           WHERE (:dept IS NULL OR c.department_id = :dept)
             AND (:sem IS NULL OR c.semester = :sem)
             AND (:like IS NULL OR c.code LIKE :like OR c.title LIKE :like)
           ORDER BY c.code""",
        {"dept": department_id, "sem": semester, "like": like}).fetchall()


def list_grade_scales(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT g.*, (SELECT COUNT(*) FROM students s WHERE s.grade_scale_id = g.id) AS student_count
           FROM grade_scales g ORDER BY g.name""").fetchall()


def grade_points(conn: sqlite3.Connection, scale_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT grade, points, counts_as_pass FROM grade_points WHERE scale_id = ? ORDER BY points DESC, grade",
        (scale_id,)).fetchall()


# ---------------------------------------------------------------- people
_FACULTY_SELECT = """
    SELECT f.id, f.user_id, f.department_id, f.employee_code, f.designation, f.expertise, f.is_sample,
           u.username, u.full_name, u.email, u.is_active, d.code AS department_code,
           (SELECT COUNT(*) FROM faculty_courses fc WHERE fc.faculty_id = f.id) AS course_count
    FROM faculty f JOIN users u ON u.id = f.user_id LEFT JOIN departments d ON d.id = f.department_id"""


def list_faculty(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(_FACULTY_SELECT + " ORDER BY u.full_name").fetchall()


def get_faculty(conn: sqlite3.Connection, faculty_id: int) -> sqlite3.Row | None:
    return conn.execute(_FACULTY_SELECT + " WHERE f.id = ?", (faculty_id,)).fetchone()


def faculty_id_for_user(conn: sqlite3.Connection, user_id: int) -> int | None:
    row = conn.execute("SELECT id FROM faculty WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def faculty_courses(conn: sqlite3.Connection, faculty_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT fc.course_id, fc.period_id, c.code AS course_code, c.title AS course_title,
                  p.code AS period_code, p.label AS period_label, c.is_sample
           FROM faculty_courses fc JOIN courses c ON c.id = fc.course_id
           JOIN academic_periods p ON p.id = fc.period_id
           WHERE fc.faculty_id = ? ORDER BY COALESCE(p.start_date, '9999'), c.code""", (faculty_id,)).fetchall()


_STUDENT_SELECT = """
    SELECT s.id, s.user_id, s.program_id, s.roll_no, s.admission_year, s.current_semester,
           s.grade_scale_id, s.is_sample, u.username, u.full_name, u.email, u.is_active,
           p.code AS program_code, p.name AS program_name, d.code AS department_code,
           g.name AS grade_scale_name, g.status AS grade_scale_status
    FROM students s JOIN users u ON u.id = s.user_id
    JOIN programs p ON p.id = s.program_id JOIN departments d ON d.id = p.department_id
    LEFT JOIN grade_scales g ON g.id = s.grade_scale_id"""


def list_students(conn: sqlite3.Connection, *, program_id: int | None, q: str | None) -> list[sqlite3.Row]:
    like = f"%{q}%" if q else None
    return conn.execute(
        _STUDENT_SELECT + """ WHERE (:prog IS NULL OR s.program_id = :prog)
              AND (:like IS NULL OR s.roll_no LIKE :like OR u.full_name LIKE :like)
            ORDER BY s.roll_no""", {"prog": program_id, "like": like}).fetchall()


def get_student(conn: sqlite3.Connection, student_id: int) -> sqlite3.Row | None:
    return conn.execute(_STUDENT_SELECT + " WHERE s.id = ?", (student_id,)).fetchone()


def student_id_for_user(conn: sqlite3.Connection, user_id: int) -> int | None:
    row = conn.execute("SELECT id FROM students WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def student_enrolments(conn: sqlite3.Connection, student_id: int) -> list[sqlite3.Row]:
    """Enrolments with credit and grade-point information from the student's own scale."""
    return conn.execute(
        """SELECT e.id, e.course_id, e.period_id, e.attempt_no, e.grade, e.status, e.is_sample,
                  c.code AS course_code, c.title AS course_title, c.credits, c.semester,
                  p.code AS period_code, p.label AS period_label, p.start_date AS period_start,
                  gp.points, gp.counts_as_pass
           FROM enrolments e
           JOIN students s ON s.id = e.student_id
           JOIN courses c ON c.id = e.course_id
           JOIN academic_periods p ON p.id = e.period_id
           LEFT JOIN grade_points gp ON gp.scale_id = s.grade_scale_id AND gp.grade = e.grade
           WHERE e.student_id = ?
           ORDER BY COALESCE(p.start_date, '9999'), p.code, c.code, e.attempt_no""", (student_id,)).fetchall()


# ---------------------------------------------------------------- topics & teaching needs
def approved_topics(conn: sqlite3.Connection, course_id: int | None) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT t.id, t.text, t.unit_no, t.unit_title, t.order_no, t.is_sample,
                  v.id AS version_id, v.version_label, c.id AS course_id, c.code AS course_code,
                  c.title AS course_title
           FROM topics t JOIN syllabus_versions v ON v.id = t.version_id
           JOIN courses c ON c.id = v.course_id
           WHERE v.status = 'approved' AND (:course IS NULL OR c.id = :course)
           ORDER BY c.code, v.version_label, t.unit_no, t.order_no""", {"course": course_id}).fetchall()


def topic_is_approved(conn: sqlite3.Connection, topic_id: int) -> bool:
    return conn.execute(
        """SELECT 1 FROM topics t JOIN syllabus_versions v ON v.id = t.version_id
           WHERE t.id = ? AND v.status = 'approved'""", (topic_id,)).fetchone() is not None


def faculty_needs(conn: sqlite3.Connection, faculty_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT n.id, n.topic_id, n.priority, n.note, n.created_at, t.text AS topic_text,
                  c.code AS course_code, v.version_label, t.is_sample
           FROM faculty_needs n JOIN topics t ON t.id = n.topic_id
           JOIN syllabus_versions v ON v.id = t.version_id JOIN courses c ON c.id = v.course_id
           WHERE n.faculty_id = ? ORDER BY n.priority DESC, c.code, t.order_no""", (faculty_id,)).fetchall()
