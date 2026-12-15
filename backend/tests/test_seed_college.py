"""College seed batch (backend/services/seed_service.py, database/seed_college.py).

The NPTEL catalogue rows below are fictional test fixtures that reuse the spec's course ids; the real seed reads the
catalogue the collector stored.
"""
import io
import sqlite3

import pytest
from werkzeug.security import generate_password_hash

from backend.database.db import connect
from backend.services import seed_service
from backend.tests.conftest import Api, make_app, sign_in

PW = "Seed-pass-2026"
SPEC = seed_service.load_spec()


def _catalogue(conn, skip=(), weeks_only=()):
    for n, s in enumerate(SPEC["subjects"]):
        if s["nptel_id"] in skip:
            continue
        cid = conn.execute("INSERT INTO nptel_courses (external_id, title, source, url) VALUES (?, ?, 'import', ?)",
                           (s["nptel_id"], f"Fixture NPTEL {n} &amp; co", f"https://example.test/{s['nptel_id']}")).lastrowid
        for w in range(1, 13):
            title = f"Week {w}" if s["nptel_id"] in weeks_only else f"Fixture unit {n}.{w}"
            lectures = None if s["nptel_id"] in weeks_only else f"Lecture {n}.{w}.a; Lecture {n}.{w}.b; Lecture {n}.{w}.c"
            conn.execute("INSERT INTO nptel_modules (course_id, week_no, title, topics_text) VALUES (?, ?, ?, ?)",
                         (cid, w, title, lectures))
    conn.commit()


@pytest.fixture
def db(db_path):
    c = connect(db_path)
    _catalogue(c)
    # real data that must survive a removal
    c.execute("INSERT INTO departments (code, name) VALUES ('CSE', 'Computer Science and Engineering')")
    c.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('realadmin', ?, 'admin', 'Real Admin')",
              (generate_password_hash(PW),))
    c.commit()
    yield c
    c.close()


def _count(c, table, where="1=1", *a):
    return c.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", a).fetchone()[0]


def _apply(c):
    return seed_service.apply(c, SPEC, password_hash=generate_password_hash(PW), backup_file="backup.db")


# ---------------------------------------------------------------- pure
def test_topics_from_modules():
    mods = [{"week_no": 1, "title": "Intro &amp; basics", "topics_text": "Lecture 1: A; B ;  ; Lec 3 - C"},
            {"week_no": 2, "title": "Week 2", "topics_text": None},            # nothing real to name it by
            {"week_no": 3, "title": "Graphs", "topics_text": None}]
    t = seed_service.topics_from_modules(mods)
    assert [x["text"] for x in t] == ["A", "B", "C", "Graphs"]
    assert t[0]["unit_title"] == "Intro & basics" and t[3]["unit_no"] == 3


def test_people_are_unique_and_balanced():
    import random
    f, s = seed_service.people(SPEC, random.Random(2026))
    assert len(f) == 10 and len(s) == 100
    assert len({p["username"] for p in f + s}) == 110 and len({p["roll_no"] for p in s}) == 100
    load = [sum(k in st["subjects"] for st in s) for k in range(10)]
    assert all(len(st["subjects"]) == 3 for st in s) and min(load) >= 25 and max(load) <= 35
    assert s[0]["roll_no"] == "1DL23CS001" and s[0]["username"] == "1dl23cs001"


def test_too_few_names_is_an_error():
    import random
    with pytest.raises(seed_service.SeedError):
        seed_service.people({**SPEC, "first_names": ["A"], "last_names": ["B"]}, random.Random(1))


# ---------------------------------------------------------------- apply
def test_apply_adds_the_batch(db):
    out = _apply(db)
    assert out["added"]["users"] == 110 and out["added"]["faculty"] == 10 and out["added"]["students"] == 100
    assert out["added"]["courses"] == 10 and out["added"]["faculty_courses"] == 10 and out["added"]["enrolments"] == 300
    assert "departments" not in out["added"] and out["reused"]["department"] is not None   # existing CSE reused
    assert _count(db, "courses", "code LIKE 'MCSE%' AND course_type = 'elective'") == 10
    assert _count(db, "syllabus_versions", "status = 'approved' AND source = 'import'") == 10
    assert _count(db, "topics") == 10 * 36
    ev = db.execute("SELECT MIN(score), MAX(score), MIN(assessed_on), MAX(assessed_on), COUNT(*) FROM topic_evidence").fetchone()
    assert 0 <= ev[0] and ev[1] <= 10 and ev[2] >= "2026-08-01" and ev[3] <= "2026-12-31" and 6000 < ev[4] < 7300
    # every seeded row is recorded; titles come from the spec, outline from the catalogue (entities decoded)
    assert _count(db, "seed_rows") == sum(out["added"].values())
    v = db.execute("SELECT * FROM syllabus_versions WHERE version_label = 'NPTEL-106106231'").fetchone()
    assert v["source_file"] == "https://example.test/106106231"
    assert _count(db, "activity_log", "action = 'seed_applied'") == 1


def test_apply_is_deterministic(db_path, tmp_path):
    rows = []
    for path in (db_path, tmp_path / "second.db"):
        if path != db_path:
            from backend.database.migrate import apply_migrations
            apply_migrations(path)
        c = connect(path)
        _catalogue(c)
        _apply(c)
        rows.append(c.execute("SELECT u.username, e.score FROM topic_evidence e JOIN students s ON s.id = e.student_id "
                              "JOIN users u ON u.id = s.user_id ORDER BY e.id LIMIT 50").fetchall())
        c.close()
    assert [tuple(r) for r in rows[0]] == [tuple(r) for r in rows[1]]


def test_missing_catalogue_course_stops_everything(db_path):
    c = connect(db_path)
    _catalogue(c, skip={"106105158"})
    with pytest.raises(seed_service.SeedError, match="106105158 is not in the catalogue"):
        _apply(c)
    assert _count(c, "users") == 0 and _count(c, "courses") == 0 and _count(c, "seed_batches") == 0
    assert any("106105158" in p for p in seed_service.preview(c, SPEC)["problems"])


def test_outline_with_only_week_names_stops(db_path):
    c = connect(db_path)
    _catalogue(c, weeks_only={"106106472"})
    with pytest.raises(seed_service.SeedError, match="no weekly outline"):
        _apply(c)
    assert _count(c, "users") == 0


def test_conflicts_and_reapply_refused(db):
    db.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('1dl23cs007', NULL, 'student', 'X')")
    db.commit()
    with pytest.raises(seed_service.SeedError, match="username 1dl23cs007"):
        _apply(db)
    assert _count(db, "courses") == 0
    db.execute("DELETE FROM users WHERE username = '1dl23cs007'")
    db.commit()
    _apply(db)
    with pytest.raises(seed_service.SeedError, match="already in the database"):
        _apply(db)


def test_seeded_people_can_sign_in_and_see_their_data(db, db_path):
    _apply(db)
    app = make_app(db_path)
    fac = db.execute("SELECT u.username FROM users u JOIN faculty f ON f.user_id = u.id ORDER BY f.id LIMIT 1").fetchone()[0]
    f = Api(sign_in(app, fac, PW))
    assert f.get("/api/auth/me").get_json()["user"]["role"] == "faculty"
    s = Api(sign_in(app, "1dl23cs001", PW))
    comp = s.get("/api/student/me/competency").get_json()
    assert len(comp["courses"]) == 3
    assert any(t["mastery"] is not None for c in comp["courses"] for t in c["topics"])


# ---------------------------------------------------------------- remove
def test_remove_deletes_exactly_the_batch(db):
    before = {t: _count(db, t) for t in ("users", "departments", "nptel_courses", "nptel_modules", "academic_periods")}
    _apply(db)
    out = seed_service.remove(db, SPEC["batch"])
    assert out["removed"]["users"] == 110 and out["removed"]["syllabus_versions"] == 10 and out["kept"] == []
    for t, n in before.items():
        assert _count(db, t) == n, t                                       # real rows untouched, CSE kept
    for t in ("students", "faculty", "courses", "enrolments", "topic_evidence", "topics", "seed_rows"):
        assert _count(db, t) == 0, t
    assert db.execute("SELECT status FROM seed_batches").fetchone()[0] == "removed"
    assert _count(db, "activity_log", "action = 'seed_removed'") == 1
    with pytest.raises(seed_service.SeedError, match="already removed"):
        seed_service.remove(db, SPEC["batch"])
    _apply(db)                                                             # can be seeded again after removal
    assert _count(db, "students") == 100


def test_remove_after_the_app_was_used(db, db_path):
    _apply(db)
    sid = db.execute("SELECT id FROM students WHERE roll_no = '1DL23CS001'").fetchone()[0]
    course = db.execute("SELECT id FROM courses WHERE code = 'MCSE311'").fetchone()[0]
    period = db.execute("SELECT id FROM academic_periods WHERE code = '2026-27-ODD'").fetchone()[0]
    # a real (non-seeded) student enrolled in a seeded subject, and a new syllabus version on a seeded subject
    db.execute("INSERT INTO programs (department_id, code, name) VALUES (1, 'MT', 'M.Tech')")
    db.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('realstu', NULL, 'student', 'Real')")
    real = db.execute("INSERT INTO students (user_id, program_id, roll_no) VALUES "
                      "((SELECT id FROM users WHERE username='realstu'), (SELECT id FROM programs WHERE code='MT'), 'R1')").lastrowid
    db.execute("INSERT INTO enrolments (student_id, course_id, period_id) VALUES (?, ?, ?)", (real, course, period))
    parent = db.execute("SELECT id FROM syllabus_versions WHERE course_id = ?", (course,)).fetchone()[0]
    db.execute("INSERT INTO syllabus_versions (course_id, version_label, status, source, parent_version_id) "
               "VALUES (?, 'v2', 'draft', 'manual', ?)", (course, parent))
    db.execute("INSERT INTO legacy_recommendation_runs (student_id, weight_set_id, threshold_id, data_snapshot_json) "
               "VALUES (?, (SELECT id FROM legacy_weight_sets LIMIT 1), (SELECT id FROM similarity_thresholds LIMIT 1), '{}')", (sid,))
    db.commit()
    out = seed_service.remove(db, SPEC["batch"])
    assert out["removed"]["enrolments_other"] == 1 and out["removed"]["syllabus_versions"] == 11
    assert out["kept"] == ["academic_periods %d (now used by other data)" % period] or out["kept"] == []
    assert _count(db, "students") == 1 and _count(db, "courses") == 0 and _count(db, "legacy_recommendation_runs") == 0


def test_approved_syllabus_of_real_course_still_protected(db):
    _apply(db)
    db.execute("INSERT INTO courses (department_id, code, title, credits) VALUES (1, 'REAL1', 'Real', 3)")
    rid = db.execute("SELECT id FROM courses WHERE code = 'REAL1'").fetchone()[0]
    v = db.execute("INSERT INTO syllabus_versions (course_id, version_label, status, source, approved_at) "
                   "VALUES (?, 'r', 'approved', 'manual', '2026-01-01')", (rid,)).lastrowid
    db.commit()
    db.execute("UPDATE seed_batches SET status = 'removing'")             # even while a removal runs
    with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
        db.execute("DELETE FROM syllabus_versions WHERE id = ?", (v,))
    db.execute("UPDATE seed_batches SET status = 'applied'")
    seeded = db.execute("SELECT id FROM syllabus_versions WHERE status = 'approved' AND course_id <> ?", (rid,)).fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):  # applied batch: protected as usual
        db.execute("DELETE FROM syllabus_versions WHERE id = ?", (seeded,))


def test_unknown_batch(db):
    with pytest.raises(seed_service.SeedError, match="No seed batch"):
        seed_service.remove(db, "nope")


# ---------------------------------------------------------------- command line
def test_cli_check_apply_remove(db, db_path, capsys):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("seed_cli", Path(seed_service.SPEC_FILE).parents[1] / "seed_college.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.main(["--check", "--db", str(db_path)]) == 0
    assert "Nothing was changed" in capsys.readouterr().out and _count(db, "users") == 1
    assert cli.main(["--apply", "--db", str(db_path), "--password-stdin"], stdin=io.StringIO("short\n")) == 1
    assert _count(db, "users") == 1                                       # weak password: nothing added
    assert cli.main(["--apply", "--db", str(db_path), "--password-stdin"], stdin=io.StringIO(PW + "\n")) == 0
    out = capsys.readouterr().out
    assert "Backup:" in out and list((db_path.parent / "backups").glob("*-before-seed-*.db"))
    assert _count(db, "students") == 100
    assert cli.main(["--check", "--db", str(db_path)]) == 1               # now reports the conflicts
    assert cli.main(["--remove", "--yes", "--db", str(db_path)]) == 0
    assert _count(db, "students") == 0
    assert list((db_path.parent / "backups").glob("*-before-seed-removal-*.db"))
