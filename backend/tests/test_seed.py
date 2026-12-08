import sqlite3

import pytest
from werkzeug.security import check_password_hash

from backend.database.db import connect
from backend.tests.conftest import TEST_PASSWORD


def _tables_with_is_sample(conn):
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return [t for t in tables
            if any(col[1] == "is_sample" for col in conn.execute(f"PRAGMA table_info({t})"))]


def _non_sample_counts(conn):
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t} WHERE is_sample = 0").fetchone()[0]
            for t in _tables_with_is_sample(conn)}


def test_removal_list_covers_every_is_sample_table(conn, seed_mod):
    assert set(_tables_with_is_sample(conn)) == set(seed_mod.SAMPLE_TABLES_REMOVAL_ORDER)


def test_seed_writes_only_sample_rows(conn, seed_mod):
    before = _non_sample_counts(conn)
    counts = seed_mod.seed(conn, TEST_PASSWORD)
    assert _non_sample_counts(conn) == before
    assert counts["users"] == 6 and counts["nptel_courses"] == 3


def test_sample_nptel_is_clearly_fictional(seeded_conn):
    rows = seeded_conn.execute("SELECT * FROM nptel_courses").fetchall()
    assert rows
    for r in rows:
        assert r["is_sample"] == 1 and r["is_verified"] == 0
        assert r["url"] is None and r["last_verified_date"] is None
        assert "SAMPLE" in r["title"] and r["external_id"].startswith("SAMPLE-")


def test_seed_twice_is_refused(seeded_conn, seed_mod):
    with pytest.raises(seed_mod.SeedError, match="already present"):
        seed_mod.seed(seeded_conn, TEST_PASSWORD)


def test_seed_requires_initialized_db(tmp_path, seed_mod):
    c = connect(tmp_path / "empty.db")
    try:
        with pytest.raises(seed_mod.SeedError, match="init_db"):
            seed_mod.seed(c, TEST_PASSWORD)
    finally:
        c.close()


def test_sample_passwords_are_hashed(seeded_conn):
    for r in seeded_conn.execute("SELECT password_hash FROM users"):
        assert r[0] != TEST_PASSWORD
        assert check_password_hash(r[0], TEST_PASSWORD)


def test_seeded_syllabus_states(seeded_conn):
    statuses = {r["status"] for r in seeded_conn.execute("SELECT status FROM syllabus_versions")}
    assert statuses == {"approved", "draft"}


def test_only_first_student_has_topic_evidence(seeded_conn):
    rows = seeded_conn.execute(
        "SELECT s.roll_no, COUNT(e.id) n FROM students s LEFT JOIN topic_evidence e ON e.student_id = s.id "
        "GROUP BY s.id ORDER BY s.roll_no").fetchall()
    assert [r["n"] for r in rows] == [4, 0, 0]


def test_remove_deletes_sample_and_keeps_real_data(conn, seed_mod):
    conn.execute("INSERT INTO departments (code, name) VALUES ('REAL', 'Real department')")
    seed_mod.seed(conn, TEST_PASSWORD)
    seed_mod.remove(conn)
    for t in _tables_with_is_sample(conn):
        assert conn.execute(f"SELECT COUNT(*) FROM {t} WHERE is_sample = 1").fetchone()[0] == 0, t
    for t in ["grade_points", "faculty_courses", "topic_outcomes"]:
        assert conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0, t
    assert conn.execute("SELECT COUNT(*) FROM departments WHERE code = 'REAL'").fetchone()[0] == 1
    # defaults from migration 002 survive
    assert conn.execute("SELECT COUNT(*) FROM honours_rule_sets").fetchone()[0] == 1
    # can be re-seeded after removal
    seed_mod.seed(conn, TEST_PASSWORD)


def test_remove_is_atomic_when_real_data_depends_on_sample(seeded_conn, seed_mod):
    sample_course = seeded_conn.execute("SELECT id FROM courses WHERE code = 'SMP101'").fetchone()[0]
    dept = seeded_conn.execute("INSERT INTO departments (code, name) VALUES ('REAL', 'Real')").lastrowid
    real_course = seeded_conn.execute(
        "INSERT INTO courses (department_id, code, title, credits) VALUES (?, 'R1', 'Real', 3)", (dept,)).lastrowid
    period = seeded_conn.execute("INSERT INTO academic_periods (code, label) VALUES ('REAL-P', 'Real')").lastrowid
    user = seeded_conn.execute("INSERT INTO users (username, role, full_name) VALUES ('real1', 'student', 'R')"
                               ).lastrowid
    prog = seeded_conn.execute("INSERT INTO programs (department_id, code, name) VALUES (?, 'RP', 'Real')",
                               (dept,)).lastrowid
    student = seeded_conn.execute("INSERT INTO students (user_id, program_id, roll_no) VALUES (?, ?, 'R-1')",
                                  (user, prog)).lastrowid
    seeded_conn.execute("INSERT INTO enrolments (student_id, course_id, period_id) VALUES (?, ?, ?)",
                        (student, sample_course, period))
    before = seeded_conn.execute("SELECT COUNT(*) FROM users WHERE is_sample = 1").fetchone()[0]

    with pytest.raises(sqlite3.IntegrityError):
        seed_mod.remove(seeded_conn)
    assert seeded_conn.execute("SELECT COUNT(*) FROM users WHERE is_sample = 1").fetchone()[0] == before
    assert seeded_conn.execute("SELECT COUNT(*) FROM courses WHERE id = ?", (real_course,)).fetchone()[0] == 1
