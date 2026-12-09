import json
import math

import pytest

from backend.database.db import connect
from backend.services import evaluation_service, feedback_service
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in
from backend.tests.test_feedback import _synthetic, f

SPW = "seed-pass-123"


@pytest.fixture
def env(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'SMP-0001'"),
           "s2": q("SELECT id FROM students WHERE roll_no = 'SMP-0002'"),
           "f1_id": q("SELECT id FROM users WHERE username = 'sample_faculty1'"),
           "f2_id": q("SELECT id FROM users WHERE username = 'sample_faculty2'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "f1": Api(sign_in(app, "sample_faculty1", SPW)), "admin": Api(sign_in(app, "sample_admin", SPW)),
         "stu1": Api(sign_in(app, "sample_student1", SPW)), "stu2": Api(sign_in(app, "sample_student2", SPW))}
    assert e["f1"].post("/api/alignment/run", {"version_id": e["v201"]}).status_code == 201
    e["rec"] = e["f1"].post(f"/api/students/{e['s1']}/recommendations/run").get_json()["recommended"][0]
    return e


def test_report_with_no_judgements_withholds_everything(env):
    r = env["admin"].get("/api/evaluation/report")
    assert r.status_code == 200
    d = r.get_json()
    assert d["ranking"]["judged_items"] == 0 and d["ranking"]["precision_at_k"] is None and d["ranking"]["ndcg_at_k"] is None
    assert d["explanations"]["ratings"] == 0 and d["explanations"]["mean"] is None
    assert d["agreement"]["system_vs_faculty"]["acceptance_rate"] is None
    assert d["agreement"]["faculty_feedback_kappa"]["kappa"] is None
    assert d["sample_data_present"] is True and "None of these numbers is a probability" in d["note"]
    assert env["f1"].get("/api/evaluation/report").status_code == 200
    assert env["stu1"].get("/api/evaluation/report").status_code == 403


def test_explanation_rating_flow_and_access(env, db_path):
    rid = env["rec"]["id"]
    url = f"/api/recommendations/{rid}/explanation-rating"
    assert env["stu1"].put(url, {"rating": 4}).status_code == 201
    assert env["stu1"].put(url, {"rating": 5, "comment": "Clear"}).status_code == 200
    for bad in ({"rating": 0}, {"rating": 6}, {"rating": "x"}, {}, {"rating": 3, "other": 1}):
        assert env["stu1"].put(url, bad).status_code == 400, bad
    assert env["stu2"].put(url, {"rating": 1}).status_code == 403            # not their recommendation
    assert env["admin"].put(url, {"rating": 1}).status_code == 403
    assert env["f1"].put(url, {"rating": 3}).status_code == 201
    assert env["stu1"].put("/api/recommendations/999999/explanation-rating", {"rating": 3}).status_code == 404
    x = env["stu1"].get(f"/api/recommendations/{rid}/explanation").get_json()
    assert x["my_rating"] == {"rating": 5, "comment": "Clear"} and x["can_rate"] is True
    assert env["admin"].get(f"/api/recommendations/{rid}/explanation").get_json()["can_rate"] is False
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM explanation_ratings").fetchone()[0] == 2
    c.close()
    d = env["admin"].get("/api/evaluation/report").get_json()["explanations"]
    assert d["ratings"] == 2 and d["distribution"] == {"1": 0, "2": 0, "3": 1, "4": 0, "5": 1}
    assert d["mean"] is None and d["sufficient"] is False                    # 2 < minimum 10


def test_report_values_match_hand_computation(env, db_path):
    c = connect(db_path)
    c.execute("UPDATE config_settings SET value_json = '2' WHERE key = 'evaluation.min_samples_for_report'")
    c.execute("UPDATE config_settings SET value_json = '3' WHERE key = 'recommendation.top_k'")
    # run A: ranks 1..3 judged accept, reject, accept -> gains 2, 0, 2
    a = _synthetic(c, env["s1"], [f(), f(), f()])
    # run B: rank 1 rejected by both faculty, rank 2 accepted by f1 and rejected by f2 (conflict), rank 3 unjudged
    b = _synthetic(c, env["s2"], [f(), f(), f()])
    fac1, fac2 = env["f1_id"], env["f2_id"]
    for rid, dec in zip(a, ("accept", "reject", "accept")):
        feedback_service.submit(c, rid, {"decision": dec, "reason": "r"}, user_id=fac1)
    feedback_service.submit(c, b[0], {"decision": "reject", "reason": "r"}, user_id=fac1)
    feedback_service.submit(c, b[0], {"decision": "reject", "reason": "r"}, user_id=fac2)
    feedback_service.submit(c, b[1], {"decision": "accept"}, user_id=fac1)
    feedback_service.submit(c, b[1], {"decision": "reject", "reason": "r"}, user_id=fac2)
    d = evaluation_service.report(c)
    c.close()
    rk = d["ranking"]
    assert rk["k"] == 3 and rk["runs"] == 2 and rk["judged_items"] == 5 and rk["unjudged_items"] == 1
    # run A: P@3 = 2/3; NDCG = (2 + 0 + 2/log2 4) / (2 + 2/log2 3)
    ndcg_a = (2 + 2 / 2) / (2 + 2 / math.log2(3))
    # run B gains [0, 1]: P@3 = 1/2 (grade 1 counts as relevant); NDCG = (1/log2 3) / 1
    ndcg_b = 1 / math.log2(3)
    assert rk["precision_at_k"] == pytest.approx((2 / 3 + 1 / 2) / 2, abs=1e-4)
    assert rk["ndcg_at_k"] == pytest.approx((ndcg_a + ndcg_b) / 2, abs=1e-3) and rk["runs_with_ndcg"] == 2
    ag = d["agreement"]
    assert ag["system_vs_faculty"] == {**ag["system_vs_faculty"], "judged": 4, "accepted": 2, "rejected_or_corrected": 2,
                                       "conflicting": 1, "acceptance_rate": 0.5}
    # two items with two raters: (reject, reject) agree, (accept, reject) disagree -> p_o = 0.5;
    # pooled marginals: not_accept 3/4, accept 1/4 -> p_e = 0.625 -> kappa = (0.5 - 0.625) / 0.375
    k = ag["faculty_feedback_kappa"]
    assert k["rater_pairs"] == 2 and k["observed"] == 0.5 and k["kappa"] == pytest.approx(-1 / 3, abs=1e-4)


def test_path_feasibility_counts(env, db_path):
    c = connect(db_path)
    ins = "INSERT INTO learning_paths (student_id, status, steps_json, issues_json) VALUES (?, ?, '[]', ?)"
    c.execute(ins, (env["s1"], "infeasible", "[]"))                       # older path of s1: ignored
    c.execute(ins, (env["s1"], "feasible", "[]"))
    c.execute(ins, (env["s2"], "feasible_with_unknowns", json.dumps([{"code": "date_unknown", "severity": "warning"}] * 2)))
    sid3 = c.execute("SELECT id FROM students WHERE roll_no = 'SMP-0003'").fetchone()[0]
    c.execute(ins, (sid3, "empty", "[]"))
    d = evaluation_service.report(c)["paths"]
    c.close()
    assert d["students_with_paths"] == 3 and d["non_empty"] == 2
    assert d["feasible_share"] == 0.5 and d["feasible_or_unknown_share"] == 1.0 and d["infeasible_share"] == 0.0
    assert d["issues"] == {"date_unknown": 1}                              # counted once per student


def test_report_on_empty_database(app3, admin):
    d = admin.get("/api/evaluation/report").get_json()
    assert d["ranking"]["runs"] == 0 and d["paths"]["non_empty"] == 0 and d["paths"]["feasible_share"] is None
    assert d["alignment"]["labelled_pairs"] == 0 and d["sample_data_present"] is False
