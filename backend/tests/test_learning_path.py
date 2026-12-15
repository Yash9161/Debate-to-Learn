"""Learning paths (SYN-17): the pure planner, and the path worked out from v2 recommendations. Fixture world."""
from datetime import date, timedelta

import pytest

from backend.ai.paths import plan
from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"
TODAY = date(2026, 6, 1)


def d(n):
    return (TODAY + timedelta(days=n)).isoformat()


def course(title, rank=1, runs=None, blockers=None, unknowns=None):
    return {"title": title, "rank": rank, "runs": runs or [], "external_blockers": blockers or [],
            "external_unknowns": unknowns or []}


def run(name, s=None, e=None):
    return {"run_period": name, "start_date": s, "end_date": e, "exam_date": None}


# ---------------------------------------------------------------- planner (pure)
def test_empty():
    assert plan({}, [])["status"] == "empty"


def test_self_paced_course_can_start_any_time_and_does_not_block_its_dependents():
    sp = {**course("OCW", 1), "self_paced": True}
    r = plan({1: sp}, [], today=TODAY)
    assert r["status"] == "feasible" and r["steps"][0]["state"] == "self_paced" and r["steps"][0]["run"] is None
    c = {1: sp, 2: course("B", 2, [run("B1", d(10), d(40))])}
    r = plan(c, [(1, 2)], today=TODAY)
    assert r["status"] == "feasible"
    b = r["steps"][1]
    assert b["state"] == "scheduled" and b["run"]["run_period"] == "B1" and "self-paced prerequisite first" in b["notes"][0]


def test_undated_runs_are_unknown_unless_the_course_is_self_paced():
    r = plan({1: {**course("X", 1, [run("R")]), "self_paced": True}}, [], today=TODAY)
    assert r["steps"][0]["state"] == "self_paced"   # undated runs: treated as self-paced, no date invented
    assert r["steps"][0]["run"] is None
    r = plan({1: course("Y", 1, [run("R")])}, [], today=TODAY)
    assert r["status"] == "feasible_with_unknowns" and r["steps"][0]["state"] == "date_unknown"


def test_prerequisite_order_and_scheduling():
    c = {1: course("A", 2, [run("A1", d(10), d(50))]), 2: course("B", 1, [run("B1", d(20), d(60)), run("B2", d(80), d(120))]),
         3: course("C", None, [run("C1", d(130), d(170))])}
    r = plan(c, [(1, 2), (2, 3)], today=TODAY)
    assert r["status"] == "feasible"
    assert [s["title"] for s in r["steps"]] == ["A", "B", "C"]
    by = {s["title"]: s for s in r["steps"]}
    assert by["B"]["run"]["run_period"] == "B2"        # B1 starts before A ends
    assert by["C"]["role"] == "prerequisite" and by["B"]["prerequisites"] == ["A"]


def test_no_run_after_prerequisite_is_infeasible():
    c = {1: course("A", 1, [run("A1", d(10), d(100))]), 2: course("B", 2, [run("B1", d(20), d(60))])}
    r = plan(c, [(1, 2)], today=TODAY)
    assert r["status"] == "infeasible" and r["steps"][1]["state"] == "no_run"


def test_only_ended_runs_is_infeasible():
    r = plan({1: course("Old", 1, [run("R", d(-100), d(-50))])}, [], today=TODAY)
    assert r["status"] == "infeasible" and r["steps"][0]["state"] == "no_run"


def test_running_run_is_usable():
    r = plan({1: course("Now", 1, [run("R", d(-5), d(30))])}, [], today=TODAY)
    assert r["status"] == "feasible" and r["steps"][0]["run"]["run_period"] == "R"


def test_missing_dates_are_unknown_not_assumed():
    c = {1: course("A", 1, [run("A1")]), 2: course("B", 2, [run("B1", d(10), d(40))])}
    r = plan(c, [(1, 2)], today=TODAY)
    assert r["status"] == "feasible_with_unknowns"
    assert r["steps"][0]["state"] == "date_unknown"
    assert "cannot be confirmed" in r["steps"][1]["notes"][0]


def test_cycle_is_reported_not_broken():
    c = {1: course("A", 1), 2: course("B", 2)}
    r = plan(c, [(1, 2), (2, 1)], today=TODAY)
    assert r["status"] == "infeasible" and r["issues"][0]["code"] == "cycle"
    assert all(s["order"] is None and s["state"] == "unordered" for s in r["steps"])


def test_external_blockers_and_unknowns():
    r = plan({1: course("A", 1, [run("R", d(5), d(30))], blockers=["complete X first."])}, [], today=TODAY)
    assert r["status"] == "infeasible" and r["steps"][0]["state"] == "blocked"
    r = plan({1: course("A", 1, [run("R", d(5), d(30))], unknowns=["no evidence yet for T."])}, [], today=TODAY)
    assert r["status"] == "feasible_with_unknowns" and r["steps"][0]["state"] == "scheduled"


def test_independent_courses_ordered_by_earliest_run():
    c = {1: course("Late", 1, [run("L", d(90), d(120))]), 2: course("Early", 2, [run("E", d(5), d(30))])}
    assert [s["title"] for s in plan(c, [], today=TODAY)["steps"]] == ["Early", "Late"]


# ---------------------------------------------------------------- API (v2 recommendations)
@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"),
           "c301": q("SELECT id FROM courses WHERE code = 'FX301'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"),
           "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db": db_path, "f1": Api(sign_in(app, "fx_faculty1", SPW)), "f2": Api(sign_in(app, "fx_faculty2", SPW)),
         "admin": Api(sign_in(app, "fx_admin", SPW)), "stu1": Api(sign_in(app, "fx_student1", SPW)),
         "anon": Api(app.test_client())}
    assert e["f1"].post(f"/api/courses/{ids['c201']}/auto-match", {}).status_code == 201
    return e


def _publish_s1(env):
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/run", {"student_ids": [env["s1"]]}).status_code == 201
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True}).status_code == 200
    return env["stu1"].get("/api/v2/student/me/recommendations").get_json()["items"][0]


def test_empty_path_before_anything_is_published(env):
    p = env["stu1"].get("/api/v2/student/me/path").get_json()["path"]
    assert p["status"] == "empty" and p["steps"] == [] and p["issues"][0]["code"] == "no_recommendations"


def test_path_follows_published_and_accepted_courses(env):
    rec = _publish_s1(env)
    p = env["stu1"].get("/api/v2/student/me/path").get_json()["path"]
    step = next(s for s in p["steps"] if s["nptel_course_id"] == rec["nptel_course_id"])
    assert step["role"] == "recommended" and step["subject"] == "FX201" and step["recommendation_status"] == "published"
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{rec['id']}/accept", {}).status_code == 200
    p = env["f1"].get(f"/api/v2/students/{env['s1']}/path").get_json()["path"]
    assert next(s for s in p["steps"] if s["nptel_course_id"] == rec["nptel_course_id"])["recommendation_status"] == "accepted"


def test_proposed_courses_are_not_in_the_path(env):
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/run", {"student_ids": [env["s1"]]}).status_code == 201
    assert env["stu1"].get("/api/v2/student/me/path").get_json()["path"]["status"] == "empty"   # not published yet


def test_prerequisites_order_and_block_the_path(env):
    today = date.today()
    iso = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    rec = _publish_s1(env)
    a, target = env["admin"], rec["nptel_course_id"]
    n3 = a.post("/api/nptel/courses", {"title": "Prerequisite-only course"}).get_json()["id"]
    a.post(f"/api/nptel/courses/{n3}/runs", {"run_period": "P-1", "start_date": iso(10), "end_date": iso(40)})
    c = connect(env["db"])                                       # date the target's runs after the prerequisite
    c.execute("UPDATE nptel_runs SET start_date = ?, end_date = ? WHERE course_id = ?", (iso(50), iso(90), target))
    if not c.execute("SELECT COUNT(*) FROM nptel_runs WHERE course_id = ?", (target,)).fetchone()[0]:
        c.execute("INSERT INTO nptel_runs (course_id, run_period, start_date, end_date) VALUES (?, 'P-2', ?, ?)",
                  (target, iso(50), iso(90)))
    c.commit()
    c.close()
    assert env["f1"].post("/api/prerequisites", {"src_type": "nptel_course", "src_id": n3, "dst_type": "nptel_course",
                                                 "dst_id": target}).status_code == 201
    p = env["stu1"].get("/api/v2/student/me/path").get_json()["path"]
    ids = [s["nptel_course_id"] for s in p["steps"]]
    assert p["status"] == "feasible", p
    assert ids.index(n3) < ids.index(target)
    by = {s["nptel_course_id"]: s for s in p["steps"]}
    assert by[n3]["role"] == "prerequisite" and by[target]["prerequisites"] == ["Prerequisite-only course"]
    assert any(i["code"] == "added_prerequisites" for i in p["issues"])
    # an institutional prerequisite the student has not completed blocks the course (never assumed done)
    assert env["f1"].post("/api/prerequisites", {"src_type": "course", "src_id": env["c301"], "dst_type": "nptel_course",
                                                 "dst_id": target}).status_code == 201
    p = env["stu1"].get("/api/v2/student/me/path").get_json()["path"]
    step = next(s for s in p["steps"] if s["nptel_course_id"] == target)
    assert p["status"] == "infeasible" and step["state"] == "blocked" and "FX301" in step["notes"][0]


def test_path_access(env):
    _publish_s1(env)
    assert env["admin"].get(f"/api/v2/students/{env['s1']}/path").status_code == 200
    assert env["f2"].get(f"/api/v2/students/{env['s1']}/path").status_code == 403     # not their student
    assert env["stu1"].get(f"/api/v2/students/{env['s2']}/path").status_code == 403   # students only see their own
    assert env["anon"].get("/api/v2/student/me/path").status_code == 401
    assert env["admin"].get("/api/v2/students/999999/path").status_code == 404
    assert env["admin"].get("/api/v2/student/me/path").status_code == 403
