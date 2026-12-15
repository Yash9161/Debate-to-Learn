"""Evaluation report after the v1 engine was retired: matching (alignment) metrics and label agreement only."""
import pytest

from backend.database.db import connect
from backend.services import evaluation_service
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"f1_id": q("SELECT id FROM users WHERE username = 'fx_faculty1'"),
           "f2_id": q("SELECT id FROM users WHERE username = 'fx_faculty2'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    return {**ids, "f1": Api(sign_in(app, "fx_faculty1", SPW)), "admin": Api(sign_in(app, "fx_admin", SPW)),
            "stu1": Api(sign_in(app, "fx_student1", SPW)), "anon": Api(app.test_client())}


def test_report_with_no_labels_withholds_everything(env):
    r = env["admin"].get("/api/evaluation/report")
    assert r.status_code == 200
    d = r.get_json()
    assert set(d) == {"alignment", "paths", "agreement", "min_samples", "generated_at", "note"}   # v1 sections are gone
    assert d["alignment"]["labelled_pairs"] == 0 and d["paths"]["students_with_paths"] == 0
    assert d["paths"]["feasible_share"] is None
    assert d["agreement"]["alignment_label_kappa"]["kappa"] is None
    assert "None of these numbers is a probability" in d["note"]


def test_report_roles(env):
    assert env["f1"].get("/api/evaluation/report").status_code == 200
    assert env["stu1"].get("/api/evaluation/report").status_code == 403
    assert env["anon"].get("/api/evaluation/report").status_code == 401


def test_v1_explanation_rating_endpoint_is_gone(env):
    assert env["stu1"].put("/api/recommendations/1/explanation-rating", {"rating": 5}).status_code in (404, 405)


def test_label_kappa_matches_hand_computation(env, db_path):
    c = connect(db_path)
    c.execute("UPDATE config_settings SET value_json = '2' WHERE key = 'evaluation.min_samples_for_report'")
    topics = [r[0] for r in c.execute("SELECT id FROM topics ORDER BY id LIMIT 2")]
    ins = "INSERT INTO alignment_labels (topic_id, target_type, target_id, label, labelled_by) VALUES (?, 'nptel_course', 1, ?, ?)"
    # item 1: (match, match) agree; item 2: (match, no_match) disagree -> p_o = 0.5
    c.execute(ins, (topics[0], "match", env["f1_id"]))
    c.execute(ins, (topics[0], "match", env["f2_id"]))
    c.execute(ins, (topics[1], "match", env["f1_id"]))
    c.execute(ins, (topics[1], "no_match", env["f2_id"]))
    c.commit()
    d = evaluation_service.report(c)
    c.close()
    # pooled marginals: match 3/4, no_match 1/4 -> p_e = 0.625 -> kappa = (0.5 - 0.625) / 0.375
    k = d["agreement"]["alignment_label_kappa"]
    assert k["rater_pairs"] == 2 and k["observed"] == 0.5 and k["kappa"] == pytest.approx(-1 / 3, abs=1e-4)
    assert d["alignment"]["labelled_pairs"] == 2


def test_report_on_empty_database(app3, admin):
    d = admin.get("/api/evaluation/report").get_json()
    assert d["alignment"]["labelled_pairs"] == 0 and d["agreement"]["alignment_label_kappa"]["rater_pairs"] == 0


def test_path_feasibility_counts_published_students(env, db_path):
    c = connect(db_path)
    course = c.execute("SELECT id FROM courses WHERE code = 'FX201'").fetchone()[0]
    c.close()
    assert env["f1"].post(f"/api/courses/{course}/auto-match", {}).status_code == 201
    assert env["f1"].post(f"/api/v2/courses/{course}/run", {}).status_code == 201
    assert env["f1"].post(f"/api/v2/courses/{course}/publish", {"all": True}).status_code == 200
    c = connect(db_path)
    published = c.execute("SELECT COUNT(DISTINCT student_id) FROM recommendations_v2 WHERE status = 'published'").fetchone()[0]
    c.close()
    p = env["admin"].get("/api/evaluation/report").get_json()["paths"]
    assert p["students_with_paths"] == published >= 1 and p["non_empty"] == published
    assert sum(p["by_status"].values()) == published
    # the fixture's courses have no run dates: every path is feasible only "with unknowns", never assumed feasible
    assert p["feasible_share"] == 0 and p["by_status"].get("feasible_with_unknowns", 0) + p["by_status"].get("infeasible", 0) == published
