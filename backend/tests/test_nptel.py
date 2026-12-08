import io
from datetime import date, datetime, timedelta

import pytest

from backend.database.db import connect
from backend.services.nptel_service import availability, freshness
from backend.tests.conftest import Api, sign_in

TODAY = date.today()
ISO = TODAY.isoformat()


def days(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


# ---------------------------------------------------------------- computed status (pure)
def course(**kw):
    base = {"is_sample": 0, "is_verified": 0, "last_verified_date": None}
    return {**base, **kw}


@pytest.mark.parametrize("c, status", [
    (course(), "unverified"),
    (course(is_verified=1, last_verified_date=days(-10)), "verified"),
    (course(is_verified=1, last_verified_date=days(-181)), "stale"),
    (course(is_verified=1, last_verified_date=days(-180)), "verified"),
    (course(is_sample=1), "sample"),
])
def test_freshness(c, status):
    assert freshness(c, 180, TODAY)["status"] == status


def run(period, start=None, end=None):
    return {"run_period": period, "start_date": start, "end_date": end}


@pytest.mark.parametrize("runs, status", [
    ([], "unknown"),
    ([run("R1")], "unknown"),
    ([run("R1", days(-10), days(20))], "running"),
    ([run("R1", days(-100), days(-50)), run("R2", days(30), days(90))], "upcoming"),
    ([run("R1", days(-100), days(-50))], "ended"),
    ([run("R1", days(-100), days(-50)), run("R2")], "unknown"),
    ([run("R1", ISO, ISO)], "running"),
])
def test_availability(runs, status):
    assert availability(runs, TODAY)["status"] == status


# ---------------------------------------------------------------- manual entry API
BODY = {"title": "Introduction to Example Topics", "external_id": "noc-test-01", "institute": "Example Institute",
        "duration_weeks": 8, "url": "https://example.org/course"}


def test_crud_and_read_access(app3, admin):
    res = admin.post("/api/nptel/courses", BODY)
    assert res.status_code == 201
    item = res.get_json()["item"]
    assert item["source"] == "manual" and item["freshness"]["status"] == "unverified"
    assert item["availability"]["status"] == "unknown" and item["runs"] == [] and item["modules"] == []
    cid = item["id"]
    for user in ("fac1", "stu1"):
        api = Api(sign_in(app3, user))
        assert api.get("/api/nptel/courses").status_code == 200
        assert api.get(f"/api/nptel/courses/{cid}").status_code == 200
        assert api.post("/api/nptel/courses", BODY).status_code == 403
        assert api.patch(f"/api/nptel/courses/{cid}", {"title": "x"}).status_code == 403
        assert api.post(f"/api/nptel/courses/{cid}/verification", {"verified": True}).status_code == 403
    res = admin.patch(f"/api/nptel/courses/{cid}", {"duration_weeks": 12, "level": "UG"})
    assert res.status_code == 200 and res.get_json()["item"]["duration_weeks"] == 12
    assert admin.get("/api/nptel/courses?q=example").get_json()["items"][0]["id"] == cid
    assert admin.delete(f"/api/nptel/courses/{cid}").status_code == 200
    assert admin.get(f"/api/nptel/courses/{cid}").status_code == 404


@pytest.mark.parametrize("patch, field", [
    ({"url": "javascript:alert(1)"}, "url"),
    ({"url": "ftp://example.org"}, "url"),
    ({"duration_weeks": 0}, "duration_weeks"),
    ({"title": ""}, "title"),
    ({"external_id": "has space"}, "external_id"),
    ({"is_verified": 1}, "is_verified"),
])
def test_course_validation(admin, patch, field):
    res = admin.post("/api/nptel/courses", {**BODY, **patch})
    assert res.status_code == 400 and res.get_json()["field"] == field


def test_duplicate_external_id(admin):
    admin.post("/api/nptel/courses", BODY)
    res = admin.post("/api/nptel/courses", {**BODY, "title": "Other"})
    assert res.status_code == 400 and res.get_json()["field"] == "external_id"


def test_verification(admin):
    cid = admin.post("/api/nptel/courses", BODY).get_json()["id"]
    res = admin.post(f"/api/nptel/courses/{cid}/verification", {"verified": True})
    item = res.get_json()["item"]
    assert res.status_code == 200 and item["is_verified"] == 1 and item["last_verified_date"] == ISO
    assert item["freshness"]["status"] == "verified"
    res = admin.post(f"/api/nptel/courses/{cid}/verification", {"verified": True, "last_verified_date": days(-400)})
    assert res.get_json()["item"]["freshness"]["status"] == "stale"
    assert admin.get("/api/nptel/courses?status=stale").get_json()["items"][0]["id"] == cid
    assert admin.post(f"/api/nptel/courses/{cid}/verification",
                      {"verified": True, "last_verified_date": days(1)}).status_code == 400
    assert admin.post(f"/api/nptel/courses/{cid}/verification", {"verified": "yes"}).status_code == 400
    res = admin.post(f"/api/nptel/courses/{cid}/verification", {"verified": False})
    assert res.get_json()["item"]["freshness"]["status"] == "unverified"
    assert admin.get("/api/nptel/courses?status=bogus").status_code == 400


def test_sample_cannot_be_verified(admin, db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, "seed-pass-123")
    sid = c.execute("SELECT id FROM nptel_courses WHERE is_sample = 1 LIMIT 1").fetchone()[0]
    c.close()
    res = admin.post(f"/api/nptel/courses/{sid}/verification", {"verified": True})
    assert res.status_code == 400 and "Sample" in res.get_json()["error"]
    assert admin.get(f"/api/nptel/courses/{sid}").get_json()["item"]["freshness"]["status"] == "sample"


def test_runs_and_modules(admin, db_path):
    cid = admin.post("/api/nptel/courses", BODY).get_json()["id"]
    res = admin.post(f"/api/nptel/courses/{cid}/runs", {"run_period": "Run-A", "start_date": days(-5), "end_date": days(50)})
    assert res.status_code == 201 and res.get_json()["item"]["availability"]["status"] == "running"
    assert admin.post(f"/api/nptel/courses/{cid}/runs", {"run_period": "Run-A"}).status_code == 400
    bad = admin.post(f"/api/nptel/courses/{cid}/runs", {"run_period": "Run-B", "start_date": days(10), "end_date": days(1)})
    assert bad.status_code == 400 and bad.get_json()["field"] == "end_date"
    rid = res.get_json()["item"]["runs"][0]["id"]
    assert admin.patch(f"/api/nptel/runs/{rid}", {"end_date": days(-10)}).status_code == 400  # before start
    assert admin.patch(f"/api/nptel/runs/{rid}", {"exam_date": days(60)}).status_code == 200

    res = admin.post(f"/api/nptel/courses/{cid}/modules", {"week_no": 1, "title": "Basics", "topics_text": "a, b"})
    assert res.status_code == 201
    mid = res.get_json()["item"]["modules"][0]["id"]
    assert admin.post(f"/api/nptel/courses/{cid}/modules", {"week_no": 1, "title": "Basics"}).status_code == 400
    assert admin.post(f"/api/nptel/courses/{cid}/modules", {"week_no": 2, "title": "Basics"}).status_code == 201
    assert admin.patch(f"/api/nptel/modules/{mid}", {"topics_text": "a, b, c"}).status_code == 200
    assert admin.delete(f"/api/nptel/modules/{mid}").status_code == 200
    assert admin.delete(f"/api/nptel/runs/{rid}").status_code == 200
    assert admin.delete(f"/api/nptel/runs/{rid}").status_code == 404
    # deleting the course removes its runs and modules
    admin.delete(f"/api/nptel/courses/{cid}")
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM nptel_modules WHERE course_id = ?", (cid,)).fetchone()[0] == 0
    c.close()


# ---------------------------------------------------------------- import (CSV + Excel)
HEADER = "nptel_course_id,title,institute,duration_weeks,url,run_period,start_date,end_date,verified,last_verified_date\n"


def csv_bytes(*lines):
    return (HEADER + "".join(lines)).encode()


def test_import_creates_then_updates(admin, db_path):
    first = csv_bytes(f"noc-a,Course A,Inst X,8,https://example.org/a,Jan-X,{days(30)},{days(90)},yes,{days(-1)}\n",
                      "noc-b,Course B,,4,,,,,,\n")
    pre = admin.upload("/api/admin/import/nptel_courses?mode=preview", first).get_json()
    assert pre["error_count"] == 0 and pre["counts"] == {"created": 2, "updated": 0, "unchanged": 0}
    c = connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM nptel_courses").fetchone()[0] == 0
    c.close()
    res = admin.upload("/api/admin/import/nptel_courses?mode=commit", first).get_json()
    assert (res["created"], res["updated"], res["unchanged"]) == (2, 0, 0)
    items = {i["external_id"]: i for i in admin.get("/api/nptel/courses").get_json()["items"]}
    assert items["noc-a"]["source"] == "import" and items["noc-a"]["freshness"]["status"] == "verified"
    assert items["noc-a"]["availability"]["status"] == "upcoming"
    assert items["noc-b"]["freshness"]["status"] == "unverified"

    second = csv_bytes(f"noc-a,Course A (2nd ed.),Inst X,8,https://example.org/a,Jul-X,{days(200)},{days(260)},,\n",
                       "noc-b,Course B,,4,,,,,,\n",
                       "noc-c,Course C,,,,,,,,\n")
    res = admin.upload("/api/admin/import/nptel_courses?mode=commit", second).get_json()
    assert (res["created"], res["updated"], res["unchanged"]) == (1, 1, 1)
    detail = admin.get(f"/api/nptel/courses/{items['noc-a']['id']}").get_json()["item"]
    assert detail["title"] == "Course A (2nd ed.)" and [r["run_period"] for r in detail["runs"]] == ["Jan-X", "Jul-X"]
    assert detail["is_verified"] == 1  # blank 'verified' keeps the existing verification


@pytest.mark.parametrize("line, column", [
    (",No id,,,,,,,,\n", "nptel_course_id"),
    ("noc-x,,,,,,,,,\n", "title"),
    ("noc-x,T,,99,,,,,,\n", "duration_weeks"),
    ("noc-x,T,,,javascript:x,,,,,\n", "url"),
    ("noc-x,T,,,,,2026-01-01,,,\n", "run_period"),
    ("noc-x,T,,,,R1,2026-05-01,2026-01-01,,\n", "end_date"),
    ("noc-x,T,,,,,,,yes,\n", "last_verified_date"),
    ("noc-x,T,,,,,,,maybe,\n", "verified"),
    ("noc-x,T,,,,,,,yes,2999-01-01\n", "last_verified_date"),
])
def test_import_row_errors(admin, line, column):
    body = admin.upload("/api/admin/import/nptel_courses?mode=preview", csv_bytes(line)).get_json()
    assert body["error_count"] == 1 and body["errors"][0]["column"] == column, body["errors"]


def test_import_blank_cells_do_not_erase(admin):
    admin.upload("/api/admin/import/nptel_courses?mode=commit",
                 csv_bytes("noc-k,Course K,Inst K,6,https://example.org/k,,,,,\n"))
    res = admin.upload("/api/admin/import/nptel_courses?mode=commit", csv_bytes("noc-k,Course K,,,,,,,,\n")).get_json()
    assert res["unchanged"] == 1
    item = admin.get("/api/nptel/courses").get_json()["items"][0]
    assert (item["institute"], item["duration_weeks"], item["url"]) == ("Inst K", 6, "https://example.org/k")


def test_import_cannot_flip_sample_flag(admin):
    data = b"nptel_course_id,title,is_sample\nnoc-s,Sample course,yes\n"
    assert admin.upload("/api/admin/import/nptel_courses?mode=commit", data).get_json()["created"] == 1
    body = admin.upload("/api/admin/import/nptel_courses?mode=preview",
                        b"nptel_course_id,title,is_sample\nnoc-s,Sample course,no\n").get_json()
    assert body["errors"][0]["column"] == "is_sample"
    body = admin.upload("/api/admin/import/nptel_courses?mode=preview",
                        b"nptel_course_id,title,is_sample,verified,last_verified_date\nnoc-t,T,yes,yes,2026-01-01\n").get_json()
    assert body["errors"][0]["column"] == "verified"


def test_modules_import(admin):
    admin.upload("/api/admin/import/nptel_courses?mode=commit", b"nptel_course_id,title\nnoc-m,Course M\n")
    data = (b"nptel_course_id,week_no,module_title,module_topics\n"
            b"noc-m,1,Intro,\"basics, history\"\n"
            b"noc-m,2,Trees,\"binary trees, heaps\"\n"
            b"noc-zz,1,Orphan,x\n")
    pre = admin.upload("/api/admin/import/nptel_modules?mode=preview", data).get_json()
    assert pre["error_count"] == 1 and pre["errors"][0]["column"] == "nptel_course_id"
    ok = b"\n".join(data.split(b"\n")[:3]) + b"\n"
    assert admin.upload("/api/admin/import/nptel_modules?mode=commit", ok).get_json()["created"] == 2
    again = ok.replace(b"binary trees, heaps", b"binary trees, heaps, tries")
    res = admin.upload("/api/admin/import/nptel_modules?mode=commit", again).get_json()
    assert (res["created"], res["updated"], res["unchanged"]) == (0, 1, 1)
    cid = admin.get("/api/nptel/courses").get_json()["items"][0]["id"]
    mods = admin.get(f"/api/nptel/courses/{cid}").get_json()["item"]["modules"]
    assert [m["topics_text"] for m in mods] == ["basics, history", "binary trees, heaps, tries"]


def _xlsx(rows) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_excel_import(admin):
    data = _xlsx([
        [None],                                                              # leading blank row
        ["NPTEL Course ID", "Title", "Duration Weeks", "Run Period", "Start Date", "End Date", "Verified", "Last Verified Date", None],
        ["noc-x1", "Excel course", 12.0, "Jan-Y", datetime(2030, 1, 6), date(2030, 4, 1), True, datetime(2026, 1, 15)],
        [None, None, None],
        ["noc-x2", "Second", 8, None, None, None, None, None],
    ])
    res = admin.upload("/api/admin/import/nptel_courses?mode=commit", data, filename="nptel.xlsx")
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["created"] == 2
    items = {i["external_id"]: i for i in admin.get("/api/nptel/courses").get_json()["items"]}
    x1 = admin.get(f"/api/nptel/courses/{items['noc-x1']['id']}").get_json()["item"]
    assert x1["duration_weeks"] == 12 and x1["last_verified_date"] == "2026-01-15"
    assert x1["runs"][0]["start_date"] == "2030-01-06" and x1["runs"][0]["end_date"] == "2030-04-01"


def test_excel_errors(admin):
    res = admin.upload("/api/admin/import/nptel_courses?mode=preview", b"not a zip", filename="x.xlsx")
    assert res.status_code == 400 and "not a valid .xlsx" in res.get_json()["error"]
    res = admin.upload("/api/admin/import/nptel_courses?mode=preview", b"PK\x03\x04garbage", filename="x.xlsx")
    assert res.status_code == 400 and "could not be read" in res.get_json()["error"]
    res = admin.upload("/api/admin/import/nptel_courses?mode=preview", _xlsx([[None]]), filename="x.xlsx")
    assert res.status_code == 400 and "no header" in res.get_json()["error"]
    res = admin.upload("/api/admin/import/nptel_courses?mode=preview", _xlsx([["title"], ["T"]]), filename="x.xlsx")
    assert res.status_code == 400 and "nptel_course_id" in res.get_json()["error"]
    res = admin.upload("/api/admin/import/nptel_courses?mode=preview",
                       _xlsx([["nptel_course_id", "title"], ["a1", "T", "extra"]]), filename="x.xlsx")
    assert res.get_json()["error_count"] == 1
    assert admin.upload("/api/admin/import/nptel_courses?mode=preview", b"x", filename="old.xls").status_code == 400


def test_academic_import_accepts_excel(admin):
    admin.post("/api/departments", {"code": "CSE", "name": "CS"})
    data = _xlsx([["department_code", "code", "title", "credits"], ["CSE", "X101", "From Excel", 3]])
    res = admin.upload("/api/admin/import/courses?mode=commit", data, filename="courses.xlsx")
    assert res.get_json()["created"] == 1


def test_templates(admin, app3):
    res = admin.c.get("/api/admin/import/nptel_courses/template?format=csv")
    assert res.status_code == 200 and res.data.decode("utf-8-sig").startswith("nptel_course_id,title,discipline")
    assert "attachment" in res.headers["Content-Disposition"]
    res = admin.c.get("/api/admin/import/nptel_modules/template?format=xlsx")
    assert res.status_code == 200 and res.data.startswith(b"PK")
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(res.data)).active
    assert [c.value for c in ws[1]] == ["nptel_course_id", "module_title", "week_no", "module_topics"]
    assert admin.c.get("/api/admin/import/nptel_courses/template?format=pdf").status_code == 400
    assert admin.c.get("/api/admin/import/nope/template").status_code == 404
    assert Api(sign_in(app3, "stu1")).c.get("/api/admin/import/nptel_courses/template").status_code == 403
