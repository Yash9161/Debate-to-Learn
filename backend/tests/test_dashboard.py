import re
from datetime import date, timedelta

import pytest

from backend.config import PROJECT_ROOT
from backend.database.db import connect
from backend.services import competency_service
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    v201 = c.execute("SELECT id FROM syllabus_versions WHERE status = 'approved'").fetchone()[0]
    s1 = c.execute("SELECT id FROM students WHERE roll_no = 'FX-0001'").fetchone()[0]
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    return {"db": db_path, "v201": v201, "s1": s1, "f1": Api(sign_in(app, "fx_faculty1", SPW)),
            "admin": Api(sign_in(app, "fx_admin", SPW)), "stu1": Api(sign_in(app, "fx_student1", SPW))}


def q(db, sql, *a):
    c = connect(db)
    v = c.execute(sql, a).fetchone()[0]
    c.close()
    return v


def test_student_dashboard_matches_detail_services(env):
    d = env["stu1"].get("/api/dashboard/student").get_json()
    assert d["record"]["cgpa"] == 8.0 and d["record"]["backlogs"] == 0 and d["record"]["credits_earned"] == 4
    c = connect(env["db"])
    comp = competency_service.student_competency(c, env["s1"])
    c.close()
    for k in ("met", "gap", "insufficient", "topics"):
        assert d["competency"][k] == comp["totals"][k]
    assert d["recommendations"] == {"accepted": 0, "waiting": 0, "top": None}
    assert "path" not in d and d["minor_degree"]["status"] == "does_not_meet"   # VTU rules: fixture students are in semester 3

    # v2: faculty auto-match, run and publish; the student sees the published course, then accepts it
    c201 = q(env["db"], "SELECT id FROM courses WHERE code = 'FX201'")
    assert env["f1"].post(f"/api/courses/{c201}/auto-match", {}).status_code == 201
    assert env["f1"].post(f"/api/v2/courses/{c201}/run", {}).status_code == 201
    assert env["f1"].post(f"/api/v2/courses/{c201}/publish", {"all": True}).status_code == 200
    mine = env["stu1"].get("/api/v2/student/me/recommendations").get_json()["items"]
    d = env["stu1"].get("/api/dashboard/student").get_json()
    assert d["recommendations"]["waiting"] == 1 and d["recommendations"]["accepted"] == 0
    assert d["recommendations"]["top"]["status"] == "published"
    assert d["recommendations"]["top"]["title"] == mine[0]["external_title"]
    assert env["stu1"].post(f"/api/v2/student/me/recommendations/{mine[0]['id']}/accept", {}).status_code == 200
    d = env["stu1"].get("/api/dashboard/student").get_json()
    assert d["recommendations"]["accepted"] == 1 and d["recommendations"]["top"]["status"] == "accepted"


def test_faculty_dashboard(env):
    topic = env["f1"].get("/api/topics/approved").get_json()["items"][0]["id"]
    env["f1"].post("/api/faculty/me/needs", {"topic_id": topic})
    d = env["f1"].get("/api/dashboard/faculty").get_json()
    assert [c["code"] for c in d["courses"]] == ["FX201"]
    c201 = d["courses"][0]
    assert c201["students"] == 3 and c201["approved_versions"] == 1 and c201["matched"] is False
    summ = env["f1"].get(f"/api/competency/courses/{c201['id']}").get_json()
    assert c201["competency"]["gap"] == sum(t["gap"] for t in summ["topics"])
    assert c201["competency"]["met"] == sum(t["met"] for t in summ["topics"])
    assert d["needs_flagged"] == 1 and d["labels_by_me"] == 0
    assert d["prerequisite_edges"] == q(env["db"], "SELECT COUNT(*) FROM prerequisite_edges")
    # one student each; lower mean mastery first (Heaps 30% before Stacks 40%)
    assert [(g["text"], g["students_with_gap"], g["mean_mastery"]) for g in d["top_gap_topics"]] == [
        ("Heaps and priority queues", 1, 0.3), ("Stacks and queues", 1, 0.4)]
    env["f1"].post("/api/alignment/run", {"version_id": env["v201"]})
    assert env["f1"].get("/api/dashboard/faculty").get_json()["courses"][0]["matched"] is True


def test_admin_dashboard_counts_match_database(env):
    db = env["db"]
    d = env["admin"].get("/api/dashboard/admin").get_json()
    for role in ("student", "faculty", "admin"):
        total = d["users"][role]["active"] + d["users"][role]["inactive"]
        assert total == q(db, "SELECT COUNT(*) FROM users WHERE role = ?", role)
    for k, table in (("courses", "courses"), ("students", "students"), ("faculty", "faculty"), ("enrolments", "enrolments"),
                     ("departments", "departments"), ("programs", "programs")):
        assert d["academic"][k] == q(db, f"SELECT COUNT(*) FROM {table}")
    assert d["syllabi"] == {"approved": 1, "draft": 1}
    assert d["nptel"]["courses"] == 3 and d["nptel"]["freshness"] == {"unverified": 3}
    assert d["nptel"]["modules"] == q(db, "SELECT COUNT(*) FROM nptel_modules")
    assert d["evidence"]["records"] == q(db, "SELECT COUNT(*) FROM topic_evidence") and d["evidence"]["students_with_evidence"] == 1
    start = (date.today() - timedelta(days=13)).isoformat()
    assert len(d["activity_14_days"]) == 14
    assert sum(a["events"] for a in d["activity_14_days"]) == q(db, "SELECT COUNT(*) FROM activity_log WHERE substr(created_at,1,10) >= ?", start)
    assert "paths" not in d
    assert d["recommendations"]["total"] == q(db, "SELECT COUNT(*) FROM recommendations_v2") == 0
    assert d["matching"]["thresholds"]["calibration"] == "uncalibrated" and d["matching"]["model"]["state"] == "ready"
    assert d["minor_degree"]["status"] == "confirmed" and d["minor_degree"]["rules"] == 3


def test_dashboards_on_empty_database(app3, admin):
    d = admin.get("/api/dashboard/admin").get_json()
    assert d["academic"]["courses"] == 0 and d["nptel"]["courses"] == 0 and d["syllabi"] == {}
    assert d["recommendations"] == {"total": 0, "by_status": {}, "students": 0, "created_last_30_days": 0}
    fac = Api(sign_in(app3, "fac1"))
    assert fac.get("/api/dashboard/faculty").status_code == 404          # no faculty profile yet: clear message
    assert Api(sign_in(app3, "stu1")).get("/api/dashboard/student").status_code == 404


def test_dashboard_permissions(env):
    assert env["stu1"].get("/api/dashboard/admin").status_code == 403
    assert env["stu1"].get("/api/dashboard/faculty").status_code == 403
    assert env["f1"].get("/api/dashboard/student").status_code == 403
    assert env["admin"].get("/api/dashboard/student").status_code == 403


def test_dashboard_scripts_have_no_hardcoded_figures():
    """Stat values must come from API data, never literals such as statCard("Users", "42", ...)."""
    for name in ("student-dashboard.js", "faculty-dashboard.js", "admin-dashboard.js"):
        src = (PROJECT_ROOT / "frontend" / "js" / name).read_text(encoding="utf-8")
        assert not re.search(r'statCard\(\s*"[^"]*",\s*"\s*\d', src), name
        assert not re.search(r"data:\s*\[\s*\d", src), name
