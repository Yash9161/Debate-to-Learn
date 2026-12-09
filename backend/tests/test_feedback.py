import json

import pytest

from backend.ai import feedback_learning as fl
from backend.database.db import connect
from backend.services import feedback_service
from backend.services.errors import ServiceError
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "seed-pass-123"
W = {"coverage": 0.4, "prereq_fit": 0.2, "redundancy_penalty": 0.15, "availability": 0.15, "freshness": 0.1,
     "faculty_priority": 0.1}


def f(**kw):
    return {"coverage": 0.5, "prereq_fit": 0.5, "availability": 0.5, "freshness": 0.5, "faculty_priority": 0.0,
            "redundancy": 0.0, **kw}


# ---------------------------------------------------------------- pure
def test_consensus_majority_and_ties():
    assert fl.consensus(["accept"]) == 1
    assert fl.consensus(["reject", "correct", "accept"]) == 0
    assert fl.consensus(["accept", "reject"]) is None
    assert fl.consensus([]) is None


def test_below_minimum_changes_nothing_at_n_minus_1_and_proposes_at_n():
    ex = [(f(coverage=0.9), 1), (f(coverage=0.2), 0)] * 5          # 10 examples
    below = fl.propose(ex[:9], W, rate=0.5, max_step=0.2, min_n=10)
    assert below["status"] == "below_minimum" and "stored for evaluation only" in below["message"]
    assert "weights" not in below
    at = fl.propose(ex, W, rate=0.5, max_step=0.2, min_n=10)
    assert at["status"] == "ready" and at["n"] == 10
    cov = next(c for c in at["changes"] if c["factor"] == "coverage")
    # difference 0.7 x rate 0.5 = 0.35, capped at +0.2
    assert cov["difference"] == pytest.approx(0.7) and cov["multiplier"] == pytest.approx(1.2)
    assert at["weights"]["coverage"] == pytest.approx(0.48)
    assert at["weights"]["prereq_fit"] == pytest.approx(0.2)            # no difference, no change


def test_all_reject_is_one_sided():
    ex = [(f(), 0)] * 12
    p = fl.propose(ex, W, rate=0.5, max_step=0.2, min_n=10)
    assert p["status"] == "one_sided" and "weights" not in p


def test_redundancy_direction_and_zero_weight_stays_zero():
    ex = [(f(redundancy=0.0, faculty_priority=1.0), 1), (f(redundancy=0.4, faculty_priority=0.0), 0)]
    p = fl.propose(ex, {**W, "faculty_priority": 0.0}, rate=0.5, max_step=0.2, min_n=2)
    red = next(c for c in p["changes"] if c["factor"] == "redundancy")
    assert red["difference"] == pytest.approx(-0.4) and red["multiplier"] == pytest.approx(1.2)   # rejected items more redundant
    assert p["weights"]["redundancy_penalty"] == pytest.approx(0.18)
    assert p["weights"]["faculty_priority"] == 0.0


def test_identical_factors_mean_no_change():
    p = fl.propose([(f(), 1), (f(), 0)], W, rate=0.5, max_step=0.2, min_n=2)
    assert p["status"] == "no_change"


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'SMP-0001'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "f1": Api(sign_in(app, "sample_faculty1", SPW)), "f2": Api(sign_in(app, "sample_faculty2", SPW)),
         "admin": Api(sign_in(app, "sample_admin", SPW)), "stu1": Api(sign_in(app, "sample_student1", SPW))}
    assert e["f1"].post("/api/alignment/run", {"version_id": e["v201"]}).status_code == 201
    d = e["f1"].post(f"/api/students/{e['s1']}/recommendations/run").get_json()
    e["rec"] = d["recommended"][0]
    return e


def test_submit_update_and_validation(env, db_path):
    rid = env["rec"]["id"]
    url = f"/api/recommendations/{rid}/feedback"
    assert env["f1"].put(url, {"decision": "accept"}).status_code == 201
    r = env["f1"].put(url, {"decision": "reject"})
    assert r.status_code == 400 and r.get_json()["field"] == "reason"
    assert env["f1"].put(url, {"decision": "reject", "reason": "Too basic"}).status_code == 200   # updates the same record
    r = env["f1"].put(url, {"decision": "correct", "reason": "Better one exists"})
    assert r.get_json()["field"] == "corrected_nptel_course_id"
    r = env["f1"].put(url, {"decision": "correct", "reason": "x", "corrected_nptel_course_id": env["rec"]["nptel_course_id"]})
    assert r.status_code == 400
    r = env["f1"].put(url, {"decision": "correct", "reason": "x", "corrected_nptel_course_id": 999999})
    assert r.status_code == 400
    assert env["f1"].put(url, {"decision": "maybe"}).status_code == 400
    assert env["f1"].put(url, {"decision": "accept", "extra": 1}).status_code == 400
    assert env["f1"].put("/api/recommendations/999999/feedback", {"decision": "accept"}).status_code == 404
    c = connect(db_path)
    rows = c.execute("SELECT decision, relevance_grade, reason FROM recommendation_feedback").fetchall()
    logs = c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'recommendation_feedback'").fetchone()[0]
    c.close()
    assert [tuple(r) for r in rows] == [("reject", 0, "Too basic")] and logs == 2


def test_feedback_only_on_recommended_items(env, db_path):
    c = connect(db_path)
    rid = _synthetic(c, env["s1"], [f()], recommended=0)[0]
    c.close()
    r = env["f1"].put(f"/api/recommendations/{rid}/feedback", {"decision": "accept"})
    assert r.status_code == 409 and r.get_json()["code"] == "not_recommended"


def test_feedback_permissions(env):
    url = f"/api/recommendations/{env['rec']['id']}/feedback"
    assert env["stu1"].put(url, {"decision": "accept"}).status_code == 403
    assert env["admin"].put(url, {"decision": "accept"}).status_code == 403
    assert env["stu1"].get(f"/api/students/{env['s1']}/recommendations/feedback").status_code == 403
    assert env["stu1"].get("/api/feedback/summary").status_code == 403
    assert env["f1"].post("/api/feedback/learning/apply").status_code == 403
    assert env["f1"].post("/api/feedback/learning/settings", {"learning_enabled": True, "min_sample_size": 30}).status_code == 403
    assert env["f1"].post("/api/config/weights/1/activate").status_code == 403


def test_conflicting_feedback_is_excluded(env):
    rid = env["rec"]["id"]
    env["f1"].put(f"/api/recommendations/{rid}/feedback", {"decision": "accept"})
    env["f2"].put(f"/api/recommendations/{rid}/feedback", {"decision": "reject", "reason": "Not relevant"})
    fb = env["f1"].get(f"/api/students/{env['s1']}/recommendations/feedback").get_json()
    entry = fb["items"][str(rid)]
    assert entry["consensus"] == "conflicting" and entry["mine"]["decision"] == "accept" and len(entry["all"]) == 2
    s = env["admin"].get("/api/feedback/summary").get_json()
    assert s["total"] == 2 and s["conflicting"] == 1 and s["validated_unused"] == 0
    assert "stored for evaluation only" in s["mode"] and s["can_apply"] is False


def test_settings_validation_and_disabled_apply(env):
    r = env["admin"].post("/api/feedback/learning/settings", {"learning_enabled": True, "min_sample_size": 3})
    assert r.status_code == 400 and r.get_json()["field"] == "min_sample_size"
    r = env["admin"].post("/api/feedback/learning/apply")
    assert r.status_code == 409 and r.get_json()["code"] == "learning_disabled"
    s = env["admin"].post("/api/feedback/learning/settings", {"learning_enabled": True, "min_sample_size": 10}).get_json()
    assert s["settings"] == {**s["settings"], "learning_enabled": True, "min_sample_size": 10}
    r = env["admin"].post("/api/feedback/learning/apply")
    assert r.status_code == 409 and r.get_json()["code"] == "not_ready"


# --------------------------------------------- full learning cycle (service level, synthetic recommendations)
def _synthetic(conn, student_id, factor_sets, recommended=1):
    """Insert a recommendation run with the given factor values; returns recommendation ids."""
    run = conn.execute("INSERT INTO recommendation_runs (student_id, weight_set_id, threshold_id) VALUES "
                       "(?, (SELECT id FROM weight_sets WHERE active = 1), (SELECT id FROM similarity_thresholds WHERE active = 1))",
                       (student_id,)).lastrowid
    ids = []
    for i, fs in enumerate(factor_sets):
        nid = conn.execute("INSERT INTO nptel_courses (title, source) VALUES (?, 'manual')", (f"Synthetic {run}-{i}",)).lastrowid
        ids.append(conn.execute("INSERT INTO recommendations (run_id, nptel_course_id, rank, recommended, score, factors_json) "
                                "VALUES (?, ?, ?, ?, 0.5, ?)", (run, nid, i + 1, recommended, json.dumps({"factors": fs}))).lastrowid)
    return ids


def test_learning_cycle_boundary_apply_and_revert(env, db_path):
    c = connect(db_path)
    fac = c.execute("SELECT id FROM users WHERE username = 'sample_faculty1'").fetchone()[0]
    admin = c.execute("SELECT id FROM users WHERE username = 'sample_admin'").fetchone()[0]
    feedback_service.update_settings(c, {"learning_enabled": True, "min_sample_size": 10}, user_id=admin)
    ids = _synthetic(c, env["s1"], [f(coverage=0.9), f(coverage=0.2)] * 5)
    for k, rid in enumerate(ids[:9]):
        feedback_service.submit(c, rid, {"decision": "accept"} if k % 2 == 0 else {"decision": "reject", "reason": "r"}, user_id=fac)
    s = feedback_service.summary(c)
    assert s["validated_unused"] == 9 and s["proposal"]["status"] == "below_minimum" and not s["can_apply"]
    before = c.execute("SELECT id, coverage FROM weight_sets WHERE active = 1").fetchone()
    with pytest.raises(ServiceError) as err:
        feedback_service.apply(c, user_id=admin)
    assert err.value.code == "not_ready"
    assert c.execute("SELECT COUNT(*) FROM weight_sets").fetchone()[0] == 1          # N-1: nothing changed

    feedback_service.submit(c, ids[9], {"decision": "reject", "reason": "r"}, user_id=fac)
    assert feedback_service.summary(c)["can_apply"] is True
    wid = feedback_service.apply(c, user_id=admin)
    new = c.execute("SELECT * FROM weight_sets WHERE id = ?", (wid,)).fetchone()
    assert new["active"] == 1 and new["source"] == "feedback" and new["parent_id"] == before["id"]
    assert new["coverage"] == pytest.approx(before["coverage"] * 1.2)
    basis = json.loads(new["feedback_basis_json"])
    assert sorted(basis["recommendation_ids"]) == sorted(ids) and basis["n"] == 10
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'weights_learned_from_feedback'").fetchone()[0] == 1

    s = feedback_service.summary(c)                                                  # used feedback is not reused
    assert s["validated_unused"] == 0 and s["already_used"] == 10 and not s["can_apply"]

    r = env["admin"].post(f"/api/config/weights/{before['id']}/activate")             # revert
    assert r.status_code == 200
    assert c.execute("SELECT id FROM weight_sets WHERE active = 1").fetchone()[0] == before["id"]
    assert env["admin"].post(f"/api/config/weights/{before['id']}/activate").status_code == 409
    assert env["admin"].post("/api/config/weights/99999/activate").status_code == 404
    c.close()
