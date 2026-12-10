import pytest

from backend.ai import prereq_graph
from backend.ai.ranking import coverage, redundancy, weighted_score
from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"
W = {"coverage": 0.4, "prereq_fit": 0.2, "redundancy_penalty": 0.15, "availability": 0.15, "freshness": 0.1,
     "faculty_priority": 0.0}


# ---------------------------------------------------------------- pure
def test_weighted_score_known_value():
    f = {"coverage": 0.5, "prereq_fit": 1.0, "availability": 1.0, "freshness": 0.3, "faculty_priority": 0.0, "redundancy": 0.2}
    r = weighted_score(f, W)
    # (0.2 + 0.2 + 0.15 + 0.03 + 0 - 0.03) / 0.85 = 0.55 / 0.85
    assert r["score"] == pytest.approx(0.55 / 0.85, abs=1e-6)
    assert sum(r["contributions"].values()) == pytest.approx(r["raw"], abs=1e-6)
    assert r["contributions"]["redundancy"] < 0


def test_weighted_score_clipped_and_invalid():
    f = {"coverage": 0, "prereq_fit": 0, "availability": 0, "freshness": 0, "faculty_priority": 0, "redundancy": 1}
    assert weighted_score(f, W)["score"] == 0.0 and weighted_score(f, W)["raw"] < 0
    with pytest.raises(ValueError):
        weighted_score(f, {**{k: 0 for k in W}, "redundancy_penalty": 1})


def test_coverage_weights_bigger_gaps_more():
    gaps = [{"topic_id": 1, "need": 0.7}, {"topic_id": 2, "need": 0.1}]
    assert coverage(gaps, {1: 0.8}) == pytest.approx(0.8 * 0.7 / 0.8)
    assert coverage(gaps, {2: 0.8}) == pytest.approx(0.8 * 0.1 / 0.8)
    assert coverage([], {1: 1}) == 0.0


def test_redundancy_share():
    assert redundancy([0.6], [0.2]) == pytest.approx(0.75)
    assert redundancy([], [0.5]) == 0.0 and redundancy([], []) == 0.0


def test_prereq_graph():
    edges = [{"id": 1, "src_type": "course", "src_id": 1, "dst_type": "nptel_course", "dst_id": 5, "verified": 1},
             {"id": 2, "src_type": "nptel_course", "src_id": 5, "dst_type": "nptel_course", "dst_id": 6, "verified": 0}]
    g = prereq_graph.build(edges)
    assert prereq_graph.cycles(g) == []
    assert prereq_graph.direct_prerequisites(g, "nptel_course:6") == [("nptel_course:5", False)]
    assert prereq_graph.would_create_cycle(g, "nptel_course:6", "course:1") == ["course:1", "nptel_course:5", "nptel_course:6"]
    assert prereq_graph.would_create_cycle(g, "course:1", "nptel_course:6") is None
    assert prereq_graph.would_create_cycle(g, "course:1", "course:1") == ["course:1"]
    g.add_edge("nptel_course:6", "course:1", id=3, verified=True)
    assert len(prereq_graph.cycles(g)) == 1 and "course:1" in prereq_graph.nodes_in_cycles(g)


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"),
           "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "s3": q("SELECT id FROM students WHERE roll_no = 'FX-0003'"),
           "c101": q("SELECT id FROM courses WHERE code = 'FX101'"),
           "n1": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'"),
           "n2": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-002'"),
           "n3": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-003'")}
    ids["topics"] = [r[0] for r in c.execute("SELECT id FROM topics WHERE version_id = ? ORDER BY order_no", (ids["v201"],))]
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    env = {**ids, "db": db_path, "f1": Api(sign_in(app, "fx_faculty1", SPW)),
           "admin": Api(sign_in(app, "fx_admin", SPW)), "stu1": Api(sign_in(app, "fx_student1", SPW)),
           "stu2": Api(sign_in(app, "fx_student2", SPW))}
    return env


def match(env):
    assert env["f1"].post("/api/alignment/run", {"version_id": env["v201"]}).status_code == 201


def gen(env, sid, who="f1"):
    r = env[who].post(f"/api/students/{sid}/recommendations/run")
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def test_not_matched_yet(env):
    d = gen(env, env["s1"])
    assert d["run"]["reason"] == "not_matched" and d["recommended"] == [] and "matching" in d["run"]["reason_text"].lower()


def test_no_evidence_means_no_recommendations(env):
    match(env)
    d = gen(env, env["s2"])
    assert d["run"]["reason"] == "no_evidence" and d["recommended"] == []
    assert "CGPA" in d["run"]["reason_text"]


def test_no_gaps(env):
    match(env)
    for i, t in enumerate(env["topics"][:2]):
        env["f1"].post("/api/evidence", {"student_id": env["s3"], "topic_id": t, "assessment_name": f"Q{i}", "score": 9, "max_score": 10})
    d = gen(env, env["s3"])
    assert d["run"]["reason"] == "no_gaps"


def test_recommendations_for_student_with_gaps(env, db_path):
    match(env)
    d = gen(env, env["s1"])
    run = d["run"]
    assert run["reason"] is None and len(run["gaps"]) == 2
    assert 1 <= len(d["recommended"]) <= 5 and "not probabilities" in run["score_note"]
    items = d["recommended"] + d["other_candidates"]
    assert [i["rank"] for i in items] == list(range(1, len(items) + 1))
    assert [i["score"] for i in items] == sorted((i["score"] for i in items), reverse=True)
    gap_ids = {g["topic_id"] for g in run["gaps"]}
    for it in items:
        # reproducible from stored factors and weights
        assert weighted_score(it["factors"], run["weights"])["score"] == pytest.approx(it["score"], abs=1e-6)
        assert it["matched_gaps"] and all(m["topic_id"] in gap_ids for m in it["matched_gaps"])
        assert all(0 <= v <= 1 for v in it["factors"].values())
        codes = {f["code"] for f in it["flags"]}
        assert "availability_unknown" in codes and "data_unverified" in codes   # fixture runs have no dates, courses are unverified
    by_id = {i["nptel_course_id"]: i for i in items}
    assert "prerequisite_data_missing" in {f["code"] for f in by_id[env["n1"]]["flags"]}
    if env["n2"] in by_id:   # fixture: NPTEL-001 -> NPTEL-002 (unverified)
        codes = {f["code"] for f in by_id[env["n2"]]["flags"]}
        assert {"prerequisite_unknown", "prerequisite_unverified"} <= codes
    c = connect(db_path)
    # Phase 10: every stored recommendation carries a heuristic confidence in [0, 1]
    assert c.execute("SELECT COUNT(*) FROM recommendations WHERE confidence IS NULL OR confidence < 0 OR confidence > 1").fetchone()[0] == 0
    c.close()


def test_course_prerequisite_completion_changes_fit(env):
    match(env)
    r = env["f1"].post("/api/prerequisites", {"src_type": "course", "src_id": env["c101"], "dst_type": "nptel_course",
                                              "dst_id": env["n1"]})
    assert r.status_code == 201
    d = gen(env, env["s1"])   # s1 completed FX101
    it = next(i for i in d["recommended"] + d["other_candidates"] if i["nptel_course_id"] == env["n1"])
    assert it["factors"]["prereq_fit"] == 1.0 and it["prerequisites"][0]["state"] == "completed"


def test_weights_change_scores_and_is_recorded(env):
    match(env)
    before = gen(env, env["s1"])
    res = env["admin"].post("/api/config/weights", {**W, "coverage": 2.0, "note": "coverage heavy"})
    assert res.status_code == 201
    after = gen(env, env["s1"])
    assert after["run"]["weight_set_id"] != before["run"]["weight_set_id"]
    assert after["run"]["weights"]["coverage"] == 2.0
    assert env["f1"].post("/api/config/weights", W).status_code == 403
    zero = {k: 0 for k in W}
    assert env["admin"].post("/api/config/weights", {**zero, "redundancy_penalty": 1}).status_code == 400
    assert env["admin"].post("/api/config/weights", {**W, "coverage": -1}).status_code == 400


def test_student_access(env):
    match(env)
    r = env["stu1"].post("/api/student/me/recommendations/run")
    assert r.status_code == 201 and r.get_json()["recommended"]
    assert env["stu1"].get("/api/student/me/recommendations").get_json()["run"]["id"] == r.get_json()["run"]["id"]
    assert env["stu1"].get(f"/api/students/{env['s2']}/recommendations").status_code == 403
    assert env["stu1"].post(f"/api/students/{env['s2']}/recommendations/run").status_code == 403
    assert env["stu2"].get("/api/student/me/recommendations").get_json()["run"] is None
    assert env["admin"].get("/api/students/99999/recommendations").status_code == 404


def test_prerequisite_api(env, db_path):
    f1 = env["f1"]
    base = {"src_type": "nptel_course", "src_id": env["n2"], "dst_type": "nptel_course", "dst_id": env["n3"]}
    assert f1.post("/api/prerequisites", base).status_code == 201
    assert f1.post("/api/prerequisites", base).status_code == 409                       # duplicate
    # the fixture already has n1 -> n2, so n3 -> n1 would close n1 -> n2 -> n3 -> n1
    cyc = f1.post("/api/prerequisites", {"src_type": "nptel_course", "src_id": env["n3"], "dst_type": "nptel_course",
                                         "dst_id": env["n1"]})
    assert cyc.status_code == 409 and "cycle" in cyc.get_json()["error"] and len(cyc.get_json()["cycle"]) == 3
    assert f1.post("/api/prerequisites", {**base, "dst_id": env["n2"]}).status_code == 409   # self loop is a cycle
    c = connect(db_path)
    draft_topic = c.execute("SELECT t.id FROM topics t JOIN syllabus_versions v ON v.id = t.version_id WHERE v.status = 'draft'").fetchone()[0]
    c.close()
    r = f1.post("/api/prerequisites", {"src_type": "topic", "src_id": draft_topic, "dst_type": "nptel_course", "dst_id": env["n1"]})
    assert r.status_code == 400 and "approved" in r.get_json()["error"]
    assert f1.post("/api/prerequisites", {**base, "src_id": 99999}).status_code == 400
    listed = f1.get("/api/prerequisites").get_json()
    assert listed["report"]["cycles"] == [] and listed["report"]["unverified_edges"] == 3
    missing = {n["id"] for n in listed["report"]["nptel_without_prerequisite_data"]}
    assert env["n1"] in missing and env["n3"] not in missing
    eid = next(e["id"] for e in listed["items"] if e["src_id"] == env["n2"] and e["dst_id"] == env["n3"])
    assert env["stu1"].delete(f"/api/prerequisites/{eid}").status_code == 403
    assert f1.delete(f"/api/prerequisites/{eid}").status_code == 200
    assert f1.delete(f"/api/prerequisites/{eid}").status_code == 404


def test_existing_cycle_is_reported_and_flagged(env, db_path):
    match(env)
    c = connect(db_path)   # bypass the API (e.g. a bad import) to create a cycle n2 -> n1
    c.execute("INSERT INTO prerequisite_edges (src_type, src_id, dst_type, dst_id, source) VALUES ('nptel_course', ?, 'nptel_course', ?, 'import')",
              (env["n2"], env["n1"]))
    c.close()
    rep = env["f1"].get("/api/prerequisites").get_json()["report"]
    assert len(rep["cycles"]) == 1
    d = gen(env, env["s1"])
    flagged = [i for i in d["recommended"] + d["other_candidates"] if any(f["code"] == "prerequisite_cycle" for f in i["flags"])]
    assert {i["nptel_course_id"] for i in flagged} <= {env["n1"], env["n2"]} and flagged
