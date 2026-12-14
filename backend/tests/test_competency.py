import pytest

from backend.ai.competency import topic_mastery
from backend.database.db import connect
from backend.tests.conftest import Api, make_app, sign_in

SPW = "fixture-pass-123"


# ---------------------------------------------------------------- pure
def rec(score, mx):
    return {"score": score, "max_score": mx}


def test_no_evidence_is_insufficient_not_zero():
    m = topic_mastery([], min_assessments=1, threshold=0.6)
    assert m == {"status": "insufficient_evidence", "mastery": None, "n": 0, "reason": "No topic-level assessments recorded."}


def test_min_assessments():
    m = topic_mastery([rec(9, 10)], min_assessments=2, threshold=0.6)
    assert m["status"] == "insufficient_evidence" and m["mastery"] is None and "at least 2" in m["reason"]


@pytest.mark.parametrize("records, mastery, status", [
    ([rec(9, 10)], 0.9, "met"),
    ([rec(6, 10)], 0.6, "met"),           # threshold is inclusive for "met"
    ([rec(5.9, 10)], 0.59, "gap"),
    ([rec(4, 10), rec(18, 20)], 0.7333, "met"),   # (4+18)/(10+20): weighted by max marks
    ([rec(0, 5), rec(2, 5)], 0.2, "gap"),
])
def test_mastery_values(records, mastery, status):
    m = topic_mastery(records, min_assessments=1, threshold=0.6)
    assert m["mastery"] == pytest.approx(mastery, abs=1e-4) and m["status"] == status and m["n"] == len(records)


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {
        "v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
        "v301": q("SELECT id FROM syllabus_versions WHERE status = 'draft'"),
        "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"),
        "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
        "c201": q("SELECT id FROM courses WHERE code = 'FX201'"),
        "c101": q("SELECT id FROM courses WHERE code = 'FX101'"),
    }
    ids["topics"] = [r[0] for r in c.execute("SELECT id FROM topics WHERE version_id = ? ORDER BY order_no", (ids["v201"],))]
    ids["draft_topic"] = q("SELECT id FROM topics WHERE version_id = ?", ids["v301"])
    c.close()
    app = make_app(db_path)
    return {**ids, "db": db_path, "app": app,
            "f1": Api(sign_in(app, "fx_faculty1", SPW)),   # teaches FX201
            "f2": Api(sign_in(app, "fx_faculty2", SPW)),   # teaches FX301
            "admin": Api(sign_in(app, "fx_admin", SPW)),
            "stu1": Api(sign_in(app, "fx_student1", SPW)),
            "stu2": Api(sign_in(app, "fx_student2", SPW))}


def course(data, code):
    return next(c for c in data["courses"] if c["course_code"] == code)


def test_student_with_grades_only_has_insufficient_evidence(env):
    d = env["stu2"].get("/api/student/me/competency").get_json()
    smp201 = course(d, "FX201")
    assert smp201["counts"]["topics"] == 7 and smp201["counts"]["insufficient"] == 7
    assert all(t["mastery"] is None and t["status"] == "insufficient_evidence" for t in smp201["topics"])
    assert d["gaps"] == [] and d["evidence_coverage"] == 0
    smp101 = course(d, "FX101")
    assert smp101["version"] is None and "No approved syllabus" in smp101["note"]
    assert "not a probability" in d["note"] and "CGPA" in d["note"]


def test_fixture_student_mastery_and_gaps(env):
    d = env["stu1"].get("/api/student/me/competency").get_json()
    topics = {t["text"]: t for t in course(d, "FX201")["topics"]}
    # fixture: 9/10, 4/10, 7/10, 3/10 on the first four topics
    assert topics["Arrays and linked lists"]["mastery"] == 0.9 and topics["Arrays and linked lists"]["status"] == "met"
    assert topics["Stacks and queues"]["status"] == "gap"
    assert topics["Heaps and priority queues"]["mastery"] == 0.3
    assert d["totals"] == {"topics": 7, "met": 2, "gap": 2, "insufficient": 3}
    assert [g["text"] for g in d["gaps"]] == ["Heaps and priority queues", "Stacks and queues"]  # lowest first


def test_record_evidence_rules(env):
    f1, t0 = env["f1"], env["topics"][0]
    body = {"student_id": env["s2"], "topic_id": t0, "assessment_name": "Quiz A", "score": 7, "max_score": 10}
    res = f1.post("/api/evidence", body)
    assert res.status_code == 201 and res.get_json()["records"] == 1
    assert f1.post("/api/evidence", body).status_code == 400                       # same assessment twice
    for patch, field in [({"score": 11}, "score"), ({"max_score": 0}, "max_score"), ({"score": -1}, "score"),
                         ({"topic_id": env["draft_topic"]}, "topic_id"), ({"topic_id": 99999}, "topic_id"),
                         ({"assessment_name": ""}, "assessment_name"), ({"assessed_on": "2026-13-01"}, "assessed_on")]:
        r = f1.post("/api/evidence", {**body, "assessment_name": "Other", **patch})
        assert r.status_code == 400 and r.get_json()["field"] == field, (patch, r.get_json())
    assert env["f2"].post("/api/evidence", {**body, "assessment_name": "X"}).status_code == 403   # not their course
    assert env["stu1"].post("/api/evidence", {**body, "assessment_name": "X"}).status_code == 403
    assert env["admin"].post("/api/evidence", {**body, "assessment_name": "By admin"}).status_code == 201
    d = f1.get(f"/api/students/{env['s2']}/competency").get_json()
    t = course(d, "FX201")["topics"][0]
    assert t["n"] == 2 and t["mastery"] == pytest.approx((7 + 7) / 20)


def test_student_must_be_enrolled(env, db_path):
    c = connect(db_path)
    c.execute("DELETE FROM enrolments WHERE student_id = ? AND course_id = ?", (env["s2"], env["c201"]))
    c.close()
    r = env["f1"].post("/api/evidence", {"student_id": env["s2"], "topic_id": env["topics"][0],
                                         "assessment_name": "Q", "score": 1, "max_score": 2})
    assert r.status_code == 400 and "not enrolled" in r.get_json()["error"]


def test_evidence_via_course_outcome(env):
    # CO2 is linked to topics 3, 4 and 5 in the fixture syllabus
    r = env["f1"].post("/api/evidence", {"student_id": env["s2"], "version_id": env["v201"], "outcome_code": "co2",
                                         "assessment_name": "Mid-term CO2", "score": 12, "max_score": 20})
    assert r.status_code == 201 and r.get_json()["records"] == 3
    d = env["f1"].get(f"/api/students/{env['s2']}/competency").get_json()
    via = [t for t in course(d, "FX201")["topics"] if t["evidence"]]
    assert len(via) == 3 and all(t["evidence"][0]["outcome_code"] == "CO2" and t["mastery"] == 0.6 for t in via)
    bad = env["f1"].post("/api/evidence", {"student_id": env["s2"], "version_id": env["v201"], "outcome_code": "CO9",
                                           "assessment_name": "X", "score": 1, "max_score": 2})
    assert bad.status_code == 400 and bad.get_json()["field"] == "outcome_code"
    both = env["f1"].post("/api/evidence", {"student_id": env["s2"], "version_id": env["v201"], "outcome_code": "CO1",
                                            "topic_id": env["topics"][0], "assessment_name": "X", "score": 1, "max_score": 2})
    assert both.status_code == 400


def test_delete_evidence(env):
    ids = env["f1"].post("/api/evidence", {"student_id": env["s2"], "topic_id": env["topics"][1],
                                           "assessment_name": "Del", "score": 1, "max_score": 2}).get_json()["ids"]
    assert env["f2"].delete(f"/api/evidence/{ids[0]}").status_code == 403
    assert env["f1"].delete(f"/api/evidence/{ids[0]}").status_code == 200
    assert env["f1"].delete(f"/api/evidence/{ids[0]}").status_code == 404


def test_course_summary(env):
    d = env["f1"].get(f"/api/competency/courses/{env['c201']}").get_json()
    assert d["version"]["id"] == env["v201"] and len(d["students"]) == 3
    t0 = d["topics"][0]
    assert (t0["met"], t0["gap"], t0["insufficient"]) == (1, 0, 2) and t0["mean_mastery"] == 0.9
    assert env["f2"].get(f"/api/competency/courses/{env['c201']}").status_code == 403
    assert env["stu1"].get(f"/api/competency/courses/{env['c201']}").status_code == 403
    none = env["admin"].get(f"/api/competency/courses/{env['c101']}").get_json()
    assert none["version"] is None and "no approved syllabus" in none["message"]


def test_access_rules(env):
    assert env["stu1"].get(f"/api/students/{env['s2']}/competency").status_code == 403
    assert env["f1"].get(f"/api/students/{env['s1']}/competency").status_code == 200   # s1 takes FX201
    assert env["f2"].get(f"/api/students/{env['s1']}/competency").status_code == 403   # nobody takes FX301
    assert env["admin"].get("/api/students/9999/competency").status_code == 404


def test_evidence_import(env):
    f1 = env["f1"]
    ref = f1.get(f"/api/evidence/topics?version_id={env['v201']}").get_json()["items"]
    tid = ref[5]["topic_id"]
    data = ("roll_no,course_code,version_label,topic_id,co_code,assessment_name,score,max_score,assessed_on\n"
            f"FX-0002,FX201,FIXTURE-R2025-v1,{tid},,Lab 1,8,10,2026-03-01\n"
            "FX-0003,FX201,FIXTURE-R2025-v1,,CO1,Quiz CO1,5,10,\n"
            "FX-0002,FX201,FIXTURE-R2025-v1,999999,,Lab 2,8,10,\n"
            "FX-9999,FX201,FIXTURE-R2025-v1,{0},,Lab 1,8,10,\n".format(tid) +
            f"FX-0002,FX201,FIXTURE-R2025-v1,{tid},,Lab 3,12,10,\n"
            "FX-0002,FX201,NO-SUCH,1,,Lab 4,1,2,\n").encode()
    pre = f1.upload("/api/evidence/import?mode=preview", data).get_json()
    cols = {e["row"]: e["column"] for e in pre["errors"]}
    assert cols == {4: "topic_id", 5: "roll_no", 6: "score", 7: "version_label"}, pre["errors"]
    ok = b"\n".join(data.split(b"\n")[:3]) + b"\n"
    res = f1.upload("/api/evidence/import?mode=commit", ok).get_json()
    assert res["created"] == 2
    d = f1.get(f"/api/students/{env['s2']}/competency").get_json()
    assert next(t for t in course(d, "FX201")["topics"] if t["topic_id"] == tid)["mastery"] == 0.8
    # faculty who does not teach the course cannot import for it
    bad = env["f2"].upload("/api/evidence/import?mode=preview", ok).get_json()
    assert bad["error_count"] == 2 and "Only faculty assigned" in bad["errors"][0]["message"]
    csv_ref = f1.c.get(f"/api/evidence/topics?version_id={env['v201']}&format=csv")
    assert csv_ref.status_code == 200 and b"topic_id" in csv_ref.data
    assert f1.c.get("/api/evidence/template?format=csv").data.decode("utf-8-sig").startswith("roll_no,course_code")
    assert env["stu1"].upload("/api/evidence/import?mode=preview", ok).status_code == 403


def test_course_summary_prefers_version_with_evidence(env):
    # A newer approved copy without evidence must not hide the version that has the scores.
    new = env["f1"].post(f"/api/syllabus/{env['v201']}/revise", {"version_label": "copy"}).get_json()["id"]
    assert env["f1"].post(f"/api/syllabus/{new}/approve").status_code == 200
    d = env["f1"].get(f"/api/competency/courses/{env['c201']}").get_json()
    assert d["version"]["id"] == env["v201"] and [v["id"] for v in d["versions"]] == [env["v201"], new]
    d2 = env["f1"].get(f"/api/competency/courses/{env['c201']}?version_id={new}").get_json()
    assert d2["version"]["id"] == new and all(t["met"] == 0 and t["gap"] == 0 for t in d2["topics"])
    assert env["f1"].get(f"/api/competency/courses/{env['c201']}?version_id={env['v301']}").status_code == 400
