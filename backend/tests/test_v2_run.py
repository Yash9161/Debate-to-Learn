"""v2 Run / Publish / Rerun / Decline per subject (backend/services/v2_recommendation_service.py). Fixture world."""
import pytest

from backend.database.db import connect
from backend.services import v2_recommendation_service as svc
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"), "c301": q("SELECT id FROM courses WHERE code = 'FX301'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"), "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "ds": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db_path": db_path, "app": app,
         "f1": Api(sign_in(app, "fx_faculty1", SPW)), "f2": Api(sign_in(app, "fx_faculty2", SPW)),
         "admin": Api(sign_in(app, "fx_admin", SPW)), "stu1": Api(sign_in(app, "fx_student1", SPW)),
         "anon": Api(app.test_client())}
    assert e["f1"].post(f"/api/courses/{ids['c201']}/auto-match", {}).status_code == 201
    return e


def _run(env, who="f1", body=None):
    return env[who].post(f"/api/v2/courses/{env['c201']}/run", body or {})


def _list(env, who="f1", qs=""):
    r = env[who].get(f"/api/v2/recommendations?course_id={env['c201']}{qs}")
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def _db(env):
    return connect(env["db_path"])


# ---------------------------------------------------------------- pure
def test_confidence_mixes_completeness_and_margin():
    assert svc.confidence({"score": 0.5, "completeness": 1.0}, {"score": 0.25}) == 80     # 60 + 40 * 0.5
    assert svc.confidence({"score": 0.5, "completeness": 0.5}, {"score": 0.5}) == 30      # no margin
    assert svc.confidence({"score": 0.5, "completeness": 0.5}, None) == 50                # nothing to compare


# ---------------------------------------------------------------- run
def test_run_proposes_best_course_with_two_alternatives(env):
    r = _run(env)
    assert r.status_code == 201, r.get_json()
    out = r.get_json()
    assert out["proposed"] == 3 and out["locked"] == 0 and out["superseded"] == 0
    d = _list(env)
    assert d["total"] == 3 and d["by_status"] == {"proposed": 3}
    s1 = next(i for i in d["items"] if i["student_id"] == env["s1"])
    assert s1["nptel_course_id"] == env["ds"] and s1["round"] == 1
    assert len(s1["alternatives"]) == 2 and all(a["nptel_course_id"] != env["ds"] for a in s1["alternatives"])
    assert 0 <= s1["confidence"] <= 100 and s1["gaps_closed"]                     # closes stacks/queues or heaps
    assert set(s1["features"]) >= {"topic_match", "gap_coverage"} and s1["faculty_names"]
    ev = env["f1"].get(f"/api/v2/recommendations/{s1['id']}/events").get_json()["items"]
    assert [e["event"] for e in ev] == ["proposed"]
    c = _db(env)
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'v2_run'").fetchone()[0] == 1
    c.close()


def test_rerun_supersedes_and_keeps_history(env):
    _run(env)
    out = _run(env).get_json()
    assert out["proposed"] == 3 and out["superseded"] == 3
    d = _list(env)
    assert d["total"] == 3 and {i["round"] for i in d["items"]} == {2}
    h = _list(env, qs="&history=1")
    assert h["total"] == 6 and h["by_status"] == {"proposed": 3, "superseded": 3}


def test_run_for_chosen_students_only(env):
    out = _run(env, body={"student_ids": [env["s1"]]}).get_json()
    assert out["proposed"] == 1
    assert [i["student_id"] for i in _list(env)["items"]] == [env["s1"]]


def test_declined_course_is_left_out_of_the_next_round(env):
    _run(env)
    s1 = next(i for i in _list(env)["items"] if i["student_id"] == env["s1"])
    r = env["f1"].post(f"/api/v2/recommendations/{s1['id']}/decline", {"reason": "  Already  done this one "})
    assert r.status_code == 200 and r.get_json()["item"]["status"] == "declined"
    assert r.get_json()["item"]["reason"] == "Already done this one"
    _run(env, body={"student_ids": [env["s1"]]})
    new = [i for i in _list(env)["items"] if i["student_id"] == env["s1"] and i["status"] == "proposed"][0]
    assert new["nptel_course_id"] != env["ds"] and new["round"] == 2
    assert env["ds"] in new["evidence"]["excluded"] and len(new["alternatives"]) == 1
    # a declined row cannot be declined again
    assert env["f1"].post(f"/api/v2/recommendations/{s1['id']}/decline", {}).status_code == 409


def test_accepted_student_is_locked(env):
    _run(env)
    c = _db(env)
    c.execute("UPDATE recommendations_v2 SET status = 'accepted' WHERE student_id = ?", (env["s1"],))
    c.commit()
    c.close()
    out = _run(env).get_json()
    assert out["locked"] == 1 and out["proposed"] == 2
    s1 = [i for i in _list(env)["items"] if i["student_id"] == env["s1"]]
    assert [i["status"] for i in s1] == ["accepted"]


def test_run_without_matches_or_students(env):
    # FX301: draft syllabus -> the feature step explains why nothing can run
    r = env["f2"].post(f"/api/v2/courses/{env['c301']}/run", {})
    assert r.status_code == 409


# ---------------------------------------------------------------- publish / decline
def test_publish_selected_then_all(env):
    _run(env)
    items = _list(env)["items"]
    first = items[0]["id"]
    r = env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"ids": [first]})
    assert r.status_code == 200 and r.get_json() == {"published": 1}
    assert _list(env)["by_status"] == {"published": 1, "proposed": 2}
    # the same id again is no longer proposed: nothing is published
    r = env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"ids": [first, items[1]["id"]]})
    assert r.status_code == 409 and _list(env)["by_status"] == {"published": 1, "proposed": 2}
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True}).get_json() == {"published": 2}
    assert _list(env, qs="&status=published")["total"] == 3
    ev = env["admin"].get(f"/api/v2/recommendations/{first}/events").get_json()["items"]
    assert [e["event"] for e in ev] == ["proposed", "published"] and ev[1]["actor_name"]


def test_published_can_be_declined_and_rerun_supersedes_published(env):
    _run(env)
    env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True})
    out = _run(env).get_json()
    assert out["superseded"] == 3
    rid = _list(env)["items"][0]["id"]
    env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"ids": [rid]})
    assert env["f1"].post(f"/api/v2/recommendations/{rid}/decline", {}).status_code == 200


@pytest.mark.parametrize("body", [{}, {"ids": "1"}, {"ids": [0]}, {"ids": [True]}, {"ids": ["a"]}])
def test_publish_rejects_invalid_input(env, body):
    _run(env)
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", body).status_code == 400


def test_invalid_input(env):
    assert _run(env, body={"student_ids": "x"}).status_code == 400
    assert _run(env, body={"student_ids": [999999]}).status_code == 400     # not enrolled
    _run(env)
    rid = _list(env)["items"][0]["id"]
    assert env["f1"].post(f"/api/v2/recommendations/{rid}/decline", {"reason": 5}).status_code == 400
    assert env["f1"].post(f"/api/v2/recommendations/{rid}/decline", {"reason": "x" * 1001}).status_code == 400
    assert env["f1"].get("/api/v2/recommendations?status=bogus").status_code == 400
    assert env["f1"].get("/api/v2/recommendations?course_id=abc").status_code == 400


def test_unknown_ids(env):
    assert env["admin"].post("/api/v2/courses/999999/run", {}).status_code == 404
    assert env["admin"].post("/api/v2/courses/999999/publish", {"all": True}).status_code == 404
    assert env["admin"].post("/api/v2/recommendations/999999/decline", {}).status_code == 404
    assert env["admin"].get("/api/v2/recommendations/999999/events").status_code == 404


# ---------------------------------------------------------------- filters and access
def test_filters(env):
    _run(env)
    s1 = next(i for i in _list(env)["items"] if i["student_id"] == env["s1"])
    assert _list(env, qs=f"&usn={s1['roll_no']}")["total"] == 1
    assert _list(env, qs=f"&student={s1['student_name'][:4]}")["total"] >= 1
    fac = s1["faculty_names"].split(",")[0][:5]
    assert _list(env, qs=f"&faculty={fac}")["total"] == 3
    assert _list(env, qs="&faculty=nobody-like-this")["total"] == 0
    assert _list(env, qs="&status=declined")["total"] == 0


def test_empty_list(env):
    assert _list(env) == {"items": [], "total": 0, "by_status": {}}


def test_access_by_role(env):
    _run(env)
    rid = _list(env)["items"][0]["id"]
    # admin sees everything; the other faculty member sees none of FX201's rows and cannot act on them
    assert env["admin"].get("/api/v2/recommendations").get_json()["total"] == 3
    assert env["f2"].get("/api/v2/recommendations").get_json()["total"] == 0
    assert env["f2"].post(f"/api/v2/courses/{env['c201']}/run", {}).status_code == 403
    assert env["f2"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True}).status_code == 403
    assert env["f2"].post(f"/api/v2/recommendations/{rid}/decline", {}).status_code == 403
    assert env["f2"].get(f"/api/v2/recommendations/{rid}/events").status_code == 403
    for path in ("/api/v2/recommendations", f"/api/v2/recommendations/{rid}/events"):
        assert env["stu1"].get(path).status_code == 403
        assert env["anon"].get(path).status_code == 401
    assert env["stu1"].post(f"/api/v2/courses/{env['c201']}/run", {}).status_code == 403
    assert env["anon"].post(f"/api/v2/courses/{env['c201']}/run", {}).status_code in (401, 403)
    assert env["admin"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True}).status_code == 200
