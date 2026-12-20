"""v2 "why this course" (six reasons, contributions, 2-hop paths); the LightGBM ranker is retired. Fixture world."""
import pytest

from backend.ai.features import FEATURES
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


# ---------------------------------------------------------------- the retired learned ranker
def test_ranker_endpoints_are_gone(env):
    for who in ("admin", "f1", "stu1", "anon"):
        assert env[who].get("/api/v2/ranker").status_code == 404
    assert env["admin"].post("/api/v2/ranker/train", {}).status_code in (404, 405)
    assert env["admin"].post("/api/v2/ranker/retire", {}).status_code in (404, 405)


def test_run_uses_fixed_weights(env):
    out = _run_publish(env)
    assert out["ranked_by"] == "fixed_weights"


def test_old_learned_rows_show_the_fixed_weight_breakdown(env):
    """A recommendation ranked by the retired LightGBM model still opens: the fixed-weight breakdown is shown."""
    _run_publish(env)
    rid = _rec(env, env["s1"])
    c = connect(env["db_path"])
    c.execute("UPDATE recommendations_v2 SET evidence_json = json_set(evidence_json, '$.ranked_by', "
              "json('{\"method\": \"learned\", \"model_id\": 1}')) WHERE id = ?", (rid,))
    c.commit()
    c.close()
    d = env["stu1"].get(f"/api/v2/recommendations/{rid}/why").get_json()
    assert d["method"] == "fixed_weights" and d["contribution_unit"] == "points" and "retired" in d["note"]
    present = [a for a in d["axes"] if a["value"] is not None]
    assert sum(a["contribution"] for a in present) == pytest.approx(d["score"] * 100, abs=0.5)
