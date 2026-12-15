"""Demo database builder (database/demo/demo_builder.py, database/demo/build_demo_db.py).

The catalogue here is a fictional test fixture (course titles 'Fixture course ...'); the embedder is the deterministic
FakeEmbedder. The real catalogue snapshot is only checked for its shape and provenance.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import sqlite3
import sys
from pathlib import Path

import pytest

from backend.config import PROJECT_ROOT
from backend.database.db import connect
from backend.database.migrate import apply_migrations
from backend.services import minor_degree_service, seed_service
from backend.tests.conftest import FakeEmbedder

PW = "Demo-fixture-pw-1"


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


demo = _load("demo_builder", "database/demo/demo_builder.py")
cli = _load("build_demo_db", "database/demo/build_demo_db.py")

WEEK_WORDS = ["graphs and trees", "dynamic programming", "neural networks", "cloud storage", "language models",
              "project planning", "image generation", "social graphs", "model safety", "gpu kernels"]


def fixture_snapshot(path: Path) -> Path:
    spec = seed_service.load_spec()
    courses = []
    for i, s in enumerate(spec["subjects"]):
        courses.append({
            "external_id": s["nptel_id"], "title": f"Fixture course {i}", "provider": "NPTEL",
            "url": f"https://nptel.ac.in/courses/{s['nptel_id']}", "description": f"Fixture about {WEEK_WORDS[i]}.",
            "collector": "nptel.ac.in", "collected_from": f"https://nptel.ac.in/courses/{s['nptel_id']}",
            "collected_at": "2030-01-01T00:00:00Z", "details_collected_at": "2030-01-01T00:00:00Z", "self_paced": 0,
            "modules": [{"week_no": w, "title": f"Week {w} of {WEEK_WORDS[i]}",
                         "topics_text": "; ".join(f"Lecture {w * 3 + k}: {WEEK_WORDS[i]} part {w}.{k}" for k in range(3))}
                        for w in range(1, 9)],
            "runs": [{"run_period": "Jan 2031", "start_date": "2031-01-01", "end_date": "2031-04-15",
                      "exam_date": "2031-04-15"}]})
    courses.append({"external_id": "ocw:fixture", "title": "Fixture self-paced course", "provider": "MIT OpenCourseWare",
                    "url": "https://ocw.mit.edu/courses/fixture/", "collector": "ocw.mit.edu", "self_paced": 1,
                    "collected_from": "https://ocw.mit.edu/courses/fixture/", "collected_at": "2030-01-01T00:00:00Z",
                    "modules": [], "runs": []})
    path.write_text(json.dumps({"collected_at": "2030-01-01T00:00:00Z", "courses": courses}), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("demo")
    snap = fixture_snapshot(tmp / "snap.json")
    out = tmp / "demo" / "deeplearnedu-demo.db"
    res = demo.build(out, password=PW, snapshot=snap, embedder=FakeEmbedder(), files_dir=tmp / "files", log=lambda *_: None)
    return {"tmp": tmp, "snap": snap, "out": out, "res": res}


def q(path, sql, *p):
    c = connect(path)
    try:
        return c.execute(sql, p).fetchall()
    finally:
        c.close()


# ---------------------------------------------------------------- the built data set
def test_build_makes_a_marked_demo_database_with_every_kind_of_data(built):
    out, counts = built["out"], built["res"]["counts"]
    assert demo.is_demo_db(out)
    assert counts["users"] == {"admin": 1, "faculty": 10, "student": 100}
    assert counts["courses"] == 26 and counts["graded_enrolments"] > 1500
    assert counts["syllabus_versions"] == {"approved": 11, "draft": 1, "extraction_failed": 1}
    assert counts["alignment_runs"] == 10 and counts["alignment_labels"] >= 20
    assert counts["course_matches"].get("removed", 0) >= 1
    assert q(out, "SELECT COUNT(DISTINCT course_id) FROM course_matches WHERE status = 'kept'")[0][0] == 10
    v2 = counts["recommendations_v2"]
    for status in ("accepted", "change_requested", "published", "proposed", "declined"):
        assert v2.get(status, 0) >= 1, status
    assert counts["classic_recommendation_runs"] == 12 and counts["faculty_feedback"] >= 10
    assert counts["explanation_ratings"] >= 10 and counts["teaching_needs"] >= 1
    assert sum(counts["learning_paths"].values()) == 12 and counts["prerequisite_edges"] == 5
    # no work files left behind; uploads sit next to the demo database
    assert not list(out.parent.glob("*.building*")) and (out.parent / "uploads").is_dir()


def test_every_action_is_in_the_activity_log_under_the_person_who_did_it(built):
    actions = {r[0]: r[1] for r in q(built["out"], "SELECT action, COUNT(DISTINCT user_id) FROM activity_log "
                                                   "WHERE user_id IS NOT NULL GROUP BY action")}
    for a in ("login_success", "import_committed", "syllabus_uploaded", "syllabus_approved", "course_auto_match",
              "v2_run", "v2_published", "v2_accepted", "v2_change_requested", "v2_admin_changed", "alignment_labelled"):
        assert a in actions, a
    assert actions["v2_accepted"] > 10                        # many different students
    assert q(built["out"], "SELECT 1 FROM activity_log WHERE action = 'demo_database_built'")


def test_grades_give_varied_cgpa_and_minor_degree_outcomes(built):
    c = connect(built["out"])
    try:
        ids = [r[0] for r in c.execute("SELECT id FROM students ORDER BY roll_no")]
        results = [minor_degree_service.evaluate(c, i) for i in ids]
    finally:
        c.close()
    outcomes = {r["status"] for r in results}
    assert len(outcomes) >= 2, outcomes
    backlogs = q(built["out"], "SELECT COUNT(DISTINCT student_id) FROM enrolments e WHERE status = 'failed' AND NOT EXISTS "
                               "(SELECT 1 FROM enrolments x WHERE x.student_id = e.student_id AND x.course_id = e.course_id "
                               "AND x.status = 'completed')")[0][0]
    assert 1 <= backlogs < 50
    assert q(built["out"], "SELECT COUNT(*) FROM students WHERE grade_scale_id IS NULL")[0][0] == 0


def test_demo_accounts_sign_in_with_the_demo_password(built):
    from backend.tests.conftest import make_app
    app = make_app(built["out"])
    for username in (demo.ADMIN_USERNAME, "1dl23cs001", q(built["out"], "SELECT username FROM users WHERE role = 'faculty' "
                                                                         "ORDER BY username LIMIT 1")[0][0]):
        c = app.test_client()
        token = c.get("/api/auth/me").get_json()["csrf_token"]
        r = c.post("/api/auth/login", json={"username": username, "password": PW}, headers={"X-CSRF-Token": token})
        assert r.status_code == 200, (username, r.get_json())


def test_files_for_live_demos_are_written(built):
    files = built["tmp"] / "files"
    assert len(list((files / "syllabi").glob("MCSE3* syllabus.pdf"))) == 10
    assert (files / "syllabi" / "MCSE333 scanned copy (no text).pdf").exists()
    head = (files / "import_past_grades.csv").read_text(encoding="utf-8").splitlines()[0]
    assert head == "roll_no,course_code,period_code,attempt_no,grade"


# ---------------------------------------------------------------- safety, idempotence, removal
def test_refuses_to_write_the_real_database(tmp_path, monkeypatch):
    real = tmp_path / "real.db"
    apply_migrations(real)
    monkeypatch.setattr(demo, "real_db_path", lambda: real.resolve())
    with pytest.raises(demo.DemoError, match="real database"):
        demo.build(real, password=PW, snapshot=fixture_snapshot(tmp_path / "s.json"))
    with pytest.raises(demo.DemoError, match="different file"):
        demo.build(tmp_path / "x.db", password=PW, source_db=tmp_path / "x.db", snapshot=tmp_path / "s.json")
    with pytest.raises(demo.DemoError, match="real database"):
        demo.remove(real)


def test_refuses_to_replace_a_file_that_is_not_a_demo_database(tmp_path):
    other = tmp_path / "mine.db"
    apply_migrations(other)
    with pytest.raises(demo.DemoError, match="not a demo database"):
        demo.build(other, password=PW, snapshot=fixture_snapshot(tmp_path / "s.json"))
    with pytest.raises(demo.DemoError, match="not built by the demo builder"):
        demo.remove(other)
    assert other.exists()


def test_invalid_input_is_refused_before_anything_is_written(tmp_path):
    out = tmp_path / "d.db"
    with pytest.raises(demo.DemoError, match="snapshot not found"):
        demo.build(out, password=PW, snapshot=tmp_path / "missing.json")
    with pytest.raises(demo.DemoError, match="Source database not found"):
        demo.build(out, password=PW, source_db=tmp_path / "nope.db", snapshot=fixture_snapshot(tmp_path / "s.json"))
    from backend.services.auth_service import AuthError
    with pytest.raises(AuthError):
        demo.build(out, password="short", snapshot=tmp_path / "s.json")
    assert not out.exists()


def test_rebuild_gives_the_same_data_and_backs_up_the_old_file(built):
    first = built["res"]["counts"]
    again = demo.build(built["out"], password=PW, snapshot=built["snap"], embedder=FakeEmbedder(),
                       files_dir=built["tmp"] / "files", log=lambda *_: None)["counts"]
    first = {k: v for k, v in first.items() if k != "activity_log"}
    assert {k: v for k, v in again.items() if k != "activity_log"} == first
    assert list((built["out"].parent / "backups").glob("deeplearnedu-demo-before-demo-rebuild-*.db"))


def test_build_from_a_copy_only_reads_the_source(tmp_path):
    src = tmp_path / "real.db"
    apply_migrations(src)
    c = connect(src)
    c.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('yash', 'x', 'admin', 'Yash')")
    c.commit()
    c.close()
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    out = tmp_path / "demo" / "d.db"
    demo.build(out, password=PW, source_db=src, snapshot=fixture_snapshot(tmp_path / "s.json"), embedder=FakeEmbedder(),
               files_dir=tmp_path / "files", log=lambda *_: None)
    assert hashlib.sha256(src.read_bytes()).hexdigest() == before
    assert q(out, "SELECT COUNT(*) FROM users WHERE username = 'yash'")[0][0] == 1          # the copy keeps real rows
    assert q(src, "SELECT COUNT(*) FROM users")[0][0] == 1


def test_a_failed_build_leaves_the_previous_demo_untouched(built, monkeypatch):
    before = q(built["out"], "SELECT COUNT(*) FROM activity_log")[0][0]

    def boom(self):
        raise demo.DemoError("stop here")
    monkeypatch.setattr(demo._Flow, "run", boom)
    with pytest.raises(demo.DemoError, match="stop here"):
        demo.build(built["out"], password=PW, snapshot=built["snap"], embedder=FakeEmbedder(),
                   files_dir=built["tmp"] / "files", log=lambda *_: None)
    assert demo.is_demo_db(built["out"]) and q(built["out"], "SELECT COUNT(*) FROM activity_log")[0][0] == before
    assert not list(built["out"].parent.glob("*.building*"))


def test_cli_check_and_remove(built, capsys, tmp_path):
    copy = tmp_path / "demo2" / "d.db"
    copy.parent.mkdir()
    s, d = sqlite3.connect(built["out"]), sqlite3.connect(copy)
    s.backup(d)
    d.close()
    s.close()
    assert cli.main(["check", "--out", str(copy)]) == 0
    assert json.loads(capsys.readouterr().out)["users"]["student"] == 100
    assert cli.main(["remove", "--out", str(copy), "--yes"]) == 0
    assert not copy.exists() and list((copy.parent / "backups").glob("*.db"))
    assert cli.main(["check", "--out", str(copy)]) == 1


# ---------------------------------------------------------------- pieces
def test_snapshot_never_overwrites_a_hand_entered_course_and_adds_missing_runs(tmp_path):
    db = tmp_path / "s.db"
    apply_migrations(db)
    snap = fixture_snapshot(tmp_path / "s.json")
    first = json.loads(snap.read_text())["courses"][0]
    c = connect(db)
    c.execute("INSERT INTO nptel_courses (external_id, title, source) VALUES (?, 'My own title', 'manual')",
              (first["external_id"],))
    c.execute("INSERT INTO nptel_courses (external_id, title, source, collector) VALUES (?, 'Collected', 'import', "
              "'nptel.ac.in')", (json.loads(snap.read_text())["courses"][1]["external_id"],))
    c.commit()
    res = demo.load_snapshot(c, snap)
    assert res["kept_existing"] == 2 and res["added"] == len(json.loads(snap.read_text())["courses"]) - 2
    assert c.execute("SELECT title FROM nptel_courses WHERE external_id = ?", (first["external_id"],)).fetchone()[0] == "My own title"
    assert c.execute("SELECT COUNT(*) FROM nptel_runs r JOIN nptel_courses n ON n.id = r.course_id "
                     "WHERE n.external_id = ?", (first["external_id"],)).fetchone()[0] == 0     # manual: untouched
    assert c.execute("SELECT COUNT(*) FROM nptel_runs r JOIN nptel_courses n ON n.id = r.course_id WHERE n.title = "
                     "'Collected'").fetchone()[0] == 1                                       # collected: run added
    again = demo.load_snapshot(c, snap)
    assert again["added"] == 0 and again["runs_added"] == 0                                  # idempotent
    c.close()


@pytest.mark.parametrize("pct,grade", [(100, "O"), (90, "O"), (89.9, "A+"), (70, "A"), (60, "B+"), (55, "B"),
                                       (50, "C"), (40, "P"), (39.9, "F"), (0, "F")])
def test_vtu_grade_bands(pct, grade):
    assert demo.grade_for(pct) == grade


def test_grade_rows_are_deterministic_and_use_the_vtu_course_list():
    spec = seed_service.load_spec()
    _, students = seed_service.people(spec, random.Random(2026))
    courses = demo.past_courses()
    a = demo.grade_rows(students, courses, random.Random(1))
    assert a == demo.grade_rows(students, courses, random.Random(1))
    assert {r["course_code"] for r in a} == {c["code"] for c in courses} and len(courses) == 16
    assert all(r["attempt_no"] == 2 for r in a if r["period_code"] == "2024-25-EVEN" and r["course_code"].startswith("BCS3"))


def test_real_catalogue_snapshot_has_provenance_and_the_subjects_outlines():
    data = json.loads(demo.SNAPSHOT.read_text(encoding="utf-8"))
    courses = {c["external_id"]: c for c in data["courses"]}
    assert all(c["collected_from"] and c["collected_at"] and c["collector"] in ("nptel.ac.in", "ocw.mit.edu")
               for c in courses.values())
    assert not any("is_verified" in c for c in courses.values())                            # loaded as unverified
    for s in seed_service.load_spec()["subjects"]:
        assert courses[s["nptel_id"]]["modules"], s["code"]
    assert any(r["start_date"] and r["start_date"] >= "2027-01-01" for c in courses.values() for r in c["runs"])
