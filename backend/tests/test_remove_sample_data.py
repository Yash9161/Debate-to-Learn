"""Migrations 015 (remove sample data) and 016 (drop is_sample).

A database is built the way it was before: migrated to 014, filled with the test world, every fixture row flagged
is_sample = 1, plus REAL rows next to it (a real admin, collected NPTEL courses, run history). The migrations must
delete exactly the sample rows and what was built from them, keep everything else, and leave a schema without the flag.
"""
import sqlite3

import pytest

from backend.database.db import connect
from backend.database.migrate import apply_migrations, discover

FLAGGED = ["users", "departments", "programs", "academic_periods", "grade_scales", "courses", "faculty", "students",
           "enrolments", "syllabus_versions", "topics", "learning_outcomes", "nptel_courses", "nptel_runs",
           "nptel_modules", "topic_evidence", "prerequisite_edges", "honours_rule_sets"]
UP_TO_014 = lambda: [m for m in discover() if m.version < "015"]  # noqa: E731


def _old_database(tmp_path, world, *, real_student_in_sample_course=False):
    path = tmp_path / "old.db"
    apply_migrations(path, UP_TO_014())
    c = connect(path)
    world.build(c, "pw-for-tests-only")
    # The old seed script wrote is_sample = 1; the new fixture does not, so flag the rows here. Approved rows are
    # frozen by triggers, so lift those three for the flagging only (this database is a throwaway).
    for trg in ("trg_syllabus_versions_no_update_approved", "trg_topics_no_update_approved", "trg_outcomes_no_update_approved"):
        c.execute(f"DROP TRIGGER {trg}")
    for t in FLAGGED:
        if t != "honours_rule_sets":
            c.execute(f"UPDATE {t} SET is_sample = 1")
    sample_admin = c.execute("SELECT id FROM users WHERE username = 'fx_admin'").fetchone()[0]
    sample_f1 = c.execute("SELECT id FROM users WHERE username = 'fx_faculty1'").fetchone()[0]

    # --- real data that must survive
    real_admin = c.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('VASANT', 'x', 'admin', 'Real Admin')").lastrowid
    c.execute("INSERT INTO nptel_courses (external_id, title, source, collector, collected_from, collected_at) "
              "VALUES ('real-1', 'A real collected course', 'import', 'nptel.ac.in', 'https://nptel.ac.in/x', '2026-12-01')")
    real_course = c.execute("SELECT id FROM nptel_courses WHERE external_id = 'real-1'").fetchone()[0]
    c.execute("INSERT INTO nptel_modules (course_id, week_no, title) VALUES (?, 1, 'Real week 1')", (real_course,))
    c.execute("INSERT INTO nptel_runs (course_id, run_period) VALUES (?, 'Jul-Dec 2026')", (real_course,))
    c.execute("INSERT INTO catalog_runs (source, trigger, status, started_by) VALUES ('nptel', 'manual', 'completed', ?)", (sample_admin,))
    c.execute("INSERT INTO activity_log (user_id, action) VALUES (?, 'login_success')", (real_admin,))
    c.execute("INSERT INTO activity_log (user_id, action) VALUES (NULL, 'catalog_collection_finished')")
    c.execute("INSERT INTO activity_log (user_id, action) VALUES (?, 'login_success')", (sample_admin,))
    c.execute("INSERT INTO login_attempts (username, success) VALUES ('fx_admin', 1)")
    c.execute("INSERT INTO login_attempts (username, success) VALUES ('VASANT', 1)")

    # --- a version someone created from a sample version (not flagged, approved): built from sample data
    course = c.execute("SELECT id FROM courses WHERE code = 'FX201'").fetchone()[0]
    parent = c.execute("SELECT id FROM syllabus_versions WHERE course_id = ? AND status = 'approved'", (course,)).fetchone()[0]
    derived = c.execute("INSERT INTO syllabus_versions (course_id, version_label, status, source, parent_version_id, created_by) "
                        "VALUES (?, 'derived', 'draft', 'manual', ?, ?)", (course, parent, sample_f1)).lastrowid
    c.execute("INSERT INTO topics (version_id, unit_no, order_no, text) VALUES (?, 1, 1, 'derived topic')", (derived,))
    c.execute("UPDATE syllabus_versions SET status = 'approved', approved_by = ?, approved_at = '2026-12-01T00:00:00Z' WHERE id = ?",
              (sample_f1, derived))
    if real_student_in_sample_course:
        dept = c.execute("INSERT INTO departments (code, name) VALUES ('REAL', 'Real')").lastrowid
        prog = c.execute("INSERT INTO programs (department_id, code, name) VALUES (?, 'RP', 'Real')", (dept,)).lastrowid
        period = c.execute("INSERT INTO academic_periods (code, label) VALUES ('REAL-P', 'Real')").lastrowid
        stu_user = c.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('real_student', 'x', 'student', 'R')").lastrowid
        stu = c.execute("INSERT INTO students (user_id, program_id, roll_no) VALUES (?, ?, 'R-1')", (stu_user, prog)).lastrowid
        c.execute("INSERT INTO enrolments (student_id, course_id, period_id) VALUES (?, ?, ?)", (stu, course, period))
    c.commit()
    c.close()
    return path


def _count(c, table):
    return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_removes_sample_data_and_everything_built_from_it(tmp_path, world):
    path = _old_database(tmp_path, world)
    assert apply_migrations(path) == ["015_remove_sample_data", "016_drop_is_sample", "017_drop_sample_freshness_score",
                                      "018_multimodal", "019_seed_batches", "020_minor_degree", "021_course_matches", "022_kb_features", "023_v2_recommendations", "024_v2_accept_lock", "025_v2_ranker",
                                      "026_vtu_minor_degree_rules", "027_retire_v1_engine", "028_notifications"]
    c = connect(path)
    # only the real admin is left, and it is untouched
    assert [r["username"] for r in c.execute("SELECT username FROM users")] == ["VASANT"]
    for t in ["students", "faculty", "courses", "enrolments", "syllabus_versions", "topics", "learning_outcomes",
              "topic_outcomes", "topic_evidence", "alignments", "alignment_runs", "legacy_recommendation_runs", "legacy_recommendations",
              "legacy_learning_paths", "faculty_courses", "faculty_needs", "programs",
              "departments", "academic_periods", "prerequisite_edges"]:
        assert _count(c, t) == 0, t
    # the only grade scale left is VTU's official one, added by migration 026
    assert [r["name"] for r in c.execute("SELECT name FROM grade_scales")] == ["VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)"]
    # the version created from a sample version went with it, although it was not flagged
    assert c.execute("SELECT COUNT(*) FROM syllabus_versions WHERE version_label = 'derived'").fetchone()[0] == 0


def test_keeps_real_data_and_history(tmp_path, world):
    path = _old_database(tmp_path, world)
    apply_migrations(path)
    c = connect(path)
    assert c.execute("SELECT title FROM nptel_courses").fetchall()[0]["title"] == "A real collected course"
    assert [r["title"] for r in c.execute("SELECT title FROM nptel_modules")] == ["Real week 1"]
    assert [r["run_period"] for r in c.execute("SELECT run_period FROM nptel_runs")] == ["Jul-Dec 2026"]
    # collector history stays; only its link to the deleted user is cleared
    run = c.execute("SELECT status, started_by FROM catalog_runs").fetchone()
    assert run["status"] == "completed" and run["started_by"] is None
    # the Honours placeholder rule set, settings and thresholds are not sample data
    assert _count(c, "minor_degree_rule_sets") == 2 and _count(c, "config_settings") > 0 and _count(c, "similarity_thresholds") == 1
    # log rows of the sample users and their sign-in attempts are gone; others stay, plus one audit entry
    actions = sorted(r["action"] for r in c.execute("SELECT action FROM activity_log"))
    assert actions == ["catalog_collection_finished", "login_success", "sample_data_removed"]
    assert [r["username"] for r in c.execute("SELECT username FROM login_attempts")] == ["VASANT"]


def test_the_unused_sample_score_is_dropped_from_the_freshness_setting(tmp_path, world):
    import json
    path = _old_database(tmp_path, world)
    c = connect(path)
    assert "sample" in json.loads(c.execute("SELECT value_json FROM config_settings WHERE key = 'recommendation.freshness_scores'").fetchone()[0])
    c.close()
    apply_migrations(path, [m for m in discover() if m.version < "027"])   # 027 later removes the v1 setting itself
    c = connect(path)
    scores = json.loads(c.execute("SELECT value_json FROM config_settings WHERE key = 'recommendation.freshness_scores'").fetchone()[0])
    assert "sample" not in scores and scores["collected"] == 0.8 and scores["verified"] == 1.0


def test_audit_entry_counts_what_was_removed(tmp_path, world):
    import json
    path = _old_database(tmp_path, world)
    apply_migrations(path)
    c = connect(path)
    d = json.loads(c.execute("SELECT details_json FROM activity_log WHERE action = 'sample_data_removed'").fetchone()[0])
    assert d["users"] == 6 and d["students"] == 3 and d["faculty"] == 2 and d["courses"] == 3 and d["nptel_courses"] == 3
    assert d["syllabus_versions"] == 3 and d["activity_rows_removed"] >= 1


def test_schema_has_no_sample_flag_and_is_consistent(tmp_path, world):
    path = _old_database(tmp_path, world)
    apply_migrations(path)
    c = connect(path)
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE sql LIKE '%is_sample%'").fetchone()[0] == 0
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    # the rebuilt table keeps its index, its cleanup trigger and its children
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'idx_nptel_courses_provider'").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'trg_prereq_cleanup_nptel'").fetchone()[0] == 1


def test_a_new_database_ends_without_the_flag(db_path):
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE sql LIKE '%is_sample%'").fetchone()[0] == 0
    assert _count(c, "users") == 0 and _count(c, "nptel_courses") == 0


def test_approved_syllabi_can_no_longer_be_deleted(db_path, world):
    c = connect(db_path)
    world.build(c, "pw-for-tests-only")
    vid = c.execute("SELECT id FROM syllabus_versions WHERE status = 'approved'").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
        c.execute("DELETE FROM syllabus_versions WHERE id = ?", (vid,))


def test_rolls_back_completely_when_a_real_record_depends_on_sample_data(tmp_path, world):
    path = _old_database(tmp_path, world, real_student_in_sample_course=True)
    with pytest.raises(Exception, match="015_remove_sample_data"):
        apply_migrations(path)
    c = connect(path)
    assert c.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == "014_catalog"
    assert _count(c, "users") == 8 and _count(c, "courses") == 3 and _count(c, "students") == 4   # nothing was deleted
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'trg_syllabus_versions_no_delete_approved' AND sql LIKE '%is_sample%'").fetchone()[0] == 1


def test_foreign_key_off_marker_rolls_back_on_violations(tmp_path):
    """A migration run with foreign keys off must not commit if it leaves a broken reference."""
    from backend.database.migrate import Migration
    path = tmp_path / "fk.db"
    apply_migrations(path)
    bad = tmp_path / "099_break.sql"
    bad.write_text("-- dle:foreign_keys=off\nINSERT INTO topic_outcomes (topic_id, outcome_id) VALUES (9999, 9999);\n")
    with pytest.raises(Exception, match="foreign-key violation"):
        apply_migrations(path, discover() + [Migration("099_break", bad)])
    c = connect(path)
    assert _count(c, "topic_outcomes") == 0
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE version = '099_break'").fetchone()[0] == 0
