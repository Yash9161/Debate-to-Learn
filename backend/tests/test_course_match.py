"""Course profiles and Auto match (backend/services/course_match_service.py). Fixture world only."""
import io

import numpy as np
import pytest

from backend.ai import course_match as cm
from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in
from backend.tests.test_multimodal import FakeVision, png_bytes

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"c201": q("SELECT id FROM courses WHERE code = 'FX201'"), "c301": q("SELECT id FROM courses WHERE code = 'FX301'"),
           "c101": q("SELECT id FROM courses WHERE code = 'FX101'"),
           "ds": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-001'"),
           "db": q("SELECT id FROM nptel_courses WHERE external_id = 'FIXTURE-NPTEL-003'"),
           "p2": q("SELECT id FROM academic_periods WHERE code = 'FIXTURE-2026-EVEN'")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder(), VISION_MODEL=FakeVision("data structures heaps hash tables"))
    return {**ids, "db_path": db_path, "app": app,
            "f1": Api(sign_in(app, "fx_faculty1", SPW)),      # teaches FX201 (approved syllabus)
            "f2": Api(sign_in(app, "fx_faculty2", SPW)),      # teaches FX301 (draft syllabus only)
            "admin": Api(sign_in(app, "fx_admin", SPW)),
            "stu1": Api(sign_in(app, "fx_student1", SPW)),
            "anon": Api(app.test_client())}


# ---------------------------------------------------------------- pure
def test_combine_renormalises_missing_parts():
    w = {"outline": 0.6, "text": 0.3, "image": 0.1}
    assert cm.combine({"outline": 0.8, "text": 0.5, "image": None}, w) == pytest.approx((0.6 * 0.8 + 0.3 * 0.5) / 0.9)
    assert cm.combine({"outline": None, "text": None, "image": None}, w) is None


def test_outline_coverage_and_shortlist():
    t = np.eye(3, dtype=np.float32)[:2]
    m = np.eye(3, dtype=np.float32)
    score, best = cm.outline_coverage(t, m)
    assert score == pytest.approx(1.0) and best == [0, 1]
    assert cm.outline_coverage(np.zeros((0, 3)), m) == (None, [])
    assert cm.shortlist(np.array([1, 0, 0], dtype=np.float32), m, 2)[0] == 0
    assert cm.shortlist(np.array([1, 0, 0], dtype=np.float32), np.zeros((0, 3)), 2) == []


# ---------------------------------------------------------------- access
@pytest.mark.parametrize("path", ["/api/courses/{c}/profile", "/api/courses/{c}/matches"])
def test_read_access_by_role(env, path):
    assert env["f1"].get(path.format(c=env["c201"])).status_code == 200
    assert env["admin"].get(path.format(c=env["c201"])).status_code == 200
    assert env["f2"].get(path.format(c=env["c201"])).status_code == 403          # not their course
    assert env["stu1"].get(path.format(c=env["c201"])).status_code == 403
    assert env["anon"].get(path.format(c=env["c201"])).status_code == 401
    assert env["admin"].get(path.format(c=999999)).status_code == 404


def test_auto_match_access(env):
    assert env["f2"].post(f"/api/courses/{env['c201']}/auto-match", {}).status_code == 403
    assert env["stu1"].post(f"/api/courses/{env['c201']}/auto-match", {}).status_code == 403
    assert env["admin"].post("/api/courses/999999/auto-match", {}).status_code == 404


# ---------------------------------------------------------------- description and picture
def test_description(env):
    r = env["f1"].patch(f"/api/courses/{env['c201']}/profile", {"description": "  Stacks,   heaps and hashing  "})
    assert r.status_code == 200 and r.get_json()["item"]["description"] == "Stacks, heaps and hashing"
    assert env["f1"].patch(f"/api/courses/{env['c201']}/profile", {"description": "x" * 4001}).status_code == 400
    assert env["f1"].patch(f"/api/courses/{env['c201']}/profile", {"description": 5}).status_code == 400
    assert env["f1"].patch(f"/api/courses/{env['c201']}/profile", {"title": "no"}).status_code == 400
    assert env["f2"].patch(f"/api/courses/{env['c201']}/profile", {"description": "x"}).status_code == 403


def test_picture_upload_validation_and_delete(env):
    f1, c = env["f1"], env["c201"]
    assert f1.upload(f"/api/courses/{c}/image", b"not an image", "x.png").status_code == 400
    assert f1.upload(f"/api/courses/{c}/image", png_bytes(), "x.gif").status_code == 400
    assert env["f2"].upload(f"/api/courses/{c}/image", png_bytes(), "x.png").status_code == 403
    r = f1.upload(f"/api/courses/{c}/image", png_bytes(), "pic.png")
    assert r.status_code == 201 and r.get_json()["item"]["has_image"] is True
    got = f1.get(f"/api/courses/{c}/image")
    assert got.status_code == 200 and got.data.startswith(b"\x89PNG")
    files = list((env["db_path"].parent / "uploads" / "course-images").iterdir())
    assert len(files) == 1
    f1.upload(f"/api/courses/{c}/image", png_bytes(), "pic2.png")             # replacing removes the old file
    assert len(list((env["db_path"].parent / "uploads" / "course-images").iterdir())) == 1
    assert f1.delete(f"/api/courses/{c}/image").status_code == 200
    assert f1.get(f"/api/courses/{c}/image").status_code == 404
    assert f1.delete(f"/api/courses/{c}/image").status_code == 404


# ---------------------------------------------------------------- auto match
def test_auto_match_ranks_the_outline_that_covers_the_topics(env):
    f1, c = env["f1"], env["c201"]
    f1.patch(f"/api/courses/{c}/profile", {"description": "Data structures: stacks, queues, trees, heaps, hashing"})
    r = f1.post(f"/api/courses/{c}/auto-match", {})
    assert r.status_code == 201
    d = r.get_json()
    assert d["topics_used"] > 0 and d["compared"] == 3 and d["picture_used"] is False
    assert any("picture" in n for n in d["notes"])
    top = d["matches"][0]
    assert top["nptel_course_id"] == env["ds"] and top["status"] == "suggested" and top["source"] == "auto"
    assert top["outline_score"] is not None and top["image_score"] is None and top["evidence"]["weeks"]
    assert top["score"] > next(m["score"] for m in d["matches"] if m["nptel_course_id"] == env["db"])


def test_picture_is_used_when_present(env):
    f1, c = env["f1"], env["c201"]
    f1.upload(f"/api/courses/{c}/image", png_bytes(), "pic.png")
    d = f1.post(f"/api/courses/{c}/auto-match", {}).get_json()
    assert d["picture_used"] is True and all(m["image_score"] is not None for m in d["matches"])


def test_no_approved_syllabus_uses_title_and_description(env):
    d = env["f2"].post(f"/api/courses/{env['c301']}/auto-match", {}).get_json()
    assert d["topics_used"] == 0 and any("No approved syllabus" in n for n in d["notes"])
    assert all(m["outline_score"] is None for m in d["matches"])


def test_no_external_courses(env):
    c = connect(env["db_path"])
    c.execute("UPDATE nptel_courses SET hidden = 1")
    c.commit()
    r = env["f1"].post(f"/api/courses/{env['c201']}/auto-match", {})
    assert r.status_code == 409 and "catalogue" in r.get_json()["error"]


def test_keep_remove_and_rerun_respects_decisions(env):
    f1, c = env["f1"], env["c201"]
    d = f1.post(f"/api/courses/{c}/auto-match", {}).get_json()
    by = {m["nptel_course_id"]: m["id"] for m in d["matches"]}
    assert f1.patch(f"/api/course-matches/{by[env['ds']]}", {"status": "kept"}).get_json()["item"]["status"] == "kept"
    assert f1.patch(f"/api/course-matches/{by[env['db']]}", {"status": "removed"}).status_code == 200
    assert f1.patch(f"/api/course-matches/{by[env['db']]}", {"status": "maybe"}).status_code == 400
    assert env["f2"].patch(f"/api/course-matches/{by[env['ds']]}", {"status": "removed"}).status_code == 403
    assert f1.patch("/api/course-matches/999999", {"status": "kept"}).status_code == 404
    again = {m["nptel_course_id"]: m for m in f1.post(f"/api/courses/{c}/auto-match", {}).get_json()["matches"]}
    assert again[env["ds"]]["status"] == "kept" and again[env["db"]]["status"] == "removed"   # decisions kept


def test_manual_add(env):
    f1, c = env["f1"], env["c201"]
    r = f1.post(f"/api/courses/{c}/matches", {"nptel_course_id": env["db"]})
    assert r.status_code == 201 and r.get_json()["items"][0]["source"] == "manual"
    assert f1.post(f"/api/courses/{c}/matches", {"nptel_course_id": 999999}).status_code == 400
    assert f1.post(f"/api/courses/{c}/matches", {"nptel_course_id": "x"}).status_code == 400
    assert env["f2"].post(f"/api/courses/{c}/matches", {"nptel_course_id": env["db"]}).status_code == 403


def test_activity_logged(env):
    env["f1"].post(f"/api/courses/{env['c201']}/auto-match", {})
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM activity_log WHERE action = 'course_auto_match'").fetchone()[0] == 1


# ---------------------------------------------------------------- faculty adds a course
def test_faculty_adds_own_course(env):
    f2 = env["f2"]
    body = {"code": "FXNEW1", "title": "Fixture: New Elective", "credits": 3, "description": "Graphs", "period_id": env["p2"]}
    r = f2.post("/api/faculty/me/courses", body)
    assert r.status_code == 201
    cid = r.get_json()["id"]
    assert f2.get(f"/api/courses/{cid}/profile").status_code == 200              # assigned to them
    assert env["f1"].get(f"/api/courses/{cid}/profile").status_code == 403
    me = f2.get("/api/faculty/me").get_json()["item"]
    assert any(c["course_id"] == cid for c in me["courses"])
    assert f2.post("/api/faculty/me/courses", body).status_code == 409             # duplicate code
    for bad in ({**body, "code": "X2", "period_id": 999999}, {**body, "code": ""}, {**body, "code": "X3", "credits": -1},
                {**body, "code": "X4", "extra": 1}):
        assert f2.post("/api/faculty/me/courses", bad).status_code == 400
    assert env["admin"].post("/api/faculty/me/courses", body).status_code == 403
    assert env["stu1"].post("/api/faculty/me/courses", body).status_code == 403


# ---------------------------------------------------------------- manual entry of a new online course (Courses page)
def test_manual_entry_of_a_new_online_course_is_saved_and_kept(env):
    r = env["admin"].post(f"/api/courses/{env['c201']}/matches", {"new_course": {
        "title": "Hand-entered algorithms course", "external_id": "noc99-cs01", "institute": "IIT Somewhere",
        "url": "https://nptel.ac.in/courses/106000001", "duration_weeks": 8, "description": "Sorting and graphs."}})
    assert r.status_code == 201, r.get_json()
    kept = [m for m in r.get_json()["items"] if m["external_id"] == "noc99-cs01"]
    assert len(kept) == 1 and kept[0]["status"] == "kept" and kept[0]["source"] == "manual"
    c = connect(env["db_path"])
    row = c.execute("SELECT source, is_verified, description FROM nptel_courses WHERE external_id = 'noc99-cs01'").fetchone()
    c.close()
    assert tuple(row) == ("manual", 0, "Sorting and graphs.")       # a person's entry, not yet verified
    # entering the same NPTEL ID again reuses the course instead of making a copy
    r = env["f1"].post(f"/api/courses/{env['c201']}/matches", {"new_course": {"title": "Again", "external_id": "NOC99-CS01"}})
    assert r.status_code == 201
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM nptel_courses WHERE external_id = 'noc99-cs01'").fetchone()[0] == 1
    c.close()


@pytest.mark.parametrize("new,field", [({}, "title"), ({"title": "x", "url": "ftp://bad"}, "url"),
                                       ({"title": "x", "duration_weeks": 99}, "duration_weeks"),
                                       ({"title": "x", "description": 5}, "description")])
def test_manual_entry_validation(env, new, field):
    r = env["admin"].post(f"/api/courses/{env['c201']}/matches", {"new_course": new})
    assert r.status_code == 400 and r.get_json().get("field") == field, r.get_json()


def test_manual_entry_access(env):
    body = {"new_course": {"title": "Not allowed"}}
    assert env["f2"].post(f"/api/courses/{env['c201']}/matches", body).status_code == 403
    assert env["stu1"].post(f"/api/courses/{env['c201']}/matches", body).status_code == 403
    c = connect(env["db_path"])
    assert c.execute("SELECT COUNT(*) FROM nptel_courses WHERE title = 'Not allowed'").fetchone()[0] == 0
    c.close()
