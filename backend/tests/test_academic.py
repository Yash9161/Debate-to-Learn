import pytest

from backend.database.db import connect
from backend.tests.conftest import PW, Api, sign_in


@pytest.fixture
def base(admin):
    """Department, program, two periods, a 10-point-style scale entered by the test, two courses."""
    d = admin.post("/api/departments", {"code": "CSE", "name": "Computer Science"}).get_json()["id"]
    p = admin.post("/api/programs", {"department_id": d, "code": "BE-CS", "name": "B.E. CS"}).get_json()["id"]
    p1 = admin.post("/api/periods", {"code": "P1", "label": "Period 1", "start_date": "2025-08-01",
                                     "end_date": "2025-12-15"}).get_json()["id"]
    p2 = admin.post("/api/periods", {"code": "P2", "label": "Period 2", "start_date": "2026-01-05"}).get_json()["id"]
    scale = admin.post("/api/grade-scales", {"name": "Test scale", "points": [
        {"grade": "A", "points": 8, "counts_as_pass": True},
        {"grade": "B", "points": 6, "counts_as_pass": True},
        {"grade": "F", "points": 0, "counts_as_pass": False}]}).get_json()["id"]
    c1 = admin.post("/api/courses", {"department_id": d, "code": "CS101", "title": "Programming", "credits": 4,
                                     "semester": 1}).get_json()["id"]
    c2 = admin.post("/api/courses", {"department_id": d, "code": "CS102", "title": "Maths", "credits": "3",
                                     "semester": "1", "course_type": "core"}).get_json()["id"]
    return {"dept": d, "prog": p, "p1": p1, "p2": p2, "scale": scale, "c1": c1, "c2": c2}


def _student(admin, base, roll="R001", **extra):
    body = {"roll_no": roll, "full_name": "Stu Dent", "program_id": base["prog"], "grade_scale_id": base["scale"],
            "password": "Student-pass-1", **extra}
    res = admin.post("/api/students", body)
    assert res.status_code == 201, res.get_json()
    return res.get_json()


# ---------------------------------------------------------------- reference data
def test_reference_crud_and_read_access(app3, admin, base):
    student = Api(sign_in(app3, "stu1"))
    assert student.get("/api/courses").status_code == 200
    assert len(student.get("/api/courses").get_json()["items"]) == 2
    assert student.post("/api/courses", {"department_id": base["dept"], "code": "X", "title": "X",
                                         "credits": 1}).status_code == 403
    assert Api(sign_in(app3, "fac1")).post("/api/departments", {"code": "Z", "name": "Z"}).status_code == 403
    res = admin.patch(f"/api/courses/{base['c1']}", {"title": "Programming I"})
    assert res.status_code == 200 and res.get_json()["item"]["title"] == "Programming I"
    filtered = admin.get("/api/courses?q=Math").get_json()["items"]
    assert [c["code"] for c in filtered] == ["CS102"]


@pytest.mark.parametrize("body, field", [
    ({"code": "CS9", "title": "T", "credits": "four"}, "credits"),
    ({"code": "CS9", "title": "T", "credits": -1}, "credits"),
    ({"code": "CS9", "title": "T", "credits": 3, "semester": 13}, "semester"),
    ({"code": "bad code!", "title": "T", "credits": 3}, "code"),
    ({"code": "CS9", "title": "", "credits": 3}, "title"),
    ({"code": "CS9", "title": "T", "credits": 3, "course_type": "seminar"}, "course_type"),
    ({"code": "CS9", "title": "T", "credits": 3, "colour": "red"}, "colour"),
])
def test_course_validation(admin, base, body, field):
    res = admin.post("/api/courses", {"department_id": base["dept"], **body})
    assert res.status_code == 400 and res.get_json()["field"] == field


def test_course_unknown_department(admin, base):
    res = admin.post("/api/courses", {"department_id": 999, "code": "X1", "title": "T", "credits": 3})
    assert res.status_code == 400 and res.get_json()["field"] == "department_id"


def test_duplicate_codes_conflict(admin, base):
    res = admin.post("/api/courses", {"department_id": base["dept"], "code": "cs101", "title": "T", "credits": 3})
    assert res.status_code == 409 and "already exists" in res.get_json()["error"]
    assert admin.post("/api/departments", {"code": "CSE", "name": "Again"}).status_code == 409


def test_delete_in_use_and_unused(admin, base):
    res = admin.delete(f"/api/departments/{base['dept']}")
    assert res.status_code == 409 and res.get_json()["code"] == "in_use"
    d = admin.post("/api/departments", {"code": "TMP", "name": "Temp"}).get_json()["id"]
    assert admin.delete(f"/api/departments/{d}").status_code == 200
    assert admin.delete(f"/api/departments/{d}").status_code == 404


def test_period_dates_validated(admin):
    res = admin.post("/api/periods", {"code": "BAD", "label": "x", "start_date": "2026-05-01", "end_date": "2026-01-01"})
    assert res.status_code == 400 and res.get_json()["field"] == "end_date"
    res = admin.post("/api/periods", {"code": "BAD", "label": "x", "start_date": "2026-02-30"})
    assert res.status_code == 400 and res.get_json()["field"] == "start_date"


def test_empty_database_lists(admin):
    for path in ["/api/departments", "/api/programs", "/api/periods", "/api/courses",
                 "/api/faculty", "/api/students"]:
        res = admin.get(path)
        assert res.status_code == 200 and res.get_json()["items"] == [], path
    # the only grade scale is VTU's official one (migration 026)
    assert [s["name"] for s in admin.get("/api/grade-scales").get_json()["items"]] == [
        "VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)"]


# ---------------------------------------------------------------- grade scales
@pytest.mark.parametrize("points", [
    [],
    [{"grade": "A", "points": 8, "counts_as_pass": True}, {"grade": "A", "points": 7, "counts_as_pass": True}],
    [{"grade": "A", "points": -1, "counts_as_pass": True}],
    [{"grade": "A", "points": 8}],
    [{"grade": "", "points": 8, "counts_as_pass": True}],
    "A=8",
])
def test_grade_scale_validation(admin, points):
    res = admin.post("/api/grade-scales", {"name": "S", "points": points})
    assert res.status_code == 400


def test_grade_scale_confirmation_locks_it(admin, base):
    s = base["scale"]
    res = admin.patch(f"/api/grade-scales/{s}", {"status": "confirmed"})
    assert res.status_code == 400 and res.get_json()["field"] == "source_document"
    res = admin.patch(f"/api/grade-scales/{s}", {"status": "confirmed", "source_document": "Regulation 2025, cl. 7"})
    assert res.status_code == 200 and res.get_json()["item"]["status"] == "confirmed"
    assert admin.put(f"/api/grade-scales/{s}/points", {"points": [
        {"grade": "A", "points": 9, "counts_as_pass": True}]}).status_code == 409
    assert admin.patch(f"/api/grade-scales/{s}", {"status": "awaiting_confirmation"}).status_code == 409


def test_awarded_grades_cannot_be_removed_from_scale(admin, base):
    st = _student(admin, base)
    admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c1"], "period_id": base["p1"],
                                   "grade": "B"})
    res = admin.put(f"/api/grade-scales/{base['scale']}/points",
                    {"points": [{"grade": "A", "points": 8, "counts_as_pass": True}]})
    assert res.status_code == 400 and "B" in res.get_json()["error"]


# ---------------------------------------------------------------- people & accounts
def test_create_faculty_with_generated_password_forces_change(app3, admin, base):
    res = admin.post("/api/faculty", {"username": "prof.a", "full_name": "Prof A", "department_id": base["dept"],
                                      "employee_code": "E1", "generate_password": True})
    assert res.status_code == 201
    temp = res.get_json()["temporary_password"]
    assert temp and len(temp) >= 12
    prof = Api(sign_in(app3, "prof.a", temp))
    me = prof.get("/api/auth/me").get_json()
    assert me["user"]["must_change_password"] is True
    blocked = prof.get("/api/faculty/me")
    assert blocked.status_code == 403 and blocked.get_json()["code"] == "password_change_required"
    assert prof.post("/api/auth/change-password", {"current_password": temp,
                                                   "new_password": "My-own-pass-22"}).status_code == 200
    assert prof.get("/api/faculty/me").status_code == 200


def test_faculty_without_password_cannot_sign_in(app3, admin, base):
    res = admin.post("/api/faculty", {"username": "prof.b", "full_name": "Prof B"})
    assert res.status_code == 201 and res.get_json()["temporary_password"] is None
    c = app3.test_client()
    tok = c.get("/api/auth/me").get_json()["csrf_token"]
    assert c.post("/api/auth/login", json={"username": "prof.b", "password": "anything-1"},
                  headers={"X-CSRF-Token": tok}).status_code == 401


def test_student_username_defaults_to_roll(admin, base):
    res = _student(admin, base, roll="2024CS-007")
    assert res["username"] == "2024cs-007"


@pytest.mark.parametrize("extra, field", [
    ({"email": "not-an-email"}, "email"),
    ({"admission_year": 1800}, "admission_year"),
    ({"program_id": 999}, "program_id"),
    ({"password": "short"}, None),
])
def test_student_validation(admin, base, extra, field):
    body = {"roll_no": "R9", "full_name": "X", "program_id": base["prog"], **extra}
    res = admin.post("/api/students", body)
    assert res.status_code == 400
    if field:
        assert res.get_json()["field"] == field


def test_duplicate_roll_and_username(admin, base):
    _student(admin, base, roll="R101")
    assert admin.post("/api/students", {"roll_no": "R101", "full_name": "X", "program_id": base["prog"],
                                        "username": "other"}).status_code == 400
    assert admin.post("/api/students", {"roll_no": "R102", "full_name": "X", "program_id": base["prog"],
                                        "username": "r101"}).status_code == 409
    c = connect(admin.c.application.config["DATABASE_PATH"])
    assert c.execute("SELECT COUNT(*) FROM users WHERE username = 'other'").fetchone()[0] == 0  # rolled back
    c.close()


def test_profile_role_mismatch_blocked_by_database(db_path, app3):
    c = connect(db_path)
    dept = c.execute("INSERT INTO departments (code, name) VALUES ('D', 'D')").lastrowid
    stu_user = c.execute("SELECT id FROM users WHERE username = 'stu1'").fetchone()[0]
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError, match="role faculty"):
        c.execute("INSERT INTO faculty (user_id, department_id) VALUES (?, ?)", (stu_user, dept))
    c.close()


def test_update_person_fields(admin, base):
    st = _student(admin, base)
    res = admin.patch(f"/api/students/{st['id']}", {"full_name": "New Name", "current_semester": 4})
    item = res.get_json()["item"]
    assert res.status_code == 200 and item["full_name"] == "New Name" and item["current_semester"] == 4
    assert admin.patch(f"/api/students/{st['id']}", {"program_id": ""}).status_code == 400
    assert admin.patch(f"/api/students/{st['id']}", {"username": "x"}).status_code == 400  # not editable


def test_teaching_assignment(admin, base):
    f = admin.post("/api/faculty", {"username": "prof.c", "full_name": "Prof C"}).get_json()["id"]
    res = admin.post(f"/api/faculty/{f}/courses", {"course_id": base["c1"], "period_id": base["p1"]})
    assert res.status_code == 201 and len(res.get_json()["item"]["courses"]) == 1
    assert admin.post(f"/api/faculty/{f}/courses", {"course_id": base["c1"], "period_id": base["p1"]}).status_code == 409
    assert admin.delete(f"/api/faculty/{f}/courses/{base['c1']}/{base['p1']}").status_code == 200
    assert admin.delete(f"/api/faculty/{f}/courses/{base['c1']}/{base['p1']}").status_code == 404


# ---------------------------------------------------------------- enrolments, grades, records
def test_enrolment_grades_and_record(app3, admin, base):
    st = _student(admin, base)
    e1 = admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c1"], "period_id": base["p1"],
                                        "grade": "A"})
    assert e1.status_code == 201
    e2 = admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c2"], "period_id": base["p1"],
                                        "grade": "F"}).get_json()["id"]
    rec = admin.get(f"/api/students/{st['id']}/record").get_json()
    statuses = {e["course_code"]: e["status"] for e in rec["enrolments"]}
    assert statuses == {"CS101": "completed", "CS102": "failed"}
    assert rec["summary"]["cgpa"] == 8.0 and [b["course_code"] for b in rec["summary"]["backlogs"]] == ["CS102"]
    assert "mastery" in rec["mastery_note"]

    # retake in P2 with B: (4*8 + 3*6)/7 = 7.14
    admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c2"], "period_id": base["p2"],
                                   "attempt_no": 2, "grade": "B"})
    rec = admin.get(f"/api/students/{st['id']}/record").get_json()
    assert rec["summary"]["cgpa"] == 7.14 and rec["summary"]["backlogs"] == []

    # the student sees the same record via /me, but not other records
    me = Api(sign_in(app3, st["username"], "Student-pass-1"))
    assert me.get("/api/student/me/record").get_json()["code"] == "password_change_required"
    me.post("/api/auth/change-password", {"current_password": "Student-pass-1", "new_password": "Student-pass-2"})
    assert me.get("/api/student/me/record").get_json()["summary"]["cgpa"] == 7.14
    assert me.get(f"/api/students/{st['id']}/record").status_code == 403
    # fac1 teaches no course this student takes, so the record is not visible (see test_access.py)
    assert Api(sign_in(app3, "fac1")).get(f"/api/students/{st['id']}/record").status_code == 403

    # change grade, then delete
    assert admin.patch(f"/api/enrolments/{e2}", {"grade": "B"}).status_code == 200
    assert admin.delete(f"/api/enrolments/{e2}").status_code == 200


def test_grade_must_be_in_scale(admin, base):
    st = _student(admin, base)
    res = admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c1"], "period_id": base["p1"],
                                         "grade": "Z"})
    assert res.status_code == 400 and "A, B, F" in res.get_json()["error"]


def test_grade_requires_scale(admin, base):
    st = admin.post("/api/students", {"roll_no": "NS1", "full_name": "No Scale", "program_id": base["prog"]}).get_json()
    res = admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c1"], "period_id": base["p1"],
                                         "grade": "A"})
    assert res.status_code == 400 and "grade scale" in res.get_json()["error"]
    rec = admin.get(f"/api/students/{st['id']}/record").get_json()
    assert rec["summary"]["cgpa"] is None and "No grade scale" in rec["summary"]["cgpa_reason"]


def test_duplicate_enrolment_and_withdrawn(admin, base):
    st = _student(admin, base)
    body = {"student_id": st["id"], "course_id": base["c1"], "period_id": base["p1"]}
    assert admin.post("/api/enrolments", body).status_code == 201
    assert admin.post("/api/enrolments", body).status_code == 409
    res = admin.post("/api/enrolments", {**body, "attempt_no": 2, "withdrawn": True, "grade": "A"})
    assert res.status_code == 400


def test_grade_scale_change_blocked_after_grades(admin, base):
    st = _student(admin, base)
    admin.post("/api/enrolments", {"student_id": st["id"], "course_id": base["c1"], "period_id": base["p1"],
                                   "grade": "A"})
    other = admin.post("/api/grade-scales", {"name": "Other", "points": [
        {"grade": "A", "points": 4, "counts_as_pass": True}]}).get_json()["id"]
    res = admin.patch(f"/api/students/{st['id']}", {"grade_scale_id": other})
    assert res.status_code == 400 and res.get_json()["field"] == "grade_scale_id"


# ---------------------------------------------------------------- faculty teaching needs
def test_teaching_needs(app3, db_path, admin, world):
    c = connect(db_path)
    world.build(c, "fixture-pass-123")
    approved = c.execute("SELECT t.id FROM topics t JOIN syllabus_versions v ON v.id = t.version_id "
                         "WHERE v.status = 'approved' LIMIT 1").fetchone()[0]
    draft = c.execute("SELECT t.id FROM topics t JOIN syllabus_versions v ON v.id = t.version_id "
                      "WHERE v.status = 'draft' LIMIT 1").fetchone()[0]
    c.close()
    f1 = Api(sign_in(app3, "fx_faculty1", "fixture-pass-123"))
    f2 = Api(sign_in(app3, "fx_faculty2", "fixture-pass-123"))
    assert len(f1.get("/api/topics/approved").get_json()["items"]) == 7
    res = f1.post("/api/faculty/me/needs", {"topic_id": approved, "priority": 3, "note": "students struggle"})
    assert res.status_code == 201
    nid = res.get_json()["id"]
    assert f1.post("/api/faculty/me/needs", {"topic_id": approved}).status_code == 409
    bad = f1.post("/api/faculty/me/needs", {"topic_id": draft})
    assert bad.status_code == 400 and "approved" in bad.get_json()["error"]
    assert f2.delete(f"/api/faculty/me/needs/{nid}").status_code == 404   # not theirs
    assert f1.get("/api/faculty/me/needs").get_json()["items"][0]["priority"] == 3
    assert f1.delete(f"/api/faculty/me/needs/{nid}").status_code == 200
    # a faculty user without a profile gets a clear message
    assert Api(sign_in(app3, "fac1")).get("/api/faculty/me").status_code == 404


def test_faculty_edits_own_profile_only(app3, admin, base):
    res = admin.post("/api/faculty", {"username": "prof.d", "full_name": "Prof D", "password": "Prof-d-pass-1"})
    prof = Api(sign_in(app3, "prof.d", "Prof-d-pass-1"))
    assert prof.post("/api/auth/change-password", {"current_password": "Prof-d-pass-1",
                                                   "new_password": "Prof-d-pass-2"}).status_code == 200
    assert prof.patch("/api/faculty/me", {"designation": "Asst. Prof"}).status_code == 200
    assert prof.patch("/api/faculty/me", {"employee_code": "HACK"}).status_code == 400
    assert prof.patch(f"/api/faculty/{res.get_json()['id']}", {"employee_code": "HACK"}).status_code == 403


# ---------------------------------------------------------------- user administration
def test_user_admin(app3, admin):
    users = admin.get("/api/admin/users").get_json()["items"]
    assert {u["username"] for u in users} == {"admin1", "fac1", "stu1"}
    assert all("password_hash" not in u for u in users)
    assert admin.get("/api/admin/users?role=root").status_code == 400

    res = admin.post("/api/admin/users", {"username": "admin2", "full_name": "Second", "generate_password": True})
    assert res.status_code == 201 and res.get_json()["temporary_password"]
    assert admin.post("/api/admin/users", {"username": "x1", "full_name": "X", "role": "student",
                                           "generate_password": True}).status_code == 400
    assert admin.post("/api/admin/users", {"username": "x2", "full_name": "X"}).status_code == 400  # no password

    me_id = next(u["id"] for u in users if u["username"] == "admin1")
    stu_id = next(u["id"] for u in users if u["username"] == "stu1")
    assert admin.patch(f"/api/admin/users/{me_id}", {"is_active": False}).status_code == 400
    assert admin.post(f"/api/admin/users/{me_id}/password", {"generate": True}).status_code == 400

    stu = Api(sign_in(app3, "stu1"))
    assert admin.patch(f"/api/admin/users/{stu_id}", {"is_active": False}).status_code == 200
    assert stu.get("/api/auth/me").get_json()["authenticated"] is False

    res = admin.post(f"/api/admin/users/{stu_id}/password", {"generate": True})
    assert res.status_code == 200 and res.get_json()["temporary_password"]
    assert admin.post(f"/api/admin/users/{stu_id}/password", {"password": "short"}).status_code == 400
    assert admin.post(f"/api/admin/users/{stu_id}/password", {}).status_code == 400


def test_last_active_admin_protected(app3, admin):
    res = admin.post("/api/admin/users", {"username": "admin2", "full_name": "Second", "password": "Admin-two-pw1"})
    a2 = res.get_json()["id"]
    a1 = next(u["id"] for u in admin.get("/api/admin/users").get_json()["items"] if u["username"] == "admin1")
    second = Api(sign_in(app3, "admin2", "Admin-two-pw1"))
    second.post("/api/auth/change-password", {"current_password": "Admin-two-pw1", "new_password": "Admin-two-pw2"})
    assert second.patch(f"/api/admin/users/{a1}", {"is_active": False}).status_code == 200
    # admin2 is now the only active admin and cannot be deactivated (by itself or anyone)
    assert second.patch(f"/api/admin/users/{a2}", {"is_active": False}).status_code == 400


def test_password_never_logged(admin, base, db_path):
    admin.post("/api/faculty", {"username": "prof.e", "full_name": "E", "password": "Secret-pass-77"})
    c = connect(db_path)
    blob = " ".join(r[0] or "" for r in c.execute("SELECT details_json FROM activity_log"))
    c.close()
    assert "Secret-pass-77" not in blob
