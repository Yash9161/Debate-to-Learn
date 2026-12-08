
import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, make_app, make_pdf, sign_in

SPW = "seed-pass-123"
GOOD_PDF_TEXT = ["Course: Database Systems\nUNIT I Relational Model (8 Hours)\nRelations, keys; relational algebra.\n"
                 "UNIT II SQL\nQueries, joins, aggregation",
                 "UNIT III Design\nFunctional dependencies, normal forms (1NF, 2NF, 3NF)\n"
                 "Course Outcomes\nCO1: Write SQL queries.\nCO2: Normalise schemas."]


@pytest.fixture
def env(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    ids = {r["code"]: r["id"] for r in c.execute("SELECT id, code FROM courses")}
    c.close()
    app = make_app(db_path)
    return {
        "app": app, "db": db_path, "uploads": db_path.parent / "uploads", "courses": ids,
        "f1": Api(sign_in(app, "sample_faculty1", SPW)),   # teaches SMP201
        "f2": Api(sign_in(app, "sample_faculty2", SPW)),   # teaches SMP301
        "admin": Api(sign_in(app, "sample_admin", SPW)),
        "student": Api(sign_in(app, "sample_student1", SPW)),
    }


def upload(api: Api, course_id, data: bytes, label="v-upload", filename="syllabus.pdf"):
    return api.upload("/api/syllabus/upload", data, filename=filename,
                      form={"course_id": str(course_id), "version_label": label})


def stored_files(env):
    d = env["uploads"] / "syllabi"
    return sorted(p.name for p in d.iterdir()) if d.exists() else []


def test_upload_extracts_draft(env):
    res = upload(env["f2"], env["courses"]["SMP301"], make_pdf(GOOD_PDF_TEXT))
    assert res.status_code == 201, res.get_json()
    item = res.get_json()["item"]
    assert item["status"] == "draft" and item["source"] == "pdf" and item["page_count"] == 2
    assert item["can_edit"] is True and item["has_file"] is True
    texts = [t["text"] for t in item["topics"]]
    assert "Relations" in texts and "normal forms (1NF, 2NF, 3NF)" in texts
    assert [o["code"] for o in item["outcomes"]] == ["CO1", "CO2"]
    assert "UNIT I" in item["extracted_text"]
    files = stored_files(env)
    assert len(files) == 1 and files[0].endswith(".pdf") and files[0] != "syllabus.pdf"
    # draft topics are not offered as approved topics
    approved = env["f2"].get("/api/topics/approved").get_json()["items"]
    assert all(t["version_id"] != item["id"] for t in approved)
    # the original can be downloaded by faculty
    dl = env["f1"].c.get(f"/api/syllabus/{item['id']}/file")
    assert dl.status_code == 200 and dl.data.startswith(b"%PDF-") and dl.mimetype == "application/pdf"
    c = connect(env["db"])
    log = c.execute("SELECT details_json FROM activity_log WHERE action = 'syllabus_uploaded'").fetchone()[0]
    c.close()
    assert "sha256" in log


def test_scanned_pdf_records_failure_without_topics(env):
    res = upload(env["f2"], env["courses"]["SMP301"], make_pdf(["", ""]), label="scan")
    item = res.get_json()["item"]
    assert res.status_code == 201 and item["status"] == "extraction_failed"
    assert "scanned" in item["extraction_error"] and item["topics"] == []
    # manual entry turns it into a reviewable draft
    vid = item["id"]
    res = env["f2"].put(f"/api/syllabus/{vid}/content", {"topics": [{"unit_no": 1, "text": "Relational model"}],
                                                        "outcomes": []})
    assert res.status_code == 200 and res.get_json()["item"]["status"] == "draft"


def test_text_without_headings_fails_but_keeps_text(env):
    res = upload(env["f2"], env["courses"]["SMP301"], make_pdf(["This course covers many interesting ideas in depth."]),
                 label="prose")
    item = res.get_json()["item"]
    assert item["status"] == "extraction_failed" and "manually" in item["extraction_error"]
    assert "interesting ideas" in item["extracted_text"] and item["topics"] == []


@pytest.mark.parametrize("data, filename, needle", [
    (b"just text pretending", "fake.pdf", "not a PDF"),
    (b"%PDF-1.4 something", "doc.txt", ".pdf files"),
    (b"", "empty.pdf", "empty"),
])
def test_invalid_uploads_rejected_and_nothing_stored(env, data, filename, needle):
    res = upload(env["f2"], env["courses"]["SMP301"], data, filename=filename)
    assert res.status_code == 400 and needle in res.get_json()["error"]
    assert stored_files(env) == []
    c = connect(env["db"])
    assert c.execute("SELECT COUNT(*) FROM syllabus_versions WHERE version_label = 'v-upload'").fetchone()[0] == 0
    c.close()


def test_encrypted_and_damaged_pdfs(env):
    item = upload(env["f2"], env["courses"]["SMP301"], make_pdf(["UNIT 1 x y z"], encrypt=True), label="enc").get_json()["item"]
    assert item["status"] == "extraction_failed" and "password" in item["extraction_error"]
    item = upload(env["f2"], env["courses"]["SMP301"], b"%PDF-1.4 broken body", label="bad").get_json()["item"]
    assert item["status"] == "extraction_failed" and "damaged" in item["extraction_error"]


def test_oversized_upload_rejected(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    course = c.execute("SELECT id FROM courses WHERE code = 'SMP301'").fetchone()[0]
    c.close()
    app = make_app(db_path, MAX_CONTENT_LENGTH=2048)
    f2 = Api(sign_in(app, "sample_faculty2", SPW))
    res = upload(f2, course, b"%PDF-1.4" + b"0" * 5000)
    assert res.status_code == 413 and res.is_json


def test_permissions(env):
    data = make_pdf(GOOD_PDF_TEXT)
    smp301 = env["courses"]["SMP301"]
    assert upload(env["f1"], smp301, data).status_code == 403          # not assigned to SMP301
    assert upload(env["student"], smp301, data).status_code == 403
    assert env["student"].get("/api/syllabus").status_code == 403
    assert upload(env["admin"], smp301, data, label="by-admin").status_code == 201
    vid = upload(env["f2"], smp301, data).get_json()["id"]
    assert env["f1"].get(f"/api/syllabus/{vid}").status_code == 200    # other faculty may read
    assert env["f1"].get(f"/api/syllabus/{vid}").get_json()["item"]["can_edit"] is False
    assert env["f1"].put(f"/api/syllabus/{vid}/content", {"topics": [{"text": "x y z"}]}).status_code == 403
    assert env["f1"].post(f"/api/syllabus/{vid}/approve").status_code == 403
    assert env["f1"].delete(f"/api/syllabus/{vid}").status_code == 403
    mine = env["f1"].get("/api/syllabus?mine=1").get_json()["items"]
    assert {v["course_code"] for v in mine} == {"SMP201"}


def test_approve_freezes_version(env):
    f2 = env["f2"]
    vid = upload(f2, env["courses"]["SMP301"], make_pdf(GOOD_PDF_TEXT)).get_json()["id"]
    res = f2.put(f"/api/syllabus/{vid}/content", {
        "outcomes": [{"code": "co1", "description": "Write SQL"}],
        "topics": [{"unit_no": 1, "unit_title": "Model", "text": "Relations", "outcome_codes": ["CO1"]},
                   {"unit_no": "2", "text": "  Joins   and  views "}]})
    assert res.status_code == 200
    item = res.get_json()["item"]
    assert [t["text"] for t in item["topics"]] == ["Relations", "Joins and views"]
    assert item["topics"][0]["outcome_codes"] == ["CO1"]

    res = f2.post(f"/api/syllabus/{vid}/approve")
    assert res.status_code == 200 and res.get_json()["item"]["status"] == "approved"
    assert any(t["version_id"] == vid for t in f2.get("/api/topics/approved").get_json()["items"])
    assert f2.put(f"/api/syllabus/{vid}/content", {"topics": []}).status_code == 409
    assert f2.patch(f"/api/syllabus/{vid}", {"version_label": "x"}).status_code == 409
    assert f2.delete(f"/api/syllabus/{vid}").status_code == 409
    assert f2.post(f"/api/syllabus/{vid}/approve").status_code == 409


def test_approve_requires_topics(env):
    vid = env["f2"].post("/api/syllabus/manual", {"course_id": env["courses"]["SMP301"],
                                                 "version_label": "empty"}).get_json()["id"]
    res = env["f2"].post(f"/api/syllabus/{vid}/approve")
    assert res.status_code == 409 and "at least one topic" in res.get_json()["error"]


def test_revise_creates_independent_draft(env):
    f1 = env["f1"]
    approved = next(v for v in f1.get("/api/syllabus?mine=1").get_json()["items"] if v["status"] == "approved")
    before = f1.get(f"/api/syllabus/{approved['id']}").get_json()["item"]
    res = f1.post(f"/api/syllabus/{approved['id']}/revise", {"version_label": "SAMPLE-R2027-v1"})
    assert res.status_code == 201
    new = res.get_json()["item"]
    assert new["status"] == "draft" and new["parent_version_id"] == approved["id"]
    assert [t["text"] for t in new["topics"]] == [t["text"] for t in before["topics"]]
    assert [t["outcome_codes"] for t in new["topics"]] == [t["outcome_codes"] for t in before["topics"]]
    f1.put(f"/api/syllabus/{new['id']}/content", {"topics": [{"unit_no": 1, "text": "Only one topic now"}]})
    after = f1.get(f"/api/syllabus/{approved['id']}").get_json()["item"]
    assert [t["text"] for t in after["topics"]] == [t["text"] for t in before["topics"]]
    assert f1.post(f"/api/syllabus/{approved['id']}/revise", {"version_label": "SAMPLE-R2027-v1"}).status_code == 400
    assert f1.post(f"/api/syllabus/{new['id']}/revise", {"version_label": "z"}).status_code == 409  # draft
    assert f1.delete(f"/api/syllabus/{approved['id']}").status_code == 409


@pytest.mark.parametrize("body, needle", [
    ({"topics": [{"text": "A topic", "outcome_codes": ["CO9"]}]}, "unknown outcome"),
    ({"outcomes": [{"code": "X1", "description": "d"}]}, "CO1, CO2"),
    ({"outcomes": [{"code": "CO1", "description": "a"}, {"code": "CO1", "description": "b"}]}, "used twice"),
    ({"outcomes": [{"code": "CO1", "description": " "}]}, "description is required"),
    ({"topics": [{"text": ""}]}, "text is required"),
    ({"topics": [{"text": "ok topic", "unit_no": 99}]}, "between 1 and 50"),
    ({"topics": [{"text": "ok topic", "unit_no": "two"}]}, "whole number"),
    ({"topics": [{"text": "x" * 501}]}, "too long"),
    ({"topics": "not a list"}, "must be lists"),
])
def test_content_validation(env, body, needle):
    vid = env["f2"].post("/api/syllabus/manual", {"course_id": env["courses"]["SMP301"],
                                                 "version_label": "val"}).get_json()["id"]
    res = env["f2"].put(f"/api/syllabus/{vid}/content", body)
    assert res.status_code == 400 and needle in res.get_json()["error"], res.get_json()


def test_duplicate_label_and_bad_course(env):
    f2 = env["f2"]
    assert f2.post("/api/syllabus/manual", {"course_id": env["courses"]["SMP301"],
                                            "version_label": "SAMPLE-R2025-v1"}).status_code == 400
    assert f2.post("/api/syllabus/manual", {"course_id": 9999, "version_label": "x"}).status_code == 400


def test_delete_draft_removes_file(env):
    vid = upload(env["f2"], env["courses"]["SMP301"], make_pdf(GOOD_PDF_TEXT)).get_json()["id"]
    assert len(stored_files(env)) == 1
    assert env["f2"].delete(f"/api/syllabus/{vid}").status_code == 200
    assert stored_files(env) == []
    assert env["f2"].get(f"/api/syllabus/{vid}").status_code == 404


def test_download_refuses_paths_outside_upload_folder(env):
    vid = upload(env["f2"], env["courses"]["SMP301"], make_pdf(GOOD_PDF_TEXT)).get_json()["id"]
    c = connect(env["db"])
    c.execute("UPDATE syllabus_versions SET source_file = '../../CLAUDE.md' WHERE id = ?", (vid,))
    c.close()
    assert env["f2"].c.get(f"/api/syllabus/{vid}/file").status_code == 404


def test_edit_details(env):
    f2 = env["f2"]
    vid = f2.post("/api/syllabus/manual", {"course_id": env["courses"]["SMP301"], "version_label": "d1"}).get_json()["id"]
    res = f2.patch(f"/api/syllabus/{vid}", {"version_label": "d2", "regulation": "R2026"})
    assert res.status_code == 200 and res.get_json()["item"]["version_label"] == "d2"
    assert f2.patch(f"/api/syllabus/{vid}", {"version_label": "SAMPLE-R2025-v1"}).status_code == 400
    assert f2.patch(f"/api/syllabus/{vid}", {"course_id": 1}).status_code == 400
