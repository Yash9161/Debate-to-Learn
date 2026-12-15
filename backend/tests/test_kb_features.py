"""Knowledge base and the six v2 features (backend/services/kb_service.py, backend/ai/features.py). Fixture world."""
import pytest

from backend.ai import features as feat
from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"), "c301": q("SELECT id FROM courses WHERE code = 'FX301'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"), "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "ds": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'"),
           "db": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-003'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db_path": db_path, "app": app,
         "f1": Api(sign_in(app, "fx_faculty1", SPW)), "f2": Api(sign_in(app, "fx_faculty2", SPW)),
         "admin": Api(sign_in(app, "fx_admin", SPW)), "stu1": Api(sign_in(app, "fx_student1", SPW)),
         "anon": Api(app.test_client())}
    return e


def _match(env):
    assert env["f1"].post(f"/api/courses/{env['c201']}/auto-match", {}).status_code == 201


def _compute(env, who="f1"):
    return env[who].post(f"/api/v2/courses/{env['c201']}/features", {})


# ---------------------------------------------------------------- pure
def test_day_one_renormalises_and_reports_completeness():
    w = {k: 1.0 for k in feat.FEATURES}
    f = {"topic_match": 0.8, "gap_coverage": 0.6, "prereq_readiness": None, "video_match": None,
         "trend_urgency": None, "faculty_priority": 0.0}
    score, complete = feat.day_one(f, w)
    assert score == pytest.approx((0.8 + 0.6 + 0.0) / 3) and complete == 0.5
    assert feat.day_one({k: None for k in feat.FEATURES}, w) == (None, 0.0)


def test_trend_urgency():
    trends = {1: {"direction": "falling", "change": -0.2}, 2: {"direction": "rising", "change": 0.3}, 3: None}
    assert feat.trend_urgency([{"topic_id": 1}, {"topic_id": 2}], trends, max_boost=0.25) == pytest.approx(0.4)
    assert feat.trend_urgency([{"topic_id": 3}], trends, max_boost=0.25) is None


# ---------------------------------------------------------------- compute
def test_needs_matches_first(env):
    r = _compute(env)
    assert r.status_code == 409 and "Auto match" in r.get_json()["error"]


def test_needs_approved_syllabus(env):
    env["f2"].post(f"/api/courses/{env['c301']}/auto-match", {})
    r = env["f2"].post(f"/api/v2/courses/{env['c301']}/features", {})
    assert r.status_code == 409 and "approved syllabus" in r.get_json()["error"]


def test_compute_builds_features_for_every_student_and_candidate(env):
    _match(env)
    r = _compute(env)
    assert r.status_code == 201
    out = r.get_json()
    assert out["students"] == 3 and out["candidates"] == 3 and out["edges"] > 0
    d = env["f1"].get(f"/api/v2/courses/{env['c201']}/features").get_json()
    assert d["features"] == list(feat.FEATURES) and len(d["students"]) == 3
    s1 = next(s for s in d["students"] if s["student_id"] == env["s1"])
    best = s1["options"][0]
    assert best["rank"] == 1 and best["nptel_course_id"] == env["ds"]          # covers stacks/queues and heaps
    f = best["features"]
    assert f["gap_coverage"] > 0 and 0 <= f["topic_match"] <= 1 and f["faculty_priority"] == 0
    assert f["video_match"] is None and "video_match" in best["evidence"]["missing"]     # no media: not guessed
    assert best["evidence"]["gaps"] == 2 and best["evidence"]["paths"]
    # students without topic evidence have no gaps: gap coverage is unknown, not zero
    s2 = next(s for s in d["students"] if s["student_id"] == env["s2"])
    assert all(o["features"]["gap_coverage"] is None for o in s2["options"])
    assert all(0 <= o["completeness"] <= 1 for s in d["students"] for o in s["options"])


def test_prerequisite_readiness_uses_recorded_edges_only(env):
    _match(env)
    _compute(env)
    d = env["f1"].get(f"/api/v2/courses/{env['c201']}/features").get_json()
    by = {o["nptel_course_id"]: o for s in d["students"] if s["student_id"] == env["s1"] for o in s["options"]}
    # fixture edge: NPTEL-001 is a prerequisite of NPTEL-002 (an external course completion cannot be checked)
    assert by[env["db"]]["features"]["prereq_readiness"] is None                          # no edges recorded
    assert by[env["db"]]["evidence"]["prerequisites"] == []


def test_faculty_priority_and_removed_candidates(env):
    _match(env)
    c = connect(env["db_path"])
    heaps = c.execute("SELECT id FROM topics WHERE text = 'Heaps and priority queues'").fetchone()[0]
    fid = c.execute("SELECT f.id FROM faculty f JOIN users u ON u.id = f.user_id WHERE u.username = 'fx_faculty1'").fetchone()[0]
    c.execute("INSERT INTO faculty_needs (faculty_id, topic_id, priority) VALUES (?, ?, 3)", (fid, heaps))
    mid = c.execute("SELECT id FROM course_matches WHERE nptel_course_id = ?", (env["db"],)).fetchone()[0]
    c.commit()
    env["f1"].patch(f"/api/course-matches/{mid}", {"status": "removed"})
    _compute(env)
    d = env["f1"].get(f"/api/v2/courses/{env['c201']}/features").get_json()
    s1 = next(s for s in d["students"] if s["student_id"] == env["s1"])
    assert env["db"] not in {o["nptel_course_id"] for o in s1["options"]}             # removed: not a candidate
    assert s1["options"][0]["features"]["faculty_priority"] == 1.0


def test_kb_edges_and_paths(env):
    _match(env)
    _compute(env)
    c = connect(env["db_path"])
    rels = {r[0]: r[1] for r in c.execute("SELECT rel, COUNT(*) FROM kb_edges GROUP BY rel")}
    assert {"HAS_TOPIC", "HAS_GAP", "COVERED_BY", "PART_OF", "MATCHES"} <= set(rels) and rels["HAS_GAP"] == 2
    r = env["f1"].get(f"/api/v2/courses/{env['c201']}/paths?student_id={env['s1']}&nptel_course_id={env['ds']}")
    paths = r.get_json()["items"]
    assert paths and all(p[0] == f"student:{env['s1']}" and p[1].startswith("topic:") and p[2].startswith("nptel_module:")
                         for p in paths)
    assert env["f1"].get(f"/api/v2/courses/{env['c201']}/paths").status_code == 400
    assert env["f1"].get(f"/api/v2/courses/{env['c201']}/paths?student_id=999999&nptel_course_id=1").status_code == 404


def test_recompute_replaces_rows(env):
    _match(env)
    _compute(env)
    _compute(env)
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM student_course_features").fetchone()[0] == 3 * 3
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'v2_features_computed'").fetchone()[0] == 2


# ---------------------------------------------------------------- access
def test_access_by_role(env):
    _match(env)
    path = f"/api/v2/courses/{env['c201']}/features"
    assert env["admin"].post(path, {}).status_code == 201
    assert env["f2"].post(path, {}).status_code == 403
    assert env["f2"].get(path).status_code == 403
    assert env["stu1"].get(path).status_code == 403
    assert env["anon"].get(path).status_code == 401
    assert env["admin"].get("/api/v2/courses/999999/features").status_code == 404
    assert env["admin"].post("/api/v2/courses/999999/features", {}).status_code == 404


def test_same_day_marks_give_no_trend(env):
    # the fixture's marks for student 1 are all on one date: no trend can be read from them
    _match(env)
    _compute(env)
    d = env["f1"].get(f"/api/v2/courses/{env['c201']}/features").get_json()
    s1 = next(s for s in d["students"] if s["student_id"] == env["s1"])
    assert s1["options"][0]["features"]["trend_urgency"] is None


def test_falling_subject_trend_raises_urgency(env):
    c = connect(env["db_path"])
    t = c.execute("SELECT id FROM topics WHERE text = 'Binary trees and binary search trees'").fetchone()[0]
    for day, score in [("2026-03-01", 8), ("2026-03-08", 6), ("2026-03-15", 4)]:
        c.execute("INSERT INTO topic_evidence (student_id, topic_id, assessment_name, score, max_score, assessed_on, "
                  "source) VALUES (?, ?, ?, ?, 10, ?, 'manual')", (env["s1"], t, f"Quiz {day}", score, day))
    c.commit()
    _match(env)
    _compute(env)
    d = env["f1"].get(f"/api/v2/courses/{env['c201']}/features").get_json()
    best = next(s for s in d["students"] if s["student_id"] == env["s1"])["options"][0]
    assert best["features"]["trend_urgency"] > 0 and best["evidence"]["trend_basis"] in ("topics", "subject")
