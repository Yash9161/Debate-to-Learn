"""Test-only fixture: a small fictional academic world for the test suite.

Nothing here is real or used by the app. Names are marked FIXTURE / "fx_" and this module lives only under
backend/tests; app code never imports it. Usage in a test: world.build(conn, password) on a migrated database.
"""
from __future__ import annotations

import sqlite3

from werkzeug.security import generate_password_hash

from backend.database.db import transaction


def _id(conn: sqlite3.Connection, sql: str, params: tuple) -> int:
    return conn.execute(sql, params).lastrowid


def build(conn: sqlite3.Connection, password: str) -> None:
    """Insert the fixture dataset in one transaction."""

    pw_hash = generate_password_hash(password)

    with transaction(conn):
        dept = _id(conn, "INSERT INTO departments (code, name) VALUES (?, ?)",
                   ("FX-CSE", "Fixture Department of Computer Science (FIXTURE)"))
        prog = _id(conn, "INSERT INTO programs (department_id, code, name, degree, duration_semesters) "
                         "VALUES (?, ?, ?, 'B.E.', 8)",
                   (dept, "FX-BE-CS", "Fixture B.E. Computer Science (FIXTURE)"))
        p1 = _id(conn, "INSERT INTO academic_periods (code, label, start_date, end_date) VALUES (?, ?, ?, ?)",
                 ("FIXTURE-2025-ODD", "Fixture period 2025 odd semester", "2025-08-01", "2025-12-15"))
        p2 = _id(conn, "INSERT INTO academic_periods (code, label, start_date, end_date) VALUES (?, ?, ?, ?)",
                 ("FIXTURE-2026-EVEN", "Fixture period 2026 even semester", "2026-01-05", "2026-05-20"))

        scale = _id(conn, "INSERT INTO grade_scales (name, status, source_document) "
                          "VALUES (?, 'awaiting_confirmation', NULL)",
                    ("Fixture 10-point scale (FIXTURE - not the official institutional scale)",))
        for grade, pts, passed in [("O", 10, 1), ("A+", 9, 1), ("A", 8, 1), ("B+", 7, 1),
                                   ("B", 6, 1), ("C", 5, 1), ("P", 4, 1), ("F", 0, 0)]:
            conn.execute("INSERT INTO grade_points (scale_id, grade, points, counts_as_pass) VALUES (?, ?, ?, ?)",
                         (scale, grade, pts, passed))

        c101 = _id(conn, "INSERT INTO courses (department_id, code, title, credits, semester, course_type) "
                         "VALUES (?, ?, ?, ?, ?, 'core')", (dept, "FX101", "Fixture: Programming Fundamentals", 4, 1))
        c201 = _id(conn, "INSERT INTO courses (department_id, code, title, credits, semester, course_type) "
                         "VALUES (?, ?, ?, ?, ?, 'core')", (dept, "FX201", "Fixture: Data Structures", 4, 3))
        c301 = _id(conn, "INSERT INTO courses (department_id, code, title, credits, semester, course_type) "
                         "VALUES (?, ?, ?, ?, ?, 'core')", (dept, "FX301", "Fixture: Database Systems", 3, 5))

        def user(username: str, role: str, name: str) -> int:
            return _id(conn, "INSERT INTO users (username, password_hash, role, full_name) "
                             "VALUES (?, ?, ?, ?)", (username, pw_hash, role, name))

        u_admin = user("fx_admin", "admin", "Fixture Admin")
        u_f1 = user("fx_faculty1", "faculty", "Fixture Faculty One")
        u_f2 = user("fx_faculty2", "faculty", "Fixture Faculty Two")
        u_s = [user(f"fx_student{i}", "student", f"Fixture Student {i}") for i in (1, 2, 3)]

        f1 = _id(conn, "INSERT INTO faculty (user_id, department_id, employee_code, designation, expertise) "
                       "VALUES (?, ?, ?, ?, ?)", (u_f1, dept, "FX-F001", "Fixture designation", "Data structures"))
        f2 = _id(conn, "INSERT INTO faculty (user_id, department_id, employee_code, designation, expertise) "
                       "VALUES (?, ?, ?, ?, ?)", (u_f2, dept, "FX-F002", "Fixture designation", "Databases"))
        conn.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)", (f1, c201, p2))
        conn.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)", (f2, c301, p2))

        students = [
            _id(conn, "INSERT INTO students (user_id, program_id, roll_no, admission_year, current_semester, "
                      "grade_scale_id) VALUES (?, ?, ?, 2024, 3, ?)",
                (uid, prog, f"FX-{i:04d}", scale))
            for i, uid in enumerate(u_s, start=1)
        ]
        for s, grade in zip(students, ["A", "B+", "F"]):
            conn.execute("INSERT INTO enrolments (student_id, course_id, period_id, grade, status) "
                         "VALUES (?, ?, ?, ?, ?)", (s, c101, p1, grade, "failed" if grade == "F" else "completed"))
            conn.execute("INSERT INTO enrolments (student_id, course_id, period_id, status) "
                         "VALUES (?, ?, ?, 'enrolled')", (s, c201, p2))

        # Approved syllabus for FX201: topics are inserted while draft, then approved (frozen).
        v201 = _id(conn, "INSERT INTO syllabus_versions (course_id, version_label, regulation, effective_period_id, "
                         "status, source, created_by) VALUES (?, ?, ?, ?, 'draft', 'manual', ?)",
                   (c201, "FIXTURE-R2025-v1", "FIXTURE-R2025", p2, u_f1))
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
            _id(conn, "INSERT INTO topics (version_id, unit_no, unit_title, order_no, text) "
                      "VALUES (?, ?, ?, ?, ?)", (v201, u, ut, n, txt))
            for n, (u, ut, txt) in enumerate(topic_texts, start=1)
        ]
        co1 = _id(conn, "INSERT INTO learning_outcomes (version_id, code, description) VALUES (?, ?, ?)",
                  (v201, "CO1", "Fixture outcome: choose suitable linear data structures for a problem"))
        co2 = _id(conn, "INSERT INTO learning_outcomes (version_id, code, description) VALUES (?, ?, ?)",
                  (v201, "CO2", "Fixture outcome: apply tree and graph algorithms"))
        for t in topics[:2]:
            conn.execute("INSERT INTO topic_outcomes (topic_id, outcome_id) VALUES (?, ?)", (t, co1))
        for t in topics[2:5]:
            conn.execute("INSERT INTO topic_outcomes (topic_id, outcome_id) VALUES (?, ?)", (t, co2))
        conn.execute("UPDATE syllabus_versions SET status = 'approved', approved_by = ?, "
                     "approved_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (u_f1, v201))

        # Draft syllabus for FX301 (not approved: must never feed AI steps).
        v301 = _id(conn, "INSERT INTO syllabus_versions (course_id, version_label, regulation, effective_period_id, "
                         "status, source, created_by) VALUES (?, ?, ?, ?, 'draft', 'manual', ?)",
                   (c301, "FIXTURE-R2025-v1", "FIXTURE-R2025", p2, u_f2))
        for n, txt in enumerate(["Relational model", "SQL queries", "Normalization"], start=1):
            conn.execute("INSERT INTO topics (version_id, unit_no, order_no, text) VALUES (?, ?, ?, ?)",
                         (v301, n, n, txt))

        # Fictional NPTEL-style records: no real IDs, instructors or URLs; never verified.
        nptel = []
        for ext, title, weeks, modules in [
            ("FIXTURE-NPTEL-001", "FIXTURE - Data Structures Primer (fictional)", 8,
             ["Arrays, lists and linked structures", "Stacks, queues and deques", "Trees and search trees",
              "Heaps", "Hash tables", "Graphs and traversals", "Sorting", "Revision"]),
            ("FIXTURE-NPTEL-002", "FIXTURE - Graph Algorithms Workshop (fictional)", 4,
             ["Graph representations", "BFS and DFS", "Shortest paths", "Spanning trees"]),
            ("FIXTURE-NPTEL-003", "FIXTURE - Introduction to Relational Databases (fictional)", 4,
             ["Relational model", "SQL basics", "Normal forms", "Transactions"]),
        ]:
            cid = _id(conn, "INSERT INTO nptel_courses (external_id, title, discipline, institute, instructor, "
                            "duration_weeks, level, prerequisites_text, url, source, is_verified, "
                            "last_verified_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 'manual', 0, NULL)",
                      (ext, title, "Fixture discipline", "Fixture Institute", "Fixture Instructor", weeks,
                       "Fixture level", "Fixture prerequisite text"))
            for w, mt in enumerate(modules, start=1):
                conn.execute("INSERT INTO nptel_modules (course_id, week_no, title) VALUES (?, ?, ?)",
                             (cid, w, mt))
            conn.execute("INSERT INTO nptel_runs (course_id, run_period) VALUES (?, ?)",
                         (cid, "FIXTURE-RUN-1"))
            nptel.append(cid)

        for st_, sid, dt, did in [("course", c101, "course", c201), ("course", c201, "course", c301),
                                  ("nptel_course", nptel[0], "nptel_course", nptel[1])]:
            conn.execute("INSERT INTO prerequisite_edges (src_type, src_id, dst_type, dst_id, source, verified, "
                         "note, created_by) VALUES (?, ?, ?, ?, 'seed', 0, ?, ?)",
                         (st_, sid, dt, did, "FIXTURE edge for demonstration", u_admin))

        # Topic-level evidence only for student 1; student 2 and 3 have none
        # (they must show "Insufficient evidence", not a score).
        for t, score in zip(topics[:4], [9, 4, 7, 3]):
            conn.execute("INSERT INTO topic_evidence (student_id, topic_id, assessment_name, score, max_score, "
                         "assessed_on, source, imported_by) VALUES (?, ?, ?, ?, 10, ?, 'seed', ?)",
                         (students[0], t, "Fixture quiz", score, "2026-02-15", u_f1))
