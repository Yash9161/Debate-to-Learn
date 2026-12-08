"""Data access for syllabus versions, topics and learning outcomes."""
from __future__ import annotations

import sqlite3

_VERSION_COLUMNS = """
    v.id, v.course_id, v.version_label, v.regulation, v.effective_period_id, v.status, v.source,
    v.original_filename, v.file_size, v.page_count, v.extraction_error, v.extraction_notes,
    v.parent_version_id, v.created_by, v.approved_by, v.approved_at, v.is_sample, v.created_at,
    c.code AS course_code, c.title AS course_title, p.code AS period_code,
    cu.full_name AS created_by_name, au.full_name AS approved_by_name,
    (SELECT COUNT(*) FROM topics t WHERE t.version_id = v.id) AS topic_count,
    (SELECT COUNT(*) FROM learning_outcomes o WHERE o.version_id = v.id) AS outcome_count"""

_FROM = """
    FROM syllabus_versions v JOIN courses c ON c.id = v.course_id
    LEFT JOIN academic_periods p ON p.id = v.effective_period_id
    LEFT JOIN users cu ON cu.id = v.created_by LEFT JOIN users au ON au.id = v.approved_by"""


def list_versions(conn: sqlite3.Connection, *, course_id: int | None, course_ids: list[int] | None = None
                  ) -> list[sqlite3.Row]:
    sql = f"SELECT {_VERSION_COLUMNS} {_FROM} WHERE (:course IS NULL OR v.course_id = :course)"
    params: dict = {"course": course_id}
    if course_ids is not None:
        if not course_ids:
            return []
        marks = ", ".join(f":c{i}" for i in range(len(course_ids)))
        sql += f" AND v.course_id IN ({marks})"
        params.update({f"c{i}": cid for i, cid in enumerate(course_ids)})
    sql += " ORDER BY c.code, v.created_at DESC, v.id DESC"
    return conn.execute(sql, params).fetchall()


def get_version(conn: sqlite3.Connection, version_id: int) -> sqlite3.Row | None:
    return conn.execute(f"SELECT {_VERSION_COLUMNS}, v.source_file {_FROM} WHERE v.id = ?", (version_id,)).fetchone()


def get_extracted_text(conn: sqlite3.Connection, version_id: int) -> str | None:
    row = conn.execute("SELECT extracted_text FROM syllabus_versions WHERE id = ?", (version_id,)).fetchone()
    return row[0] if row else None


def topics(conn: sqlite3.Connection, version_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, unit_no, unit_title, order_no, text, is_sample FROM topics WHERE version_id = ? "
        "ORDER BY COALESCE(unit_no, 9999), order_no, id", (version_id,)).fetchall()


def outcomes(conn: sqlite3.Connection, version_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, code, description, is_sample FROM learning_outcomes WHERE version_id = ? ORDER BY code",
        (version_id,)).fetchall()


def topic_outcome_codes(conn: sqlite3.Connection, version_id: int) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for r in conn.execute(
            """SELECT tot.topic_id, o.code FROM topic_outcomes tot
               JOIN learning_outcomes o ON o.id = tot.outcome_id
               WHERE o.version_id = ? ORDER BY o.code""", (version_id,)):
        out.setdefault(r[0], []).append(r[1])
    return out


def clear_content(conn: sqlite3.Connection, version_id: int) -> None:
    """Remove topics and outcomes of a draft (links cascade). Triggers block this for approved versions."""
    conn.execute("DELETE FROM topics WHERE version_id = ?", (version_id,))
    conn.execute("DELETE FROM learning_outcomes WHERE version_id = ?", (version_id,))


def insert_topic(conn: sqlite3.Connection, version_id: int, *, unit_no: int | None, unit_title: str | None,
                 order_no: int, text: str) -> int:
    return conn.execute(
        "INSERT INTO topics (version_id, unit_no, unit_title, order_no, text) VALUES (?, ?, ?, ?, ?)",
        (version_id, unit_no, unit_title, order_no, text)).lastrowid


def insert_outcome(conn: sqlite3.Connection, version_id: int, code: str, description: str) -> int:
    return conn.execute(
        "INSERT INTO learning_outcomes (version_id, code, description) VALUES (?, ?, ?)",
        (version_id, code, description)).lastrowid


def link_topic_outcome(conn: sqlite3.Connection, topic_id: int, outcome_id: int) -> None:
    conn.execute("INSERT OR IGNORE INTO topic_outcomes (topic_id, outcome_id) VALUES (?, ?)", (topic_id, outcome_id))


def label_exists(conn: sqlite3.Connection, course_id: int, label: str) -> bool:
    return conn.execute("SELECT 1 FROM syllabus_versions WHERE course_id = ? AND version_label = ?",
                        (course_id, label)).fetchone() is not None


def faculty_course_ids(conn: sqlite3.Connection, user_id: int) -> list[int]:
    return [r[0] for r in conn.execute(
        """SELECT DISTINCT fc.course_id FROM faculty_courses fc JOIN faculty f ON f.id = fc.faculty_id
           WHERE f.user_id = ?""", (user_id,))]


def other_versions_using_file(conn: sqlite3.Connection, source_file: str, version_id: int) -> int:
    return conn.execute("SELECT COUNT(*) FROM syllabus_versions WHERE source_file = ? AND id <> ?",
                        (source_file, version_id)).fetchone()[0]
