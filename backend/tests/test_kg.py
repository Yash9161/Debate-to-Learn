import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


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


def test_v1_learning_path_routes_are_gone(env):
    """Learning paths were built from v1 recommendation runs; both were retired (migration 027)."""
    assert env["stu1"].get("/api/student/me/path").status_code == 404
    assert env["stu1"].post("/api/student/me/path/build").status_code in (404, 405)
    assert env["f1"].get(f"/api/students/{env['s1']}/path").status_code == 404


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
