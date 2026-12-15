"""End-to-end: the demo flow through the HTTP API, and an authorization sweep of every route."""
import re

import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, make_pdf, sign_in

SPW = "fixture-pass-123"
ROLE_USER = {"admin": "admin1", "faculty": "fac1", "student": "stu1"}


# ---------------------------------------------------------------- authorization sweep
def test_every_role_restricted_route_refuses_other_roles(app3):
    """For every /api route limited to some roles, each other role gets 403 (server-side, not just hidden UI)."""
    clients = {role: Api(sign_in(app3, user)) for role, user in ROLE_USER.items()}
    checked = 0
    for rule in app3.url_map.iter_rules():
        roles = getattr(app3.view_functions[rule.endpoint], "_roles", None)
        if not rule.rule.startswith("/api/") or not roles:
            continue
        url = re.sub(r"<[^>]+>", "1", rule.rule)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            for role, api in clients.items():
                if role in roles:
                    continue
                status = api._send(method, url, {}).status_code
                assert status == 403, (role, method, url, status)
                checked += 1
    assert checked > 100


# ---------------------------------------------------------------- demo flow
SYLLABUS_PDF = ["Course: Data Structures\nUNIT I Linear structures\nStacks, queues; linked lists.\n"
                "UNIT II Trees\nBinary search trees, heaps",
                "UNIT III Graphs\nBreadth-first search, depth-first search\n"
                "Course Outcomes\nCO1: Use linear data structures.\nCO2: Apply tree and graph algorithms."]


def test_demo_flow(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    course = c.execute("SELECT id FROM courses WHERE code = 'FX201'").fetchone()[0]
    v1 = c.execute("SELECT id FROM syllabus_versions WHERE course_id = ? AND status = 'approved'", (course,)).fetchone()[0]
    sid = c.execute("SELECT id FROM students WHERE roll_no = 'FX-0001'").fetchone()[0]
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    admin = Api(sign_in(app, "fx_admin", SPW))
    fac = Api(sign_in(app, "fx_faculty1", SPW))
    stu = Api(sign_in(app, "fx_student1", SPW))

    # 1. faculty uploads a syllabus PDF -> draft; reviews it; approves it
    r = fac.upload("/api/syllabus/upload", make_pdf(SYLLABUS_PDF), filename="ds.pdf",
                   form={"course_id": str(course), "version_label": "R2026-v1"})
    assert r.status_code == 201, r.get_json()
    draft = r.get_json()["item"]
    assert draft["status"] == "draft" and len(draft["topics"]) >= 5
    assert all(t["version_id"] != draft["id"] for t in fac.get("/api/topics/approved").get_json()["items"])
    assert fac.post("/api/alignment/run", {"version_id": draft["id"]}).status_code == 409        # drafts never feed AI
    assert fac.post(f"/api/syllabus/{draft['id']}/approve").status_code == 200
    vid = draft["id"]

    # 2. admin enters an NPTEL course with modules, a run and verification
    r = admin.post("/api/nptel/courses", {"title": "Data structures and graph algorithms", "external_id": "TEST-E2E-1"})
    assert r.status_code == 201, r.get_json()
    nid = r.get_json()["id"]
    for week, title in enumerate(["Stacks and queues", "Heaps and binary search trees", "Breadth-first and depth-first search"], 1):
        assert admin.post(f"/api/nptel/courses/{nid}/modules", {"week_no": week, "title": title}).status_code == 201
    assert admin.post(f"/api/nptel/courses/{nid}/verification", {"verified": True}).status_code == 200

    # 3. matching run (real version is matched only with NPTEL data)
    r = fac.post("/api/alignment/run", {"version_id": vid})
    assert r.status_code == 201, r.get_json()

    # 4. topic-level evidence for the student (more than on the fixture version, so this version is used)
    topics = {t["text"]: t["id"] for t in fac.get(f"/api/syllabus/{vid}").get_json()["item"]["topics"]}
    scores = {"Stacks": 3, "heaps": 4, "Breadth-first search": 2, "linked lists": 9, "queues": 8}
    for text, score in scores.items():
        r = fac.post("/api/evidence", {"student_id": sid, "topic_id": topics[text], "assessment_name": "E2E quiz",
                                       "score": score, "max_score": 10})
        assert r.status_code == 201, (text, r.get_json())
    comp = stu.get("/api/student/me/competency").get_json()
    assert comp["totals"]["gap"] >= 3

    # 5. the student generates recommendations: the real course addresses their gaps
    r = stu.post("/api/student/me/recommendations/run")
    assert r.status_code in (200, 201), r.get_json()
    recs = r.get_json()
    top = next(x for x in recs["recommended"] if x["nptel_course_id"] == nid)
    assert 0 <= top["score"] <= 1 and top["confidence_level"] in ("low", "medium", "high")
    assert "not probabilities" in recs["run"]["score_note"]

    # 6. explanation from stored values, and an explanation rating
    x = stu.get(f"/api/recommendations/{top['id']}/explanation").get_json()
    assert x["explanation"]["sentences"] and x["confidence"]["note"] and x["can_rate"] is True
    assert stu.put(f"/api/recommendations/{top['id']}/explanation-rating", {"rating": 4}).status_code == 201

    # 7. learning path and Minor Degree (VTU's published rules, applied automatically)
    path = stu.post("/api/student/me/path/build").get_json()["path"]
    assert path["status"] in ("feasible", "feasible_with_unknowns", "infeasible")
    hon = stu.get("/api/student/me/minor-degree").get_json()
    assert hon["rule_set"]["name"] == "VTU Minor Degree eligibility (automatic)" and hon["provisional"] is False
    assert {r["criterion"] for r in hon["rules"]} == {"current_semester", "cgpa", "backlogs"}

    # 8. faculty feedback; with the default settings it is stored for evaluation only
    assert fac.put(f"/api/recommendations/{top['id']}/feedback", {"decision": "accept"}).status_code == 201
    s = admin.get("/api/feedback/summary").get_json()
    assert s["total"] == 1 and s["can_apply"] is False and "stored for evaluation only" in s["mode"]

    # 9. curriculum comparison between the fixture version and the new one (read-only)
    d = fac.get(f"/api/curriculum/compare?a={v1}&b={vid}").get_json()
    assert d["summary"]["topics_b"] == len(topics) and d["summary"]["added"] >= 1

    # 10. dashboards and the evaluation report reflect the stored data
    sd = stu.get("/api/dashboard/student").get_json()
    assert sd["recommendations"]["recommended"] >= 1
    assert fac.get("/api/dashboard/faculty").status_code == 200
    ad = admin.get("/api/dashboard/admin").get_json()
    assert ad["nptel"]["courses"] >= 4
    ev = admin.get("/api/evaluation/report").get_json()
    assert ev["explanations"]["ratings"] == 1 and ev["ranking"]["judged_items"] == 1
    assert ev["ranking"]["precision_at_k"] is None                       # 1 judged item < minimum: withheld

    # 11. every step was logged
    c = connect(db_path)
    actions = {r[0] for r in c.execute("SELECT DISTINCT action FROM activity_log")}
    c.close()
    for a in ("syllabus_uploaded", "syllabus_approved", "alignment_run", "recommendations_generated",
              "explanation_rated", "recommendation_feedback"):
        assert a in actions, a


# ---------------------------------------------------------------- security: CSV export
def test_csv_export_neutralises_formulas(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    course = c.execute("SELECT id FROM courses WHERE code = 'FX201'").fetchone()[0]
    c.close()
    fac = Api(sign_in(make_app(db_path), "fx_faculty1", SPW))
    r = fac.post("/api/syllabus/manual", {"course_id": course, "version_label": "csv-check"})
    assert r.status_code == 201, r.get_json()
    vid = r.get_json()["id"]
    evil = ["=HYPERLINK(\"http://x\")", "+1+2", "@SUM(A1)", "-3", "Plain topic"]
    r = fac.put(f"/api/syllabus/{vid}/content", {"topics": [{"unit_no": 1, "text": t} for t in evil], "outcomes": []})
    assert r.status_code == 200, r.get_json()
    res = fac.c.get(f"/api/evidence/topics?version_id={vid}&format=csv")
    assert res.status_code == 200 and "csv-check" in res.headers["Content-Disposition"]
    body = res.data.decode("utf-8-sig")
    for t in evil[:4]:
        assert "'" + t.replace('"', '""') in body, t
    assert ",Plain topic," in body
