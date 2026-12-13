"""Deleting students and faculty (admin only): complete for a student, refused for a faculty member with history."""
import json

import pytest

from backend.database.db import connect
from backend.services.auth_service import create_user
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    return {"db": db_path, "app": app, "admin": Api(sign_in(app, "fx_admin", SPW)), "f1": Api(sign_in(app, "fx_faculty1", SPW)),
            "stu": Api(sign_in(app, "fx_student1", SPW))}


def _q(db, sql, *a):
    c = connect(db)
    try:
        return c.execute(sql, a).fetchone()[0]
    finally:
        c.close()


def _student_id(db, roll):
    return _q(db, "SELECT id FROM students WHERE roll_no = ?", roll)


def test_deleting_a_student_removes_the_account_and_everything_recorded(env):
    db, sid = env["db"], _student_id(env["db"], "FX-0001")
    assert _q(db, "SELECT COUNT(*) FROM topic_evidence WHERE student_id = ?", sid) == 4          # the fixture has marks for this student
    other_marks = _q(db, "SELECT COUNT(*) FROM topic_evidence WHERE student_id != ?", sid)
    res = env["admin"].delete(f"/api/students/{sid}")
    assert res.status_code == 200 and res.get_json()["deleted"] is True
    assert res.get_json()["removed"]["topic_marks"] == 4 and res.get_json()["removed"]["enrolments"] == 2
    assert _q(db, "SELECT COUNT(*) FROM students WHERE id = ?", sid) == 0
    assert _q(db, "SELECT COUNT(*) FROM users WHERE username = 'fx_student1'") == 0
    assert _q(db, "SELECT COUNT(*) FROM enrolments WHERE student_id = ?", sid) == 0
    assert _q(db, "SELECT COUNT(*) FROM topic_evidence WHERE student_id = ?", sid) == 0
    assert _q(db, "SELECT COUNT(*) FROM students") == 2                                           # the other students are untouched
    assert _q(db, "SELECT COUNT(*) FROM topic_evidence WHERE student_id != ?", sid) == other_marks
    d = json.loads(_q(db, "SELECT details_json FROM activity_log WHERE action = 'student_deleted'"))
    assert d["roll_no"] == "FX-0001" and d["topic_marks"] == 4
    # the deleted student can no longer sign in, and the record is gone for the API
    client = env["app"].test_client()
    tok = client.get("/api/auth/me").get_json()["csrf_token"]
    assert client.post("/api/auth/login", json={"username": "fx_student1", "password": SPW}, headers={"X-CSRF-Token": tok}).status_code == 401
    assert env["admin"].delete(f"/api/students/{sid}").status_code == 404


def test_only_an_admin_can_delete_people(env):
    sid, fid = _student_id(env["db"], "FX-0002"), _q(env["db"], "SELECT id FROM faculty LIMIT 1")
    for who in ("f1", "stu"):
        assert env[who].delete(f"/api/students/{sid}").status_code == 403
        assert env[who].delete(f"/api/faculty/{fid}").status_code == 403
    anon = Api(env["app"].test_client())
    assert anon.delete(f"/api/students/{sid}").status_code == 401
    assert _q(env["db"], "SELECT COUNT(*) FROM students") == 3


def test_a_faculty_member_with_history_cannot_be_deleted(env):
    fid = _q(env["db"], "SELECT f.id FROM faculty f JOIN users u ON u.id = f.user_id WHERE u.username = 'fx_faculty1'")
    res = env["admin"].delete(f"/api/faculty/{fid}")
    assert res.status_code == 409 and res.get_json()["code"] == "has_history"
    assert "1 syllabus version." in res.get_json()["error"] and "Deactivate" in res.get_json()["error"]
    assert _q(env["db"], "SELECT COUNT(*) FROM users WHERE username = 'fx_faculty1'") == 1      # nothing was removed
    assert _q(env["db"], "SELECT COUNT(*) FROM faculty WHERE id = ?", fid) == 1


def test_a_faculty_member_without_history_is_deleted_with_assignments_and_needs(env):
    db = env["db"]
    c = connect(db)
    uid = create_user(c, username="newfac", password="Strong-faculty-pw1", role="faculty", full_name="New Faculty")
    uid = uid if isinstance(uid, int) else (uid["id"] if isinstance(uid, dict) else uid)
    fid = c.execute("INSERT INTO faculty (user_id) VALUES (?)", (uid,)).lastrowid
    course = c.execute("SELECT id FROM courses LIMIT 1").fetchone()[0]
    period = c.execute("SELECT id FROM academic_periods LIMIT 1").fetchone()[0]
    c.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)", (fid, course, period))
    c.commit()
    c.close()
    res = env["admin"].delete(f"/api/faculty/{fid}")
    assert res.status_code == 200 and res.get_json()["removed"]["teaching_assignments"] == 1
    assert _q(db, "SELECT COUNT(*) FROM faculty WHERE id = ?", fid) == 0
    assert _q(db, "SELECT COUNT(*) FROM users WHERE username = 'newfac'") == 0
    assert _q(db, "SELECT COUNT(*) FROM faculty_courses WHERE faculty_id = ?", fid) == 0
    assert _q(db, "SELECT COUNT(*) FROM courses") == 3                                           # the course itself stays
    assert _q(db, "SELECT COUNT(*) FROM activity_log WHERE action = 'faculty_deleted'") == 1
    assert env["admin"].delete(f"/api/faculty/{fid}").status_code == 404


# ---------------------------------------------------------------- bulk delete (select all / delete selected)
def _all_student_ids(db):
    c = connect(db)
    try:
        return [r[0] for r in c.execute("SELECT id FROM students ORDER BY id")]
    finally:
        c.close()


def test_bulk_delete_removes_only_the_selected_students(env):
    db = env["db"]
    sid1, sid2 = _student_id(db, "FX-0001"), _student_id(db, "FX-0002")
    keep = _student_id(db, "FX-0003")
    res = env["admin"].post("/api/students/bulk-delete", {"ids": [sid1, sid2, sid1]})   # duplicate ignored
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["deleted"] == 2 and body["removed"]["topic_marks"] >= 4 and body["removed"]["enrolments"] >= 2
    assert _all_student_ids(db) == [keep]
    assert _q(db, "SELECT COUNT(*) FROM users WHERE username IN ('fx_student1', 'fx_student2')") == 0
    assert _q(db, "SELECT COUNT(*) FROM topic_evidence WHERE student_id IN (?, ?)", sid1, sid2) == 0
    assert _q(db, "SELECT COUNT(*) FROM activity_log WHERE action = 'student_deleted'") == 2
    d = json.loads(_q(db, "SELECT details_json FROM activity_log WHERE action = 'students_bulk_deleted'"))
    assert d["count"] == 2 and set(d["roll_nos"]) == {"FX-0001", "FX-0002"}


def test_bulk_delete_of_every_student(env):
    db = env["db"]
    ids = _all_student_ids(db)
    assert len(ids) == 3
    res = env["admin"].post("/api/students/bulk-delete", {"ids": ids})
    assert res.status_code == 200 and res.get_json()["deleted"] == 3
    assert _q(db, "SELECT COUNT(*) FROM students") == 0
    assert _q(db, "SELECT COUNT(*) FROM users WHERE role = 'student'") == 0
    assert _q(db, "SELECT COUNT(*) FROM users WHERE username = 'fx_admin'") == 1                # other accounts untouched
    assert env["admin"].get("/api/students").get_json()["items"] == []


def test_bulk_delete_is_all_or_nothing_when_an_id_is_unknown(env):
    db = env["db"]
    ids = _all_student_ids(db)
    res = env["admin"].post("/api/students/bulk-delete", {"ids": ids + [999999]})
    assert res.status_code == 404 and "nothing was deleted" in res.get_json()["error"]
    assert _all_student_ids(db) == ids
    assert _q(db, "SELECT COUNT(*) FROM activity_log WHERE action LIKE 'student%deleted'") == 0


@pytest.mark.parametrize("body", [{}, {"ids": []}, {"ids": "1,2"}, {"ids": [1, "x"]}, {"ids": [0]}, {"ids": [True]},
                                  {"ids": [-3]}, {"ids": list(range(1, 5003))}, [1, 2]])
def test_bulk_delete_rejects_invalid_input(env, body):
    res = env["admin"].post("/api/students/bulk-delete", body)
    assert res.status_code == 400
    assert _q(env["db"], "SELECT COUNT(*) FROM students") == 3


def test_only_an_admin_can_bulk_delete(env):
    ids = _all_student_ids(env["db"])
    for who in ("f1", "stu"):
        assert env[who].post("/api/students/bulk-delete", {"ids": ids}).status_code == 403
    anon = Api(env["app"].test_client())
    assert anon.post("/api/students/bulk-delete", {"ids": ids}).status_code == 401
    assert _q(env["db"], "SELECT COUNT(*) FROM students") == 3
