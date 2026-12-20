import shutil
import sqlite3

import pytest

from backend.database.db import connect, transaction
from backend.database.migrate import (
    MigrationError,
    Migration,
    SCHEMA_FILE,
    apply_migrations,
    discover,
    status,
)

EXPECTED_TABLES = {
    "schema_migrations", "users", "login_attempts", "activity_log", "departments", "programs",
    "academic_periods", "grade_scales", "grade_points", "courses", "faculty", "faculty_courses",
    "students", "enrolments", "syllabus_versions", "topics", "learning_outcomes", "topic_outcomes",
    "faculty_needs", "nptel_courses", "nptel_runs", "nptel_modules", "topic_evidence",
    "prerequisite_edges", "config_settings", "similarity_thresholds", "legacy_weight_sets",
    "minor_degree_rule_sets", "minor_degree_rules", "embeddings", "alignment_runs", "alignments",
    "alignment_labels", "legacy_recommendation_runs", "legacy_recommendations", "legacy_recommendation_feedback",
    "legacy_explanation_ratings", "legacy_learning_paths", "legacy_ranker_models", "recommendations_v2",
}


def _dept(conn, code="REAL", name="Real dept"):
    return conn.execute("INSERT INTO departments (code, name) VALUES (?, ?)", (code, name)).lastrowid


def _course(conn, dept_id, code="C1"):
    return conn.execute(
        "INSERT INTO courses (department_id, code, title, credits) VALUES (?, ?, 'T', 3)", (dept_id, code)
    ).lastrowid


# ---------------------------------------------------------------- schema & migrations
def test_init_creates_all_expected_tables(conn):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert EXPECTED_TABLES <= tables


def test_pragmas_set_on_every_connection(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


def test_init_is_idempotent_and_preserves_data(db_path):
    c = connect(db_path)
    _dept(c)
    c.close()
    assert apply_migrations(db_path) == []
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM departments WHERE code = 'REAL'").fetchone()[0] == 1
    assert status(c)["pending"] == []
    assert c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == len(discover())
    c.close()


def test_modified_applied_migration_is_detected(tmp_path):
    schema = tmp_path / "schema.sql"
    shutil.copy(SCHEMA_FILE, schema)
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    (mig_dir / "002_extra.sql").write_text("CREATE TABLE extra (id INTEGER PRIMARY KEY);", encoding="utf-8")
    db = tmp_path / "m.db"
    apply_migrations(db, discover(schema, mig_dir))
    (mig_dir / "002_extra.sql").write_text("CREATE TABLE extra (id INTEGER PRIMARY KEY, x TEXT);", encoding="utf-8")
    with pytest.raises(MigrationError, match="modified"):
        apply_migrations(db, discover(schema, mig_dir))


def test_line_ending_change_is_not_treated_as_modification(tmp_path):
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    f = mig_dir / "002_extra.sql"
    f.write_bytes(b"CREATE TABLE extra (id INTEGER PRIMARY KEY);\n-- comment\n")
    db = tmp_path / "eol.db"
    apply_migrations(db, discover(SCHEMA_FILE, mig_dir))
    f.write_bytes(b"CREATE TABLE extra (id INTEGER PRIMARY KEY);\r\n-- comment\r\n")
    assert apply_migrations(db, discover(SCHEMA_FILE, mig_dir)) == []


def test_failed_migration_rolls_back_and_is_not_recorded(tmp_path):
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    (mig_dir / "002_bad.sql").write_text(
        "CREATE TABLE half_done (id INTEGER PRIMARY KEY);\nTHIS IS NOT SQL;", encoding="utf-8"
    )
    db = tmp_path / "bad.db"
    with pytest.raises(MigrationError, match="002_bad"):
        apply_migrations(db, discover(SCHEMA_FILE, mig_dir))
    c = connect(db)
    assert c.execute("SELECT 1 FROM sqlite_master WHERE name = 'half_done'").fetchone() is None
    assert "002_bad" not in status(c, discover(SCHEMA_FILE, mig_dir))["applied"]
    assert "001_baseline" in status(c, discover(SCHEMA_FILE, mig_dir))["applied"]
    c.close()


def test_invalid_migration_filename_rejected(tmp_path):
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    (mig_dir / "add stuff.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(MigrationError, match="Invalid migration file name"):
        discover(SCHEMA_FILE, mig_dir)


def test_duplicate_migration_number_rejected(tmp_path):
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    (mig_dir / "001_again.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(MigrationError, match="Duplicate"):
        discover(SCHEMA_FILE, mig_dir)


# ---------------------------------------------------------------- integrity
def test_foreign_key_violation_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        _course(conn, dept_id=9999)


def test_restrict_prevents_deleting_referenced_department(conn):
    d = _dept(conn)
    _course(conn, d)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM departments WHERE id = ?", (d,))


def test_transaction_rolls_back_on_error(conn):
    with pytest.raises(RuntimeError):
        with transaction(conn):
            _dept(conn, "T1")
            raise RuntimeError("boom")
    assert conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 0
    assert not conn.in_transaction


def test_nested_transaction_savepoint(conn):
    with transaction(conn):
        _dept(conn, "OUTER")
        with pytest.raises(sqlite3.IntegrityError):
            with transaction(conn):
                _dept(conn, "INNER")
                _dept(conn, "INNER")  # duplicate code -> rolls back inner only
    codes = {r[0] for r in conn.execute("SELECT code FROM departments")}
    assert codes == {"OUTER"}


@pytest.mark.parametrize("sql, params", [
    ("INSERT INTO users (username, role, full_name) VALUES (?, ?, ?)", ("abc", "superuser", "X")),
    ("INSERT INTO users (username, role, full_name) VALUES (?, ?, ?)", ("ab", "student", "X")),
    ("INSERT INTO similarity_thresholds (strong, partial, weak) VALUES (?, ?, ?)", (0.4, 0.6, 0.2)),
    ("INSERT INTO legacy_weight_sets (name, coverage, prereq_fit, redundancy_penalty, availability, freshness, "
     "faculty_priority, source) VALUES (?, 0, 0, 0, 0, 0, 0, 'manual')", ("all zero",)),
    ("INSERT INTO nptel_courses (title, source, is_verified) VALUES (?, 'manual', 1)", ("verified needs date",)),
    ("INSERT INTO minor_degree_rule_sets (name, status) VALUES (?, 'confirmed')", ("confirmed needs source doc",)),
    ("INSERT INTO config_settings (key, value_json, value_type, description) VALUES (?, 'not json', 'str', 'd')",
     ("bad.json",)),
])
def test_check_constraints_reject_invalid_rows(conn, sql, params):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, params)


def test_topic_evidence_score_bounds(world_conn):
    student = world_conn.execute("SELECT id FROM students LIMIT 1").fetchone()[0]
    topic = world_conn.execute("SELECT id FROM topics LIMIT 1").fetchone()[0]
    for score, max_score in [(11, 10), (-1, 10), (0, 0)]:
        with pytest.raises(sqlite3.IntegrityError):
            world_conn.execute(
                "INSERT INTO topic_evidence (student_id, topic_id, assessment_name, score, max_score, source) "
                "VALUES (?, ?, 'q', ?, ?, 'manual')", (student, topic, score, max_score))


def test_only_one_active_weight_set(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO legacy_weight_sets (name, coverage, prereq_fit, redundancy_penalty, availability, "
                     "freshness, faculty_priority, source, active) VALUES ('second', 1, 0, 0, 0, 0, 0, 'manual', 1)")


# ---------------------------------------------------------------- curriculum immutability (rule 10)
@pytest.fixture
def approved_version(conn):
    d = _dept(conn)
    c = _course(conn, d)
    v = conn.execute("INSERT INTO syllabus_versions (course_id, version_label, source) VALUES (?, 'v1', 'manual')",
                     (c,)).lastrowid
    t = conn.execute("INSERT INTO topics (version_id, text) VALUES (?, 'Topic A')", (v,)).lastrowid
    o = conn.execute("INSERT INTO learning_outcomes (version_id, code, description) VALUES (?, 'CO1', 'd')",
                     (v,)).lastrowid
    conn.execute("UPDATE syllabus_versions SET status = 'approved', "
                 "approved_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id = ?", (v,))
    return {"version": v, "topic": t, "outcome": o, "course": c}


@pytest.mark.parametrize("sql_key", ["update_version", "delete_version", "insert_topic", "update_topic",
                                     "delete_topic", "insert_outcome", "update_outcome", "delete_outcome"])
def test_approved_syllabus_is_immutable(conn, approved_version, sql_key):
    v, t, o = approved_version["version"], approved_version["topic"], approved_version["outcome"]
    statements = {
        "update_version": ("UPDATE syllabus_versions SET version_label = 'x' WHERE id = ?", (v,)),
        "delete_version": ("DELETE FROM syllabus_versions WHERE id = ?", (v,)),
        "insert_topic": ("INSERT INTO topics (version_id, text) VALUES (?, 'new')", (v,)),
        "update_topic": ("UPDATE topics SET text = 'changed' WHERE id = ?", (t,)),
        "delete_topic": ("DELETE FROM topics WHERE id = ?", (t,)),
        "insert_outcome": ("INSERT INTO learning_outcomes (version_id, code, description) VALUES (?, 'CO9', 'd')", (v,)),
        "update_outcome": ("UPDATE learning_outcomes SET description = 'x' WHERE id = ?", (o,)),
        "delete_outcome": ("DELETE FROM learning_outcomes WHERE id = ?", (o,)),
    }
    sql, params = statements[sql_key]
    with pytest.raises(sqlite3.IntegrityError, match="immutable|cannot|Cannot"):
        conn.execute(sql, params)


def test_new_version_can_be_added_after_approval(conn, approved_version):
    v2 = conn.execute("INSERT INTO syllabus_versions (course_id, version_label, source, parent_version_id) "
                      "VALUES (?, 'v2', 'manual', ?)",
                      (approved_version["course"], approved_version["version"])).lastrowid
    conn.execute("INSERT INTO topics (version_id, text) VALUES (?, 'Topic B')", (v2,))
    assert conn.execute("SELECT text FROM topics WHERE version_id = ?",
                        (approved_version["version"],)).fetchall()[0][0] == "Topic A"


def test_approved_requires_approved_at(conn):
    d = _dept(conn)
    c = _course(conn, d)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO syllabus_versions (course_id, version_label, source, status) "
                     "VALUES (?, 'v1', 'manual', 'approved')", (c,))


# ---------------------------------------------------------------- prerequisite edges (rule 11)
def test_prerequisite_edge_endpoints_must_exist(conn):
    d = _dept(conn)
    c = _course(conn, d)
    with pytest.raises(sqlite3.IntegrityError, match="does not exist"):
        conn.execute("INSERT INTO prerequisite_edges (src_type, src_id, dst_type, dst_id, source) "
                      "VALUES ('course', ?, 'course', 9999, 'manual')", (c,))


def test_prerequisite_self_loop_rejected(conn):
    d = _dept(conn)
    c = _course(conn, d)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO prerequisite_edges (src_type, src_id, dst_type, dst_id, source) "
                     "VALUES ('course', ?, 'course', ?, 'manual')", (c, c))


def test_prerequisite_edges_removed_with_endpoint(conn):
    d = _dept(conn)
    c1, c2 = _course(conn, d, "A1"), _course(conn, d, "A2")
    conn.execute("INSERT INTO prerequisite_edges (src_type, src_id, dst_type, dst_id, source) "
                 "VALUES ('course', ?, 'course', ?, 'manual')", (c1, c2))
    conn.execute("DELETE FROM courses WHERE id = ?", (c2,))
    assert conn.execute("SELECT COUNT(*) FROM prerequisite_edges").fetchone()[0] == 0


# ---------------------------------------------------------------- default configuration
def test_default_config_is_honest(conn):
    thr = conn.execute("SELECT * FROM similarity_thresholds WHERE active = 1").fetchall()
    assert len(thr) == 1 and thr[0]["calibration"] == "uncalibrated"

    ws = conn.execute("SELECT * FROM legacy_weight_sets WHERE active = 1").fetchall()
    assert len(ws) == 1 and ws[0]["source"] == "default"

    # Minor Degree: VTU's published rules are active (migration 026); every rule cites its clause
    hrs = conn.execute("SELECT * FROM minor_degree_rule_sets WHERE active = 1").fetchall()
    assert len(hrs) == 1 and hrs[0]["status"] == "confirmed" and "vtu.ac.in" in hrs[0]["note"]
    rules = conn.execute("SELECT * FROM minor_degree_rules WHERE rule_set_id = ?", (hrs[0]["id"],)).fetchall()
    assert len(rules) == 3 and all("VTU Minor regulations" in r["description"] for r in rules)
    placeholder = conn.execute("SELECT * FROM minor_degree_rule_sets WHERE active = 0").fetchone()
    assert "Awaiting institutional confirmation" in placeholder["note"]

    keys = {r[0] for r in conn.execute("SELECT key FROM config_settings")}
    assert {"competency.min_assessments_per_topic", "v2.weight.gap_coverage"} <= keys
    # settings of the retired v1 engine, v1 feedback learning and the LightGBM ranker are gone (migration 027)
    assert not {k for k in keys if k.startswith(("recommendation.", "feedback.", "v2.ranker."))}


def test_empty_database_has_no_domain_data(conn):
    for table in ["users", "students", "courses", "nptel_courses", "topics", "topic_evidence", "recommendations_v2"]:
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table


def test_discover_baseline_first():
    migrations = discover()
    assert migrations[0] == Migration("001_baseline", SCHEMA_FILE)
    assert [m.version for m in migrations] == sorted(m.version for m in migrations)


# ---------------------------------------------------------------- 027: v1 engine retired, records kept
def test_retiring_v1_keeps_every_record(tmp_path, world):
    path = tmp_path / "old.db"
    apply_migrations(path, [m for m in discover() if m.version < "027"])
    c = connect(path)
    world.build(c, "fixture-pass-123")
    sid = c.execute("SELECT id FROM students LIMIT 1").fetchone()[0]
    uid = c.execute("SELECT id FROM users WHERE role = 'faculty' LIMIT 1").fetchone()[0]
    nid = c.execute("INSERT INTO nptel_courses (title, source) VALUES ('Fixture course', 'manual')").lastrowid
    ws = c.execute("SELECT id FROM weight_sets WHERE active = 1").fetchone()[0]
    thr = c.execute("SELECT id FROM similarity_thresholds WHERE active = 1").fetchone()[0]
    run = c.execute("INSERT INTO recommendation_runs (student_id, weight_set_id, threshold_id) VALUES (?, ?, ?)",
                    (sid, ws, thr)).lastrowid
    rec = c.execute("INSERT INTO recommendations (run_id, nptel_course_id, rank, recommended, score, factors_json) "
                    "VALUES (?, ?, 1, 1, 0.5, '{}')", (run, nid)).lastrowid
    c.execute("INSERT INTO recommendation_feedback (recommendation_id, faculty_user_id, decision) VALUES (?, ?, 'accept')",
              (rec, uid))
    c.execute("INSERT INTO explanation_ratings (recommendation_id, rated_by, rating) VALUES (?, ?, 4)", (rec, uid))
    c.execute("INSERT INTO learning_paths (student_id, recommendation_run_id, status, steps_json, issues_json) "
              "VALUES (?, ?, 'empty', '[]', '[]')", (sid, run))
    c.execute("INSERT INTO ranker_models (algorithm, features_json, model_text, n_decisions, n_accepted, n_changed, "
              "n_groups) VALUES ('lightgbm', '[]', 'model', 0, 0, 0, 0)")
    c.commit()
    c.close()
    assert apply_migrations(path) == ["027_retire_v1_engine", "028_notifications"]
    c = connect(path)
    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    for old in ("recommendation_runs", "recommendations", "recommendation_feedback", "explanation_ratings",
                "learning_paths", "weight_sets", "ranker_models"):
        assert old not in names and f"legacy_{old}" in names
        assert c.execute(f"SELECT COUNT(*) FROM legacy_{old}").fetchone()[0] >= 1, old
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    # foreign keys now point at the renamed tables: deleting the student still cascades through the history
    c.execute("DELETE FROM students WHERE id = ?", (sid,))
    assert c.execute("SELECT COUNT(*) FROM legacy_recommendations").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM legacy_learning_paths").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM legacy_explanation_ratings").fetchone()[0] == 0
    c.close()
