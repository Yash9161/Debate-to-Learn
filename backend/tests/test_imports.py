import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, sign_in


@pytest.fixture
def ready(admin):
    d = admin.post("/api/departments", {"code": "CSE", "name": "CS"}).get_json()["id"]
    admin.post("/api/programs", {"department_id": d, "code": "BE-CS", "name": "B.E. CS"})
    admin.post("/api/periods", {"code": "P1", "label": "Period 1"})
    admin.post("/api/grade-scales", {"name": "Scale X", "points": [
        {"grade": "A", "points": 8, "counts_as_pass": True}, {"grade": "F", "points": 0, "counts_as_pass": False}]})
    return admin


def count(db_path, table):
    c = connect(db_path)
    n = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    c.close()
    return n


COURSES_OK = b"department_code,code,title,credits,semester,course_type\r\nCSE,CS201,Data Structures,4,3,core\r\nCSE,CS202,Databases,3,,\r\n"


def test_preview_writes_nothing_then_commit(ready, db_path):
    res = ready.upload("/api/admin/import/courses?mode=preview", COURSES_OK)
    body = res.get_json()
    assert res.status_code == 200 and body["error_count"] == 0 and body["total_rows"] == 2
    assert count(db_path, "courses") == 0
    res = ready.upload("/api/admin/import/courses?mode=commit", COURSES_OK)
    assert res.status_code == 200 and res.get_json()["created"] == 2
    assert count(db_path, "courses") == 2
    codes = {c["code"]: c for c in ready.get("/api/courses").get_json()["items"]}
    assert codes["CS202"]["semester"] is None and codes["CS202"]["course_type"] == "core"


def test_row_errors_reported_with_lines_and_nothing_written(ready, db_path):
    data = (b"department_code,code,title,credits\n"
            b"CSE,CS301,Good row,3\n"
            b"XXX,CS302,Unknown dept,3\n"
            b"CSE,CS303,Bad credits,three\n"
            b"CSE,CS301,Duplicate in file,3\n")
    body = ready.upload("/api/admin/import/courses?mode=preview", data).get_json()
    errs = {e["row"]: e for e in body["errors"]}
    assert set(errs) == {3, 4, 5}
    assert errs[3]["column"] == "department_code" and "XXX" in errs[3]["message"]
    assert errs[4]["column"] == "credits"
    assert "already exists" in errs[5]["message"]
    assert body["valid_rows"] == 1

    res = ready.upload("/api/admin/import/courses?mode=commit", data)
    assert res.status_code == 400 and res.get_json()["code"] == "import_rejected"
    assert res.get_json()["error_count"] == 3
    assert count(db_path, "courses") == 0
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'import_rejected'").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'courses_created'").fetchone()[0] == 0
    c.close()


def test_existing_record_is_an_error_not_overwritten(ready, db_path):
    ready.upload("/api/admin/import/courses?mode=commit", COURSES_OK)
    body = ready.upload("/api/admin/import/courses?mode=preview", COURSES_OK).get_json()
    assert body["error_count"] == 2


@pytest.mark.parametrize("data, needle", [
    (b"", "empty"),
    (b"   \n  ", "empty"),
    (b"department_code,code,title,credits\n", "no data rows"),
    (b"department_code,code,title\nCSE,X,Y\n", "missing required column(s): credits"),
    (b"department_code,code,title,credits,colour\nCSE,X,Y,3,red\n", "unknown column(s): colour"),
    (b"code,code,department_code,title,credits\n", "Duplicate column"),
    ("department_code,code,title,credits\nCSE,X,Café,3\n".encode("cp1252"), "UTF-8"),
    (b"department_code,code\x00,title,credits\n", "CSV text file"),
])
def test_file_level_errors(ready, data, needle):
    res = ready.upload("/api/admin/import/courses?mode=preview", data)
    assert res.status_code == 400 and needle in res.get_json()["error"], res.get_json()


def test_bom_and_header_normalisation(ready):
    data = "﻿Department Code, Code ,TITLE,Credits\r\nCSE,CS401,Ünïcode title,2\r\n\r\n".encode("utf-8")
    body = ready.upload("/api/admin/import/courses?mode=commit", data).get_json()
    assert body["created"] == 1
    assert ready.get("/api/courses").get_json()["items"][0]["title"] == "Ünïcode title"


def test_row_with_too_many_values(ready):
    body = ready.upload("/api/admin/import/courses?mode=preview",
                        b"department_code,code,title,credits\nCSE,CS1,T,3,extra\n").get_json()
    assert body["error_count"] == 1 and "values" in body["errors"][0]["message"]


def test_max_rows_limit(ready, db_path):
    c = connect(db_path)
    c.execute("UPDATE config_settings SET value_json = '2' WHERE key = 'import.max_rows'")
    c.close()
    data = b"department_code,code,title,credits\n" + b"".join(f"CSE,M{i},T,1\n".encode() for i in range(3))
    res = ready.upload("/api/admin/import/courses?mode=preview", data)
    assert res.status_code == 400 and "at most 2" in res.get_json()["error"]


def test_request_validation(ready):
    assert ready.upload("/api/admin/import/courses?mode=go", COURSES_OK).status_code == 400
    assert ready.upload("/api/admin/import/widgets?mode=preview", COURSES_OK).status_code == 404
    assert ready.upload("/api/admin/import/courses?mode=preview", COURSES_OK, filename="x.xlsx").status_code == 400
    res = ready.c.post("/api/admin/import/courses?mode=preview", data={},
                       content_type="multipart/form-data", headers={"X-CSRF-Token": ready.c.get("/api/auth/me").get_json()["csrf_token"]})
    assert res.status_code == 400
    assert ready.get("/api/admin/import/students/columns").get_json()["required"] == [
        "roll_no", "full_name", "department_code", "program_code"]


def test_import_requires_admin(app3, ready):
    for user in ("fac1", "stu1"):
        assert Api(sign_in(app3, user)).upload("/api/admin/import/courses?mode=preview", COURSES_OK).status_code == 403


def test_students_and_enrolments_import(app3, ready, db_path):
    ready.upload("/api/admin/import/courses?mode=commit", COURSES_OK)
    students = (b"roll_no,full_name,department_code,program_code,email,admission_year,current_semester,grade_scale\n"
                b"2024CS001,Asha Rao,CSE,BE-CS,asha@example.edu,2024,3,Scale X\n"
                b"2024CS002,Ravi K,CSE,BE-CS,,2024,3,Scale X\n"
                b"2024CS003,No Scale,CSE,BE-CS,,,,\n")
    pre = ready.upload("/api/admin/import/students?mode=preview", students, form={"generate_passwords": "1"}).get_json()
    assert pre["error_count"] == 0 and "temporary_passwords" not in pre
    assert count(db_path, "users") == 3  # preview created nothing

    res = ready.upload("/api/admin/import/students?mode=commit", students, form={"generate_passwords": "1"}).get_json()
    assert res["created"] == 3 and len(res["temporary_passwords"]) == 3
    creds = {p["username"]: p["temporary_password"] for p in res["temporary_passwords"]}
    stu = Api(sign_in(app3, "2024cs001", creds["2024cs001"]))
    assert stu.get("/api/auth/me").get_json()["user"]["must_change_password"] is True

    enrol = (b"roll_no,course_code,period_code,attempt_no,grade,withdrawn\n"
             b"2024CS001,CS201,P1,1,A,\n"
             b"2024CS002,CS201,P1,,F,no\n"
             b"2024CS003,CS201,P1,,,yes\n"
             b"2024CS003,CS202,P1,,A,\n"       # no grade scale -> error
             b"2024CS001,CS999,P1,,A,\n"       # unknown course
             b"2024CS002,CS202,P1,,Q,\n")      # grade not in scale
    body = ready.upload("/api/admin/import/enrolments?mode=preview", enrol).get_json()
    errs = {e["row"]: e for e in body["errors"]}
    assert set(errs) == {5, 6, 7}
    assert errs[6]["column"] == "course_code" and errs[7]["column"] == "grade"

    ok = b"\n".join(enrol.split(b"\n")[:4]) + b"\n"
    assert ready.upload("/api/admin/import/enrolments?mode=commit", ok).get_json()["created"] == 3
    c = connect(db_path)
    statuses = sorted(r[0] for r in c.execute("SELECT status FROM enrolments"))
    c.close()
    assert statuses == ["completed", "failed", "withdrawn"]


def test_faculty_import_without_passwords(ready, db_path):
    data = b"username,full_name,department_code,employee_code\nprof.x,Prof X,CSE,E100\nprof.y,Prof Y,,\n"
    res = ready.upload("/api/admin/import/faculty?mode=commit", data).get_json()
    assert res["created"] == 2 and "temporary_passwords" not in res
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM users WHERE username LIKE 'prof.%' AND password_hash IS NULL").fetchone()[0] == 2
    c.close()
