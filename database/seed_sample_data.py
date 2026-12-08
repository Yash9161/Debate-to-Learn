"""Load or remove SAMPLE demo data.

Every row written here has is_sample = 1 and is clearly fictional ("SAMPLE" in
names; no real NPTEL course IDs, instructors or URLs). The UI must show a
"SAMPLE DATA" badge for these rows.

Usage (from the project root):
    python database/seed_sample_data.py           # load sample data
    python database/seed_sample_data.py --remove  # delete all is_sample = 1 rows
    python database/seed_sample_data.py --db path

Sample user password: SAMPLE_USER_PASSWORD from .env, otherwise a random one
is generated and printed once. No password is stored in this file.
"""
from __future__ import annotations

import argparse
import os
import secrets
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from werkzeug.security import generate_password_hash  # noqa: E402

from backend.config import Config, resolve_path  # noqa: E402
from backend.database.db import connect, transaction  # noqa: E402
from backend.database.migrate import status  # noqa: E402

# Child tables first, so foreign keys are satisfied on removal.
SAMPLE_TABLES_REMOVAL_ORDER = [
    "topic_evidence",
    "prerequisite_edges",
    "enrolments",
    "nptel_modules",
    "nptel_runs",
    "nptel_courses",
    "learning_outcomes",
    "topics",
    "syllabus_versions",
    "students",
    "faculty",
    "users",
    "courses",
    "programs",
    "academic_periods",
    "grade_scales",
    "departments",
    "honours_rule_sets",
]


class SeedError(RuntimeError):
    pass


def sample_present(conn: sqlite3.Connection) -> bool:
    return any(
        conn.execute(f"SELECT 1 FROM {t} WHERE is_sample = 1 LIMIT 1").fetchone()
        for t in SAMPLE_TABLES_REMOVAL_ORDER
    )


def _id(conn: sqlite3.Connection, sql: str, params: tuple) -> int:
    return conn.execute(sql, params).lastrowid


def seed(conn: sqlite3.Connection, password: str) -> dict:
    """Insert the sample dataset in one transaction. Returns counts per table."""
    st = status(conn)
    if st["pending"]:
        raise SeedError("Database is not initialized/up to date; run database/init_db.py first.")
    if sample_present(conn):
        raise SeedError("Sample data is already present. Run with --remove first to reload it.")

    pw_hash = generate_password_hash(password)

    with transaction(conn):
        dept = _id(conn, "INSERT INTO departments (code, name, is_sample) VALUES (?, ?, 1)",
                   ("SMP-CSE", "Sample Department of Computer Science (SAMPLE)"))
        prog = _id(conn, "INSERT INTO programs (department_id, code, name, degree, duration_semesters, is_sample) "
                         "VALUES (?, ?, ?, 'B.E.', 8, 1)",
                   (dept, "SMP-BE-CS", "Sample B.E. Computer Science (SAMPLE)"))
        p1 = _id(conn, "INSERT INTO academic_periods (code, label, start_date, end_date, is_sample) VALUES (?, ?, ?, ?, 1)",
                 ("SAMPLE-2025-ODD", "Sample period 2025 odd semester", "2025-08-01", "2025-12-15"))
        p2 = _id(conn, "INSERT INTO academic_periods (code, label, start_date, end_date, is_sample) VALUES (?, ?, ?, ?, 1)",
                 ("SAMPLE-2026-EVEN", "Sample period 2026 even semester", "2026-01-05", "2026-05-20"))

        scale = _id(conn, "INSERT INTO grade_scales (name, status, source_document, is_sample) "
                          "VALUES (?, 'awaiting_confirmation', NULL, 1)",
                    ("Sample 10-point scale (SAMPLE - not the official institutional scale)",))
        for grade, pts, passed in [("O", 10, 1), ("A+", 9, 1), ("A", 8, 1), ("B+", 7, 1),
                                   ("B", 6, 1), ("C", 5, 1), ("P", 4, 1), ("F", 0, 0)]:
            conn.execute("INSERT INTO grade_points (scale_id, grade, points, counts_as_pass) VALUES (?, ?, ?, ?)",
                         (scale, grade, pts, passed))

        c101 = _id(conn, "INSERT INTO courses (department_id, code, title, credits, semester, course_type, is_sample) "
                         "VALUES (?, ?, ?, ?, ?, 'core', 1)", (dept, "SMP101", "Sample: Programming Fundamentals", 4, 1))
        c201 = _id(conn, "INSERT INTO courses (department_id, code, title, credits, semester, course_type, is_sample) "
                         "VALUES (?, ?, ?, ?, ?, 'core', 1)", (dept, "SMP201", "Sample: Data Structures", 4, 3))
        c301 = _id(conn, "INSERT INTO courses (department_id, code, title, credits, semester, course_type, is_sample) "
                         "VALUES (?, ?, ?, ?, ?, 'core', 1)", (dept, "SMP301", "Sample: Database Systems", 3, 5))

        def user(username: str, role: str, name: str) -> int:
            return _id(conn, "INSERT INTO users (username, password_hash, role, full_name, is_sample) "
                             "VALUES (?, ?, ?, ?, 1)", (username, pw_hash, role, name))

        u_admin = user("sample_admin", "admin", "Sample Admin")
        u_f1 = user("sample_faculty1", "faculty", "Sample Faculty One")
        u_f2 = user("sample_faculty2", "faculty", "Sample Faculty Two")
        u_s = [user(f"sample_student{i}", "student", f"Sample Student {i}") for i in (1, 2, 3)]

        f1 = _id(conn, "INSERT INTO faculty (user_id, department_id, employee_code, designation, expertise, is_sample) "
                       "VALUES (?, ?, ?, ?, ?, 1)", (u_f1, dept, "SMP-F001", "Sample designation", "Data structures"))
        f2 = _id(conn, "INSERT INTO faculty (user_id, department_id, employee_code, designation, expertise, is_sample) "
                       "VALUES (?, ?, ?, ?, ?, 1)", (u_f2, dept, "SMP-F002", "Sample designation", "Databases"))
        conn.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)", (f1, c201, p2))
        conn.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)", (f2, c301, p2))

        students = [
            _id(conn, "INSERT INTO students (user_id, program_id, roll_no, admission_year, current_semester, "
                      "grade_scale_id, is_sample) VALUES (?, ?, ?, 2024, 3, ?, 1)",
                (uid, prog, f"SMP-{i:04d}", scale))
            for i, uid in enumerate(u_s, start=1)
        ]
        for s, grade in zip(students, ["A", "B+", "F"]):
            conn.execute("INSERT INTO enrolments (student_id, course_id, period_id, grade, status, is_sample) "
                         "VALUES (?, ?, ?, ?, ?, 1)", (s, c101, p1, grade, "failed" if grade == "F" else "completed"))
            conn.execute("INSERT INTO enrolments (student_id, course_id, period_id, status, is_sample) "
                         "VALUES (?, ?, ?, 'enrolled', 1)", (s, c201, p2))

        # Approved syllabus for SMP201: topics are inserted while draft, then approved (frozen).
        v201 = _id(conn, "INSERT INTO syllabus_versions (course_id, version_label, regulation, effective_period_id, "
                         "status, source, created_by, is_sample) VALUES (?, ?, ?, ?, 'draft', 'manual', ?, 1)",
                   (c201, "SAMPLE-R2025-v1", "SAMPLE-R2025", p2, u_f1))
        topic_texts = [
            (1, "Linear structures", "Arrays and linked lists"),
            (1, "Linear structures", "Stacks and queues"),
            (2, "Trees", "Binary trees and binary search trees"),
            (2, "Trees", "Heaps and priority queues"),
            (3, "Graphs", "Graph representation and traversal (BFS, DFS)"),
            (4, "Searching and sorting", "Hashing and hash tables"),
            (4, "Searching and sorting", "Comparison-based sorting algorithms"),
        ]
        topics = [
            _id(conn, "INSERT INTO topics (version_id, unit_no, unit_title, order_no, text, is_sample) "
                      "VALUES (?, ?, ?, ?, ?, 1)", (v201, u, ut, n, txt))
            for n, (u, ut, txt) in enumerate(topic_texts, start=1)
        ]
        co1 = _id(conn, "INSERT INTO learning_outcomes (version_id, code, description, is_sample) VALUES (?, ?, ?, 1)",
                  (v201, "CO1", "Sample outcome: choose suitable linear data structures for a problem"))
        co2 = _id(conn, "INSERT INTO learning_outcomes (version_id, code, description, is_sample) VALUES (?, ?, ?, 1)",
                  (v201, "CO2", "Sample outcome: apply tree and graph algorithms"))
        for t in topics[:2]:
            conn.execute("INSERT INTO topic_outcomes (topic_id, outcome_id) VALUES (?, ?)", (t, co1))
        for t in topics[2:5]:
            conn.execute("INSERT INTO topic_outcomes (topic_id, outcome_id) VALUES (?, ?)", (t, co2))
        conn.execute("UPDATE syllabus_versions SET status = 'approved', approved_by = ?, "
                     "approved_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (u_f1, v201))

        # Draft syllabus for SMP301 (not approved: must never feed AI steps).
        v301 = _id(conn, "INSERT INTO syllabus_versions (course_id, version_label, regulation, effective_period_id, "
                         "status, source, created_by, is_sample) VALUES (?, ?, ?, ?, 'draft', 'manual', ?, 1)",
                   (c301, "SAMPLE-R2025-v1", "SAMPLE-R2025", p2, u_f2))
        for n, txt in enumerate(["Relational model", "SQL queries", "Normalization"], start=1):
            conn.execute("INSERT INTO topics (version_id, unit_no, order_no, text, is_sample) VALUES (?, ?, ?, ?, 1)",
                         (v301, n, n, txt))

        # Fictional NPTEL-style records: no real IDs, instructors or URLs; never verified.
        nptel = []
        for ext, title, weeks, modules in [
            ("SAMPLE-NPTEL-001", "SAMPLE - Data Structures Primer (fictional)", 8,
             ["Arrays, lists and linked structures", "Stacks, queues and deques", "Trees and search trees",
              "Heaps", "Hash tables", "Graphs and traversals", "Sorting", "Revision"]),
            ("SAMPLE-NPTEL-002", "SAMPLE - Graph Algorithms Workshop (fictional)", 4,
             ["Graph representations", "BFS and DFS", "Shortest paths", "Spanning trees"]),
            ("SAMPLE-NPTEL-003", "SAMPLE - Introduction to Relational Databases (fictional)", 4,
             ["Relational model", "SQL basics", "Normal forms", "Transactions"]),
        ]:
            cid = _id(conn, "INSERT INTO nptel_courses (external_id, title, discipline, institute, instructor, "
                            "duration_weeks, level, prerequisites_text, url, source, is_verified, "
                            "last_verified_date, is_sample) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 'seed', 0, NULL, 1)",
                      (ext, title, "Sample discipline", "Sample Institute", "Sample Instructor", weeks,
                       "Sample level", "Sample prerequisite text"))
            for w, mt in enumerate(modules, start=1):
                conn.execute("INSERT INTO nptel_modules (course_id, week_no, title, is_sample) VALUES (?, ?, ?, 1)",
                             (cid, w, mt))
            conn.execute("INSERT INTO nptel_runs (course_id, run_period, is_sample) VALUES (?, ?, 1)",
                         (cid, "SAMPLE-RUN-1"))
            nptel.append(cid)

        for st_, sid, dt, did in [("course", c101, "course", c201), ("course", c201, "course", c301),
                                  ("nptel_course", nptel[0], "nptel_course", nptel[1])]:
            conn.execute("INSERT INTO prerequisite_edges (src_type, src_id, dst_type, dst_id, source, verified, "
                         "note, created_by, is_sample) VALUES (?, ?, ?, ?, 'seed', 0, ?, ?, 1)",
                         (st_, sid, dt, did, "SAMPLE edge for demonstration", u_admin))

        # Topic-level evidence only for student 1; student 2 and 3 have none
        # (they must show "Insufficient evidence", not a score).
        for t, score in zip(topics[:4], [9, 4, 7, 3]):
            conn.execute("INSERT INTO topic_evidence (student_id, topic_id, assessment_name, score, max_score, "
                         "assessed_on, source, imported_by, is_sample) VALUES (?, ?, ?, ?, 10, ?, 'seed', ?, 1)",
                         (students[0], t, "Sample quiz", score, "2026-02-15", u_f1))

        conn.execute("INSERT INTO activity_log (user_id, action, details_json) VALUES (NULL, 'seed_sample_data', ?)",
                     ('{"note": "SAMPLE data loaded"}',))

    return {t: conn.execute(f"SELECT COUNT(*) FROM {t} WHERE is_sample = 1").fetchone()[0]
            for t in SAMPLE_TABLES_REMOVAL_ORDER}


def remove(conn: sqlite3.Connection) -> dict:
    """Delete every is_sample = 1 row in one transaction. Returns deleted counts."""
    deleted = {}
    with transaction(conn):
        # Syllabus versions reference their parents: delete newest first.
        for table in SAMPLE_TABLES_REMOVAL_ORDER:
            order = " ORDER BY id DESC" if table == "syllabus_versions" else ""
            ids = [r[0] for r in conn.execute(f"SELECT id FROM {table} WHERE is_sample = 1{order}")]
            for row_id in ids:
                conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
            deleted[table] = len(ids)
        conn.execute("INSERT INTO activity_log (user_id, action, details_json) VALUES (NULL, 'remove_sample_data', ?)",
                     ('{"note": "SAMPLE data removed"}',))
    return deleted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load or remove SAMPLE demo data.")
    parser.add_argument("--db", help="Database file (default: DATABASE_PATH from .env)")
    parser.add_argument("--remove", action="store_true", help="Delete all is_sample = 1 rows")
    args = parser.parse_args(argv)

    db_path = resolve_path(args.db) if args.db else Config().DATABASE_PATH
    if not Path(db_path).exists():
        print("ERROR: database not found; run database/init_db.py first.", file=sys.stderr)
        return 1
    conn = connect(db_path, create=False)
    try:
        if args.remove:
            counts = remove(conn)
            print("Removed sample rows: " + ", ".join(f"{k}={v}" for k, v in counts.items() if v))
            return 0
        password = os.environ.get("SAMPLE_USER_PASSWORD", "").strip()
        generated = not password
        if generated:
            password = secrets.token_urlsafe(9)
        try:
            counts = seed(conn, password)
        except (SeedError, sqlite3.Error) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print("Loaded sample rows: " + ", ".join(f"{k}={v}" for k, v in counts.items() if v))
        print("Sample users: sample_admin, sample_faculty1, sample_faculty2, sample_student1..3")
        if generated:
            print(f"Generated sample-user password (shown once): {password}")
        else:
            print("Sample-user password: value of SAMPLE_USER_PASSWORD in .env")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
