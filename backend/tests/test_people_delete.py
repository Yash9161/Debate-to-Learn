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


# ---------------------------------------------------------------- faculty: select all / delete selected
def _new_faculty(db, username):
    c = connect(db)
    uid = create_user(c, username=username, password="Strong-faculty-pw1", role="faculty", full_name=username.title())
    uid = uid if isinstance(uid, int) else (uid["id"] if isinstance(uid, dict) else uid)
    fid = c.execute("INSERT INTO faculty (user_id) VALUES (?)", (uid,)).lastrowid
    c.commit()
    c.close()
    return fid


def _faculty_id(db, username):
    return _q(db, "SELECT f.id FROM faculty f JOIN users u ON u.id = f.user_id WHERE u.username = ?", username)


def test_faculty_bulk_delete_removes_only_the_selected(env):
    db = env["db"]
    a, b = _new_faculty(db, "bulkfac_a"), _new_faculty(db, "bulkfac_b")
    before = _q(db, "SELECT COUNT(*) FROM faculty")
    res = env["admin"].post("/api/faculty/bulk-delete", {"ids": [a, b, a]})                 # duplicate ignored
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["deleted"] == 2
    assert _q(db, "SELECT COUNT(*) FROM faculty") == before - 2
    assert _q(db, "SELECT COUNT(*) FROM users WHERE username IN ('bulkfac_a', 'bulkfac_b')") == 0
    assert _q(db, "SELECT COUNT(*) FROM activity_log WHERE action = 'faculty_deleted'") == 2
    d = json.loads(_q(db, "SELECT details_json FROM activity_log WHERE action = 'faculty_bulk_deleted'"))
    assert d["count"] == 2 and set(d["usernames"]) == {"bulkfac_a", "bulkfac_b"}


def test_faculty_bulk_delete_is_all_or_nothing_when_one_has_history(env):
    db = env["db"]
    free, busy = _new_faculty(db, "bulkfac_c"), _faculty_id(db, "fx_faculty1")              # fx_faculty1 authored a syllabus
    res = env["admin"].post("/api/faculty/bulk-delete", {"ids": [free, busy]})
    body = res.get_json()
    assert res.status_code == 409 and body["code"] == "has_history" and "Nothing was deleted" in body["error"]
    assert "Fixture Faculty One" in body["error"] and body["blocked"] == [busy]
    assert _q(db, "SELECT COUNT(*) FROM faculty WHERE id IN (?, ?)", free, busy) == 2


def test_faculty_bulk_delete_unknown_id_and_invalid_input(env):
    db = env["db"]
    free = _new_faculty(db, "bulkfac_d")
    res = env["admin"].post("/api/faculty/bulk-delete", {"ids": [free, 999999]})
    assert res.status_code == 404 and "nothing was deleted" in res.get_json()["error"]
    assert _q(db, "SELECT COUNT(*) FROM faculty WHERE id = ?", free) == 1
    for body in ({}, {"ids": []}, {"ids": ["x"]}, {"ids": [0]}, {"ids": [True]}, [free]):
        assert env["admin"].post("/api/faculty/bulk-delete", body).status_code == 400, body


def test_only_an_admin_can_bulk_delete_faculty(env):
    free = _new_faculty(env["db"], "bulkfac_e")
    for who in ("f1", "stu"):
        assert env[who].post("/api/faculty/bulk-delete", {"ids": [free]}).status_code == 403
    assert Api(env["app"].test_client()).post("/api/faculty/bulk-delete", {"ids": [free]}).status_code == 401
    assert _q(env["db"], "SELECT COUNT(*) FROM faculty WHERE id = ?", free) == 1


# ---------------------------------------------------------------- users: select all / deactivate or reactivate selected
def _uid(db, username):
    return _q(db, "SELECT id FROM users WHERE username = ?", username)


def test_users_bulk_deactivate_and_reactivate(env):
    db = env["db"]
    ids = [_uid(db, "fx_faculty2"), _uid(db, "fx_student2")]
    stu2 = Api(sign_in(env["app"], "fx_student2", SPW))
    assert stu2.get("/api/auth/me").get_json()["authenticated"] is True
    res = env["admin"].post("/api/admin/users/bulk-status", {"ids": ids, "is_active": False})
    assert res.status_code == 200 and res.get_json() == {"selected": 2, "changed": 2, "is_active": False}
    assert _q(db, "SELECT COUNT(*) FROM users WHERE id IN (?, ?) AND is_active = 0", *ids) == 2
    assert _q(db, "SELECT COUNT(*) FROM activity_log WHERE action = 'users_bulk_deactivated'") == 1
    assert stu2.get("/api/auth/me").get_json()["authenticated"] is False                    # signed out everywhere
    assert env["stu"].get("/api/auth/me").get_json()["authenticated"] is True               # unselected users untouched
    res = env["admin"].post("/api/admin/users/bulk-status", {"ids": ids + [_uid(db, "fx_faculty1")], "is_active": True})
    assert res.status_code == 200 and res.get_json()["changed"] == 2                       # fx_faculty1 was already active
    assert _q(db, "SELECT COUNT(*) FROM users WHERE id IN (?, ?) AND is_active = 1", *ids) == 2


def test_users_bulk_status_safeguards(env):
    db = env["db"]
    me, other = _uid(db, "fx_admin"), _uid(db, "fx_student2")
    res = env["admin"].post("/api/admin/users/bulk-status", {"ids": [other, me], "is_active": False})
    assert res.status_code == 400 and "own account" in res.get_json()["error"]
    assert _q(db, "SELECT is_active FROM users WHERE id = ?", other) == 1                    # nothing changed
    res = env["admin"].post("/api/admin/users/bulk-status", {"ids": [other, 999999], "is_active": False})
    assert res.status_code == 404 and "nothing was changed" in res.get_json()["error"]
    for body in ({"ids": [other]}, {"ids": [other], "is_active": "no"}, {"ids": [], "is_active": False},
                 {"ids": ["x"], "is_active": False}, [other]):
        assert env["admin"].post("/api/admin/users/bulk-status", body).status_code == 400, body
    assert _q(db, "SELECT is_active FROM users WHERE id = ?", other) == 1


def test_users_bulk_status_keeps_one_active_admin(env):
    db = env["db"]
    c = connect(db)
    second = create_user(c, username="second_admin", password="Strong-admin-pw1", role="admin", full_name="Second Admin")
    second = second if isinstance(second, int) else second["id"]
    c.commit()
    c.close()
    a2 = Api(sign_in(env["app"], "second_admin", "Strong-admin-pw1"))
    # second admin deactivates the first: allowed, one active admin (itself) remains
    assert a2.post("/api/admin/users/bulk-status", {"ids": [_uid(db, "fx_admin")], "is_active": False}).status_code == 200
    assert _q(db, "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1") == 1


def test_only_an_admin_can_change_users_in_bulk(env):
    other = _uid(env["db"], "fx_student2")
    for who in ("f1", "stu"):
        assert env[who].post("/api/admin/users/bulk-status", {"ids": [other], "is_active": False}).status_code == 403
    assert Api(env["app"].test_client()).post("/api/admin/users/bulk-status", {"ids": [other], "is_active": False}).status_code == 401
    assert _q(env["db"], "SELECT is_active FROM users WHERE id = ?", other) == 1


def test_bulk_limit_messages_keep_their_wording(env):
    big = list(range(1, 5003))
    assert "At most 5000 students can be deleted at once." in env["admin"].post("/api/students/bulk-delete", {"ids": big}).get_json()["error"]
    assert "faculty members can be deleted at once." in env["admin"].post("/api/faculty/bulk-delete", {"ids": big}).get_json()["error"]
    assert "users can be changed at once." in env["admin"].post("/api/admin/users/bulk-status", {"ids": big, "is_active": True}).get_json()["error"]
    assert env["admin"].post("/api/students/bulk-delete", {"ids": []}).get_json()["error"].startswith("Select at least one student")
