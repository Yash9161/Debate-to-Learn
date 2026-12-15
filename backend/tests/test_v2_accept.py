"""v2 student accept / request change, Requests tab, admin-only lock and course detail. Fixture world."""
import sqlite3

import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"), "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "ds": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'"),
           "ga": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-002'"),
           "f1_user": q("SELECT id FROM users WHERE username = 'fx_faculty1'"),
           "admin_user": q("SELECT id FROM users WHERE username = 'fx_admin'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db_path": db_path, "app": app,
         "f1": Api(sign_in(app, "fx_faculty1", SPW)), "f2": Api(sign_in(app, "fx_faculty2", SPW)),
         "admin": Api(sign_in(app, "fx_admin", SPW)), "stu1": Api(sign_in(app, "fx_student1", SPW)),
         "stu2": Api(sign_in(app, "fx_student2", SPW)), "anon": Api(app.test_client())}
    assert e["f1"].post(f"/api/courses/{ids['c201']}/auto-match", {}).status_code == 201
    assert e["f1"].post(f"/api/v2/courses/{ids['c201']}/run", {}).status_code == 201
    return e


def _mine(env, who="stu1"):
    r = env[who].get("/api/v2/student/me/recommendations")
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def _publish_all(env):
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True}).status_code == 200


def _rec(env, sid):
    c = connect(env["db_path"])
    rid = c.execute("SELECT id FROM recommendations_v2 WHERE student_id = ? AND status <> 'superseded' "
                    "ORDER BY round DESC", (sid,)).fetchone()[0]
    c.close()
    return rid


# ---------------------------------------------------------------- student view
def test_student_sees_only_published_own_rows(env):
    assert _mine(env) == {"items": [], "pending": 0}                       # proposed is not shown
    _publish_all(env)
    d = _mine(env)
    assert d["pending"] == 1 and [i["student_id"] for i in d["items"]] == [env["s1"]]
    assert d["items"][0]["nptel_course_id"] == env["ds"] and d["items"][0]["locked"] is False


def test_accept_locks_and_rerun_leaves_it(env):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    r = env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/accept", {})
    assert r.status_code == 200 and r.get_json()["item"]["status"] == "accepted"
    d = _mine(env)
    assert d["pending"] == 0 and d["items"][0]["locked"] is True
    # accepting again, asking for a change, declining or rerunning do not move it
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/accept", {}).status_code == 409
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/request-change", {"reason": "other"}).status_code == 409
    assert env["f1"].post(f"/api/v2/recommendations/{rid}/decline", {}).status_code == 409
    out = env["f1"].post(f"/api/v2/courses/{env['c201']}/run", {}).get_json()
    assert out["locked"] == 1
    c = connect(env["db_path"])
    assert c.execute("SELECT status FROM recommendations_v2 WHERE id = ?", (rid,)).fetchone()[0] == "accepted"
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'v2_accepted'").fetchone()[0] == 1
    c.close()


def test_request_change_goes_to_requests_tab_and_rerun_excludes_course(env):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    r = env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/request-change", {"reason": "I did this course last year"})
    assert r.status_code == 200 and r.get_json()["item"]["status"] == "change_requested"
    req = env["f1"].get(f"/api/v2/recommendations?course_id={env['c201']}&requests=1").get_json()
    assert req["total"] == 1 and req["items"][0]["reason"] == "I did this course last year"
    assert env["f2"].get("/api/v2/recommendations?requests=1").get_json()["total"] == 0
    # student still sees the request while it waits
    assert [i["status"] for i in _mine(env)["items"]] == ["change_requested"]
    # rerun for this student: a different course, the request leaves the tab
    out = env["f1"].post(f"/api/v2/courses/{env['c201']}/run", {"student_ids": [env["s1"]]}).get_json()
    assert out["proposed"] == 1
    assert env["f1"].get(f"/api/v2/recommendations?course_id={env['c201']}&requests=1").get_json()["total"] == 0
    new = _rec(env, env["s1"])
    env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"ids": [new]})
    d = _mine(env)
    assert [(i["status"], i["nptel_course_id"] != env["ds"]) for i in d["items"]] == [("published", True)]


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "no"}, {"reason": 7}, {"reason": "x" * 1001}])
def test_request_change_needs_a_reason(env, body):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/request-change", body).status_code == 400


def test_student_cannot_touch_other_or_unpublished_rows(env):
    rid1 = _rec(env, env["s1"])
    # proposed (not yet published) looks unknown to the student
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{rid1}/accept", {}).status_code == 404
    _publish_all(env)
    rid2 = _rec(env, env["s2"])
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{rid2}/accept", {}).status_code == 404
    assert env["stu1"].get(f"/api/v2/recommendations/{rid2}/detail").status_code == 404
    assert env["stu1"].post("/api/v2/student/me/recommendations/999999/accept", {}).status_code == 404


# ---------------------------------------------------------------- the lock
def test_database_blocks_changes_to_an_accepted_row(env):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/accept", {})
    c = connect(env["db_path"])
    with pytest.raises(sqlite3.IntegrityError, match="locked"):
        c.execute("UPDATE recommendations_v2 SET nptel_course_id = ? WHERE id = ?", (env["ga"], rid))
    with pytest.raises(sqlite3.IntegrityError, match="locked"):           # a faculty member is not enough
        c.execute("UPDATE recommendations_v2 SET status = 'superseded', unlocked_by = ? WHERE id = ?", (env["f1_user"], rid))
    with pytest.raises(sqlite3.IntegrityError, match="administrator"):
        c.execute("INSERT INTO recommendations_v2 (student_id, course_id, nptel_course_id, round, confidence, features_json, "
                  "status, created_by) VALUES (?, ?, ?, 9, 0, '{}', 'superseded', ?)", (env["s1"], env["c201"], env["ga"], env["f1_user"]))
        c.execute("INSERT INTO recommendations_v2 (student_id, course_id, nptel_course_id, round, confidence, features_json, "
                  "status, created_by) VALUES (?, ?, ?, 10, 0, '{}', 'accepted', ?)", (env["s2"], env["c201"], env["ga"], env["f1_user"]))
    c.close()


def test_admin_changes_accepted_course_with_reason(env):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/accept", {})
    url = f"/api/v2/recommendations/{rid}/admin-change"
    assert env["f1"].post(url, {"nptel_course_id": env["ga"], "reason": "Clash"}).status_code == 403
    assert env["stu1"].post(url, {"nptel_course_id": env["ga"], "reason": "Clash"}).status_code == 403
    assert env["admin"].post(url, {"nptel_course_id": env["ga"]}).status_code == 400          # reason needed
    assert env["admin"].post(url, {"nptel_course_id": env["ds"], "reason": "Clash"}).status_code == 400   # same course
    assert env["admin"].post(url, {"nptel_course_id": 999999, "reason": "Clash"}).status_code == 400      # not matched
    assert env["admin"].post(url, {"nptel_course_id": "x", "reason": "Clash"}).status_code == 400
    r = env["admin"].post(url, {"nptel_course_id": env["ga"], "reason": "Timetable clash with the lab"})
    assert r.status_code == 201, r.get_json()
    new = r.get_json()["item"]
    assert new["status"] == "accepted" and new["nptel_course_id"] == env["ga"] and new["evidence"]["admin_set"]
    d = _mine(env)
    assert [(i["nptel_course_id"], i["locked"]) for i in d["items"]] == [(env["ga"], True)]
    ev = env["admin"].get(f"/api/v2/recommendations/{rid}/events").get_json()["items"]
    assert ev[-1]["event"] == "admin_changed" and ev[-1]["reason"] == "Timetable clash with the lab"
    # the old row is no longer accepted: a second change goes through the new row
    assert env["admin"].post(url, {"nptel_course_id": env["ds"], "reason": "again"}).status_code == 409
    assert env["admin"].post("/api/v2/recommendations/999999/admin-change", {"nptel_course_id": env["ga"], "reason": "x y z"}).status_code == 404
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'v2_admin_changed'").fetchone()[0] == 1
    c.close()


def test_admin_change_needs_an_accepted_row(env):
    rid = _rec(env, env["s1"])
    assert env["admin"].post(f"/api/v2/recommendations/{rid}/admin-change",
                             {"nptel_course_id": env["ga"], "reason": "x y z"}).status_code == 409


# ---------------------------------------------------------------- course detail
def test_course_detail(env):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    r = env["stu1"].get(f"/api/v2/recommendations/{rid}/detail")
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    assert d["course"]["external_id"] == "FIXTURE-NPTEL-001" and d["item"]["id"] == rid
    assert isinstance(d["weeks"], list) and isinstance(d["runs"], list) and d["videos"] == []
    assert d["subject_image"] is False and d["locked"] is False
    assert env["stu1"].get(f"/api/v2/recommendations/{rid}/image").status_code == 404     # no picture yet
    assert env["f1"].get(f"/api/v2/recommendations/{rid}/detail").status_code == 200
    assert env["admin"].get(f"/api/v2/recommendations/{rid}/detail").status_code == 200
    assert env["f2"].get(f"/api/v2/recommendations/{rid}/detail").status_code == 403
    assert env["stu2"].get(f"/api/v2/recommendations/{rid}/detail").status_code == 404
    assert env["anon"].get(f"/api/v2/recommendations/{rid}/detail").status_code == 401
    assert env["admin"].get("/api/v2/recommendations/999999/detail").status_code == 404


# ---------------------------------------------------------------- roles on the student endpoints
def test_student_endpoints_by_role(env):
    _publish_all(env)
    rid = _rec(env, env["s1"])
    for who, code in (("f1", 403), ("admin", 403), ("anon", 401)):
        assert env[who].get("/api/v2/student/me/recommendations").status_code == code
        assert env[who].post(f"/api/v2/student/me/recommendations/{rid}/accept", {}).status_code == code
        assert env[who].post(f"/api/v2/student/me/recommendations/{rid}/request-change", {"reason": "abc"}).status_code == code
    assert env["anon"].post(f"/api/v2/recommendations/{rid}/admin-change", {}).status_code == 401
