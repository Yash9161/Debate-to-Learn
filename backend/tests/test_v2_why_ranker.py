"""v2 "why this course" (six reasons, contributions, 2-hop paths) and the learned LightGBM ranker. Fixture world."""
import pytest

from backend.ai import ranker
from backend.ai.features import FEATURES
from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"
pytest.importorskip("lightgbm")


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"), "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "s3": q("SELECT id FROM students WHERE roll_no = 'FX-0003'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db_path": db_path, "app": app,
         "f1": Api(sign_in(app, "fx_faculty1", SPW)), "f2": Api(sign_in(app, "fx_faculty2", SPW)),
         "admin": Api(sign_in(app, "fx_admin", SPW)), "anon": Api(app.test_client())}
    for i in (1, 2, 3):
        e[f"stu{i}"] = Api(sign_in(app, f"fx_student{i}", SPW))
    assert e["f1"].post(f"/api/courses/{ids['c201']}/auto-match", {}).status_code == 201
    return e


def _rec(env, sid):
    c = connect(env["db_path"])
    rid = c.execute("SELECT id FROM recommendations_v2 WHERE student_id = ? AND status NOT IN ('superseded') "
                    "ORDER BY round DESC", (sid,)).fetchone()[0]
    c.close()
    return rid


def _run_publish(env, sids=None):
    body = {"student_ids": sids} if sids else {}
    out = env["f1"].post(f"/api/v2/courses/{env['c201']}/run", body)
    assert out.status_code == 201, out.get_json()
    assert env["f1"].post(f"/api/v2/courses/{env['c201']}/publish", {"all": True}).status_code == 200
    return out.get_json()


def _set(env, key, value):
    c = connect(env["db_path"])
    c.execute("UPDATE config_settings SET value_json = ? WHERE key = ?", (str(value), key))
    c.commit()
    c.close()


def _decide_all(env):
    """Each student turns down the first course and accepts the second: 6 real decisions in 3 groups."""
    _run_publish(env)
    for i in (1, 2, 3):
        rid = _rec(env, env[f"s{i}"])
        assert env[f"stu{i}"].post(f"/api/v2/student/me/recommendations/{rid}/request-change",
                                   {"reason": "Not this one"}).status_code == 200
    _run_publish(env)
    for i in (1, 2, 3):
        rid = _rec(env, env[f"s{i}"])
        assert env[f"stu{i}"].post(f"/api/v2/student/me/recommendations/{rid}/accept", {}).status_code == 200


# ---------------------------------------------------------------- pure
def test_ranker_learns_a_preference_and_explains_it():
    samples = []
    for g in range(8):
        samples.append({"group": g, "label": 1, "features": {k: 0.2 for k in FEATURES} | {"gap_coverage": 0.9}})
        samples.append({"group": g, "label": 0, "features": {k: 0.2 for k in FEATURES} | {"gap_coverage": 0.1, "video_match": None}})
    text, info = ranker.train(samples)
    b = ranker.load(text)
    scores = ranker.predict(b, [s["features"] for s in samples])
    assert ranker.pairwise_accuracy(samples, scores) == 1.0 and "lambdarank" in info["algorithm"]
    c = ranker.contributions(b, samples[0]["features"])
    assert set(c) == set(FEATURES) and c["gap_coverage"] > 0
    assert ranker.margin(1.0, None) == 0.5 and ranker.margin(1.0, 1.0) == 0 and 0 < ranker.margin(2.0, 1.0) < 1


def test_pairwise_accuracy_without_pairs():
    assert ranker.pairwise_accuracy([{"group": 1, "label": 1}], [0.3]) is None


# ---------------------------------------------------------------- why this course
def test_why_fixed_weights(env):
    _run_publish(env)
    rid = _rec(env, env["s1"])
    r = env["stu1"].get(f"/api/v2/recommendations/{rid}/why")
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    assert d["method"] == "fixed_weights" and [a["key"] for a in d["axes"]] == list(FEATURES)
    present = [a for a in d["axes"] if a["value"] is not None]
    # contributions are the points each reason added; they add up to the fit score
    assert sum(a["contribution"] for a in present) == pytest.approx(d["score"] * 100, abs=0.5)
    video = next(a for a in d["axes"] if a["key"] == "video_match")
    assert video["value"] is None and video["contribution"] is None and "not used" in video["sentence"]
    gap = next(a for a in d["axes"] if a["key"] == "gap_coverage")
    assert "weak topics" in gap["sentence"]
    assert d["paths"] and d["paths"][0][0]["label"] == "You" and d["paths"][0][2]["label"].startswith("Week")
    assert len(d["paths"]) <= 3 and all(len(p) == 3 for p in d["paths"])        # at most 2 hops


def test_why_access(env):
    _run_publish(env)
    rid = _rec(env, env["s1"])
    assert env["f1"].get(f"/api/v2/recommendations/{rid}/why").status_code == 200
    assert env["admin"].get(f"/api/v2/recommendations/{rid}/why").status_code == 200
    assert env["f2"].get(f"/api/v2/recommendations/{rid}/why").status_code == 403
    assert env["stu2"].get(f"/api/v2/recommendations/{rid}/why").status_code == 404
    assert env["anon"].get(f"/api/v2/recommendations/{rid}/why").status_code == 401
    assert env["admin"].get("/api/v2/recommendations/999999/why").status_code == 404


# ---------------------------------------------------------------- learned ranker
def test_status_says_fixed_weights_until_enough_decisions(env):
    d = env["f1"].get("/api/v2/ranker").get_json()
    assert d["method"] == "fixed_weights" and d["decisions"] == 0 and d["needed"] == 30 and not d["ready"]
    assert "learning starts after 30" in d["message"]
    r = env["admin"].post("/api/v2/ranker/train", {})
    assert r.status_code == 409 and "learning starts after 30" in r.get_json()["error"]


def test_only_real_student_decisions_count(env):
    _run_publish(env)
    c = connect(env["db_path"])        # a status set directly in the database has no student event: not a decision
    c.execute("UPDATE recommendations_v2 SET status = 'change_requested' WHERE student_id = ?", (env["s2"],))
    c.commit()
    c.close()
    rid = _rec(env, env["s1"])
    env["stu1"].post(f"/api/v2/student/me/recommendations/{rid}/accept", {})
    d = env["admin"].get("/api/v2/ranker").get_json()
    assert d["decisions"] == 1 and d["accepted"] == 1 and d["changed"] == 0


def test_train_then_run_uses_learned_ranking_and_shap(env):
    _decide_all(env)
    d = env["admin"].get("/api/v2/ranker").get_json()
    assert (d["decisions"], d["accepted"], d["changed"], d["groups"]) == (6, 3, 3, 3) and not d["ready"]
    _set(env, "v2.ranker.min_decisions", 6)
    _set(env, "v2.ranker.min_groups", 3)
    assert env["f1"].post("/api/v2/ranker/train", {}).status_code == 403
    r = env["admin"].post("/api/v2/ranker/train", {})
    assert r.status_code == 201, r.get_json()
    st = r.get_json()
    assert st["method"] == "learned" and st["active"]["n_decisions"] == 6
    assert "pairwise_accuracy_training" in st["active"]["metrics"] and "not proof" in st["active"]["metrics"]["note"]
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'v2_ranker_trained'").fetchone()[0] == 1
    # a new student round (s1 asks for a change again) is ranked by the model and explained with SHAP
    c.execute("UPDATE recommendations_v2 SET status = 'superseded', unlocked_by = (SELECT id FROM users WHERE username = 'fx_admin') "
              "WHERE student_id = ? AND status = 'accepted'", (env["s1"],))
    c.commit()
    c.close()
    out = env["f1"].post(f"/api/v2/courses/{env['c201']}/run", {"student_ids": [env["s1"]]}).get_json()
    assert out["ranked_by"] == "learned"
    rid = _rec(env, env["s1"])
    w = env["f1"].get(f"/api/v2/recommendations/{rid}/why").get_json()
    assert w["method"] == "learned" and w["contribution_unit"] == "shap"
    assert all(isinstance(a["contribution"], float) for a in w["axes"])
    # switching it off returns to fixed weights
    assert env["admin"].post("/api/v2/ranker/retire", {}).get_json()["method"] == "fixed_weights"


def test_ranker_roles(env):
    assert env["stu1"].get("/api/v2/ranker").status_code == 403
    assert env["anon"].get("/api/v2/ranker").status_code == 401
    assert env["stu1"].post("/api/v2/ranker/train", {}).status_code == 403
    assert env["f1"].post("/api/v2/ranker/retire", {}).status_code == 403
    assert env["admin"].post("/api/v2/ranker/retire", {}).status_code == 200      # nothing active: no-op
