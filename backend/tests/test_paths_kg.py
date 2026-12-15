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


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"),
           "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "c301": q("SELECT id FROM courses WHERE code = 'FX301'"),
           "n1": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'"),
           "n2": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-002'")}
    ids["runs"] = {r[0]: r[1] for r in c.execute("SELECT course_id, id FROM nptel_runs")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db": db_path, "f1": Api(sign_in(app, "fx_faculty1", SPW)), "admin": Api(sign_in(app, "fx_admin", SPW)),
         "stu1": Api(sign_in(app, "fx_student1", SPW))}
    assert e["f1"].post("/api/alignment/run", {"version_id": e["v201"]}).status_code == 201
    return e


def build(env, sid, who="f1"):
    r = env[who].post(f"/api/students/{sid}/path/build")
    return r


def test_path_requires_recommendations(env):
    r = build(env, env["s1"])
    assert r.status_code == 409 and "recommendations first" in r.get_json()["error"]


def test_path_from_recommendations_with_unknown_dates(env):
    env["f1"].post(f"/api/students/{env['s1']}/recommendations/run")
    r = build(env, env["s1"])
    assert r.status_code == 201
    p = r.get_json()["path"]
    assert p["status"] == "feasible_with_unknowns"          # fixture runs have no dates
    assert all(s["state"] == "date_unknown" for s in p["steps"])
    titles = [s["nptel_course_id"] for s in p["steps"]]
    if env["n1"] in titles and env["n2"] in titles:         # fixture edge NPTEL-001 -> NPTEL-002
        assert titles.index(env["n1"]) < titles.index(env["n2"])
    assert p["outdated"] is False


def test_dated_runs_make_a_feasible_ordered_path(env, db_path):
    today = date.today()
    iso = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    a = env["admin"]
    # A course created after matching cannot be a candidate, so it can only enter the path as a prerequisite.
    n3 = a.post("/api/nptel/courses", {"title": "Prerequisite-only course"}).get_json()["id"]
    a.post(f"/api/nptel/courses/{n3}/runs", {"run_period": "P-1", "start_date": iso(10), "end_date": iso(40)})
    for cid, rid in env["runs"].items():
        a.patch(f"/api/nptel/runs/{rid}", {"start_date": iso(140), "end_date": iso(170)})
    a.patch(f"/api/nptel/runs/{env['runs'][env['n1']]}", {"start_date": iso(50), "end_date": iso(90)})
    a.patch(f"/api/nptel/runs/{env['runs'][env['n2']]}", {"start_date": iso(100), "end_date": iso(130)})
    # NPTEL-003 is required before NPTEL-001 (it is not recommended itself for this student)
    assert env["f1"].post("/api/prerequisites", {"src_type": "nptel_course", "src_id": n3, "dst_type": "nptel_course",
                                                 "dst_id": env["n1"]}).status_code == 201
    env["f1"].post(f"/api/students/{env['s1']}/recommendations/run")
    p = build(env, env["s1"]).get_json()["path"]
    assert p["status"] == "feasible", p
    ids = [s["nptel_course_id"] for s in p["steps"]]
    assert n3 in ids and env["n1"] in ids and ids.index(n3) < ids.index(env["n1"])
    by = {s["nptel_course_id"]: s for s in p["steps"]}
    assert by[n3]["role"] == "prerequisite" and by[env["n1"]]["role"] == "recommended"
    assert by[env["n1"]]["run"]["start_date"] == iso(50) and by[env["n1"]]["prerequisites"] == [by[n3]["title"]]
    assert any(i["code"] == "added_prerequisites" for i in p["issues"])

    # an institutional prerequisite the student has not completed blocks the course
    assert env["f1"].post("/api/prerequisites", {"src_type": "course", "src_id": env["c301"], "dst_type": "nptel_course",
                                                 "dst_id": env["n1"]}).status_code == 201
    p = build(env, env["s1"]).get_json()["path"]
    step = next(s for s in p["steps"] if s["nptel_course_id"] == env["n1"])
    assert p["status"] == "infeasible" and step["state"] == "blocked" and "FX301" in step["notes"][0]


def test_outdated_flag_and_empty_path(env):
    env["f1"].post(f"/api/students/{env['s1']}/recommendations/run")
    build(env, env["s1"])
    env["f1"].post(f"/api/students/{env['s1']}/recommendations/run")
    assert env["f1"].get(f"/api/students/{env['s1']}/path").get_json()["path"]["outdated"] is True
    env["f1"].post(f"/api/students/{env['s2']}/recommendations/run")     # no evidence -> nothing recommended
    p = build(env, env["s2"]).get_json()["path"]
    assert p["status"] == "empty" and p["steps"] == [] and "No topic-level assessments" in p["issues"][0]["message"]


def test_path_access(env):
    env["stu1"].post("/api/student/me/recommendations/run")
    r = env["stu1"].post("/api/student/me/path/build")
    assert r.status_code == 201 and env["stu1"].get("/api/student/me/path").get_json()["path"]["id"] == r.get_json()["path"]["id"]
    assert env["stu1"].get(f"/api/students/{env['s2']}/path").status_code == 403
    assert env["stu1"].post(f"/api/students/{env['s2']}/path/build").status_code == 403
    assert env["admin"].get("/api/students/9999/path").status_code == 404


# ---------------------------------------------------------------- knowledge graph
def test_kg_summary_matches_database(env):
    topic = env["f1"].get("/api/topics/approved").get_json()["items"][0]["id"]
    env["f1"].post("/api/faculty/me/needs", {"topic_id": topic, "priority": 2})
    s = env["f1"].get("/api/kg/summary").get_json()
    assert s["consistent_with_database"] is True, s["mismatches"]
    assert s["nodes"]["topic"] == 7 and s["nodes"]["nptel_course"] == 3 and s["nodes"]["student"] == 3
    assert s["nodes"]["syllabus_version"] == 1          # draft versions are not in the graph
    assert s["edges"]["ALIGNS_TO"] > 0 and s["edges"]["NEEDS_SUPPORT"] == 1 and s["edges"]["PREREQ_OF"] == 3
    assert s["health"]["prerequisite_cycles"] == [] and s["health"]["approved_versions_not_matched"] == 0


def test_kg_node_graph_search(env):
    t = env["f1"].get("/api/topics/approved").get_json()["items"][0]
    nd = env["f1"].get(f"/api/kg/node?key=topic:{t['id']}").get_json()
    types = {(e["type"], e["direction"]) for e in nd["edges"]}
    assert ("HAS_TOPIC", "in") in types and ("ALIGNS_TO", "out") in types
    g1 = env["f1"].get(f"/api/kg/graph?focus=topic:{t['id']}&depth=1").get_json()
    g2 = env["f1"].get(f"/api/kg/graph?focus=topic:{t['id']}&depth=2").get_json()
    assert g1["focus"] == f"topic:{t['id']}" and len(g2["nodes"]) >= len(g1["nodes"]) > 1
    assert all(e["src"] in {n["key"] for n in g2["nodes"]} for e in g2["edges"])
    assert env["f1"].get("/api/kg/graph?focus=topic:999999").status_code == 404
    assert env["f1"].get("/api/kg/graph?focus=nonsense").status_code == 400
    assert env["f1"].get(f"/api/kg/graph?focus=topic:{t['id']}&depth=3").status_code == 400
    hits = env["f1"].get("/api/kg/search?q=heaps").get_json()["items"]
    assert any(h["type"] == "topic" for h in hits) and any(h["type"] == "nptel_module" for h in hits)
    assert env["f1"].get("/api/kg/search?q=h").status_code == 400
    assert env["stu1"].get("/api/kg/summary").status_code == 403
