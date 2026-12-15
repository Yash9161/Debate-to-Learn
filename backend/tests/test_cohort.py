"""Recommendations by USN and for a class (backend/services/cohort_service.py). Fixture world."""
import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"), "dept": q("SELECT id FROM departments WHERE code = 'FX-CSE'"),
           "s": [q("SELECT id FROM students WHERE roll_no = ?", f"FX-000{i}") for i in (1, 2, 3)],
           "f1_user": q("SELECT id FROM users WHERE username = 'fx_faculty1'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db_path": db_path, "app": app,
         "admin": Api(sign_in(app, "fx_admin", SPW)), "f1": Api(sign_in(app, "fx_faculty1", SPW)),
         "f2": Api(sign_in(app, "fx_faculty2", SPW)), "s1": Api(sign_in(app, "fx_student1", SPW)), "anon": Api(app.test_client())}
    assert e["admin"].post(f"/api/courses/{ids['c201']}/auto-match", {}).status_code == 201
    return e


# ---------------------------------------------------------------- roles
@pytest.mark.parametrize("method,path", [
    ("get", "/api/v2/students/lookup?usn=FX-0001"), ("get", "/api/v2/cohort/options"), ("get", "/api/v2/cohort/students"),
    ("post", "/api/v2/cohort/run"), ("get", "/api/v2/cohort/results?student_ids=1"), ("post", "/api/v2/cohort/publish")])
def test_students_and_anonymous_are_refused(env, method, path):
    assert getattr(env["s1"], method)(path).status_code == 403
    assert getattr(env["anon"], method)(path).status_code in (401, 403)


# ---------------------------------------------------------------- USN lookup
def test_lookup_fills_name_branch_and_faculty(env):
    r = env["admin"].get("/api/v2/students/lookup?usn=fx-0001")      # case does not matter
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    assert d["student"]["full_name"] == "Fixture Student 1" and d["student"]["roll_no"] == "FX-0001"
    assert d["student"]["branch"] == "FX-CSE" and d["student"]["semester"] == 3 and d["student"]["year"] == 2
    assert d["faculty"] == ["Fixture Faculty One"]
    assert [s["code"] for s in d["subjects"]] == ["FX101", "FX201"] and d["subjects"][1]["recommendation"] is None


def test_lookup_unknown_empty_and_too_long(env):
    assert env["admin"].get("/api/v2/students/lookup?usn=NOPE").status_code == 404
    assert env["admin"].get("/api/v2/students/lookup?usn=").status_code == 400
    assert env["admin"].get("/api/v2/students/lookup?usn=" + "X" * 41).status_code == 400


def test_faculty_sees_only_their_students_and_subjects(env):
    d = env["f1"].get("/api/v2/students/lookup?usn=FX-0001").get_json()
    assert [s["code"] for s in d["subjects"]] == ["FX201"]
    # faculty 2 teaches FX301, which no fixture student takes
    assert env["f2"].get("/api/v2/students/lookup?usn=FX-0001").status_code == 404
    assert env["f2"].get("/api/v2/cohort/options").get_json()["students"] == 0


# ---------------------------------------------------------------- class
def test_options_and_filters(env):
    o = env["admin"].get("/api/v2/cohort/options").get_json()
    assert o == {"branches": [{"id": env["dept"], "code": "FX-CSE", "name": "Fixture Department of Computer Science (FIXTURE)"}],
                 "semesters": [3], "years": [2], "students": 3}
    a = env["admin"]
    assert a.get(f"/api/v2/cohort/students?year=2&semester=3&branch={env['dept']}").get_json()["total"] == 3
    assert a.get("/api/v2/cohort/students?year=1").get_json()["total"] == 0
    assert a.get("/api/v2/cohort/students?semester=5").get_json() == {"items": [], "total": 0}
    assert a.get("/api/v2/cohort/students?year=1&semester=3").status_code == 400
    assert a.get("/api/v2/cohort/students?semester=x").status_code == 400
    assert a.get("/api/v2/cohort/students?year=9").status_code == 400


def test_run_for_ticked_students_then_publish_one_and_all(env):
    a = env["admin"]
    r = a.post("/api/v2/cohort/run", {"student_ids": env["s"][:2]})
    assert r.status_code == 201, r.get_json()
    d = r.get_json()
    # FX101 has no approved syllabus: it is skipped with the reason, and FX201 still runs
    assert d["proposed"] == 2 and d["subjects"] == 1
    assert [(x["code"], x["students"]) for x in d["skipped"]] == [("FX101", 2)] and "syllabus" in d["skipped"][0]["reason"]
    rows = [i for i in d["items"] if i["subject"]["code"] == "FX201"]
    assert [i["student"]["roll_no"] for i in rows] == ["FX-0001", "FX-0002"]
    assert all(i["recommendation"]["status"] == "proposed" for i in rows)
    first, second = (i["recommendation"]["id"] for i in rows)
    # student 3 was not ticked
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM recommendations_v2 WHERE student_id = ?", (env["s"][2],)).fetchone()[0] == 0
    c.close()
    assert a.post("/api/v2/cohort/publish", {"ids": [first]}).get_json() == {"published": 1}
    res = a.get(f"/api/v2/cohort/results?student_ids={env['s'][0]},{env['s'][1]}&course_id={env['c201']}").get_json()["items"]
    assert [i["recommendation"]["status"] for i in res] == ["published", "proposed"]
    # publishing an already-published one is refused and changes nothing (all or nothing)
    assert a.post("/api/v2/cohort/publish", {"ids": [first, second]}).status_code == 409
    assert a.post("/api/v2/cohort/publish", {"ids": [second]}).get_json() == {"published": 1}
    # the student is told in their notifications
    notes = env["s1"].get("/api/notifications").get_json()["items"]
    assert [n["subject"] for n in notes] == ["New course recommended for FX201"]


def test_run_for_one_subject_only(env):
    d = env["admin"].post("/api/v2/cohort/run", {"student_ids": [env["s"][0]], "course_id": env["c201"]}).get_json()
    assert d["subjects"] == 1 and d["proposed"] == 1 and [i["subject"]["code"] for i in d["items"]] == ["FX201"]
    assert d["not_taking"] == 0


def test_one_subject_that_cannot_run_is_an_error(env):
    c = connect(env["db_path"])
    c101 = c.execute("SELECT id FROM courses WHERE code = 'FX101'").fetchone()[0]
    c.close()
    r = env["admin"].post("/api/v2/cohort/run", {"student_ids": [env["s"][0]], "course_id": c101})
    assert r.status_code == 409 and "syllabus" in r.get_json()["error"]


def test_faculty_runs_only_their_subjects(env):
    d = env["f1"].post("/api/v2/cohort/run", {"student_ids": env["s"]}).get_json()
    assert d["subjects"] == 1 and d["proposed"] == 3
    assert env["f2"].post("/api/v2/cohort/run", {"student_ids": env["s"]}).status_code == 403
    ids = [i["recommendation"]["id"] for i in d["items"]]
    assert env["f2"].post("/api/v2/cohort/publish", {"ids": ids}).status_code == 403


@pytest.mark.parametrize("body,code", [({}, 400), ({"student_ids": []}, 400), ({"student_ids": "1"}, 400),
                                       ({"student_ids": [999999]}, 400), ({"student_ids": [1], "course_id": "x"}, 400)])
def test_run_invalid_input(env, body, code):
    assert env["admin"].post("/api/v2/cohort/run", body).status_code == code


def test_publish_invalid_input(env):
    a = env["admin"]
    assert a.post("/api/v2/cohort/publish", {}).status_code == 400
    assert a.post("/api/v2/cohort/publish", {"ids": [999999]}).status_code == 400
    assert a.get("/api/v2/cohort/results?student_ids=a,b").status_code == 400
    assert a.get("/api/v2/cohort/results").get_json() == {"items": []}


def test_change_request_becomes_a_ticket_to_the_faculty(env):
    a = env["admin"]
    d = a.post("/api/v2/cohort/run", {"student_ids": [env["s"][0]], "course_id": env["c201"]}).get_json()
    rid = d["items"][0]["recommendation"]["id"]
    a.post("/api/v2/cohort/publish", {"ids": [rid]})
    r = env["s1"].post(f"/api/v2/student/me/recommendations/{rid}/request-change", {"reason": "I already know this"})
    assert r.status_code == 200, r.get_json()
    tickets = env["f1"].get("/api/notifications?kind=ticket").get_json()["items"]
    assert len(tickets) == 1 and tickets[0]["subject"] == "Change request for FX201" and tickets[0]["ticket_status"] == "open"
    assert tickets[0]["sender_name"] == "Fixture Student 1"
    assert env["admin"].get("/api/notifications?kind=ticket").get_json()["items"] == []     # never to an admin
