"""Who may see which student (backend/services/access.py).

admin sees every student; faculty see only students enrolled in a course they are assigned to teach;
students see only themselves; anonymous callers see nothing. Uses the fictional world fixture only.
"""
import pytest

from backend.database.db import connect
from backend.services import access
from backend.tests.conftest import Api, make_app, sign_in

SPW = "fixture-pass-123"

# Every per-student GET route that must apply the rule.
STUDENT_ROUTES = [
    "/api/students/{sid}/record",
    "/api/students/{sid}/competency",
    "/api/students/{sid}/recommendations",
    "/api/students/{sid}/recommendations/feedback",
    "/api/students/{sid}/minor-degree",
    "/api/students/{sid}/path",
]


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {f"s{i}": q("SELECT id FROM students WHERE roll_no = ?", f"FX-000{i}") for i in (1, 2, 3)}
    ids["c301"] = q("SELECT id FROM courses WHERE code = 'FX301'")
    ids["p2"] = q("SELECT id FROM academic_periods WHERE code = 'FIXTURE-2026-EVEN'")
    c.close()
    app = make_app(db_path)
    return {**ids, "db": db_path, "app": app,
            "f1": Api(sign_in(app, "fx_faculty1", SPW)),   # teaches FX201, which s1-s3 take
            "f2": Api(sign_in(app, "fx_faculty2", SPW)),   # teaches FX301, which nobody takes yet
            "admin": Api(sign_in(app, "fx_admin", SPW)),
            "stu1": Api(sign_in(app, "fx_student1", SPW)),
            "anon": Api(app.test_client())}


def _enrol_s1_in_fx301(env):
    r = env["admin"].post("/api/enrolments", {"student_id": env["s1"], "course_id": env["c301"],
                                              "period_id": env["p2"]})
    assert r.status_code == 201


def _ids(resp):
    return {s["id"] for s in resp.get_json()["items"]}


# ---------------------------------------------------------------- student list
def test_list_admin_sees_everyone(env):
    assert _ids(env["admin"].get("/api/students")) == {env["s1"], env["s2"], env["s3"]}


def test_list_faculty_sees_only_their_students(env):
    assert _ids(env["f1"].get("/api/students")) == {env["s1"], env["s2"], env["s3"]}
    assert _ids(env["f2"].get("/api/students")) == set()          # empty: no one in FX301
    _enrol_s1_in_fx301(env)
    assert _ids(env["f2"].get("/api/students")) == {env["s1"]}


def test_list_filter_still_applies_for_faculty(env):
    _enrol_s1_in_fx301(env)
    assert _ids(env["f2"].get("/api/students?q=FX-0002")) == set()
    assert _ids(env["f2"].get("/api/students?q=FX-0001")) == {env["s1"]}


def test_list_student_and_anonymous_blocked(env):
    assert env["stu1"].get("/api/students").status_code == 403
    assert env["anon"].get("/api/students").status_code == 401


# ---------------------------------------------------------------- per-student routes
@pytest.mark.parametrize("route", STUDENT_ROUTES)
def test_route_rules_for_every_role(env, route):
    s1 = route.format(sid=env["s1"])
    assert env["admin"].get(s1).status_code == 200
    assert env["f1"].get(s1).status_code == 200
    r = env["f2"].get(s1)
    assert r.status_code == 403 and r.get_json()["error"] == access.FORBIDDEN
    assert env["stu1"].get(s1).status_code == 403                  # students use /api/student/me/...
    assert env["anon"].get(s1).status_code == 401
    assert env["admin"].get(route.format(sid=999999)).status_code == 404
    assert env["f1"].get(route.format(sid=999999)).status_code == 404


@pytest.mark.parametrize("route", STUDENT_ROUTES)
def test_faculty_gains_access_once_student_enrols(env, route):
    _enrol_s1_in_fx301(env)
    assert env["f2"].get(route.format(sid=env["s1"])).status_code == 200
    assert env["f2"].get(route.format(sid=env["s2"])).status_code == 403


@pytest.mark.parametrize("route", ["/api/students/{sid}/recommendations/run", "/api/students/{sid}/path/build"])
def test_actions_on_a_student_are_blocked_for_other_faculty(env, route):
    r = env["f2"].post(route.format(sid=env["s1"]), {})
    assert r.status_code == 403
    assert env["f2"].post(route.format(sid=999999), {}).status_code == 404


def test_why_not_blocked_for_other_faculty(env):
    assert env["f2"].get(f"/api/students/{env['s1']}/why-not/999999").status_code == 403   # checked before the course
    assert env["f1"].get(f"/api/students/{env['s1']}/why-not/999999").status_code == 404


# ---------------------------------------------------------------- knowledge graph
def test_kg_hides_students_outside_faculty_courses(env):
    key = f"student:{env['s1']}"
    assert env["admin"].get(f"/api/kg/node?key={key}").status_code == 200
    assert env["f1"].get(f"/api/kg/node?key={key}").status_code == 200
    assert env["f2"].get(f"/api/kg/node?key={key}").status_code == 404
    assert env["f2"].get(f"/api/kg/graph?focus={key}").status_code == 404
    assert env["f2"].get("/api/kg/search?q=FX-000").get_json()["items"] == []
    assert any(h["key"] == key for h in env["f1"].get("/api/kg/search?q=FX-0001").get_json()["items"])


# ---------------------------------------------------------------- service unit
def test_visible_student_ids_by_role(env):
    c = connect(env["db"])
    user = lambda name: c.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()  # noqa: E731
    assert access.visible_student_ids(c, user("fx_admin")) is None
    assert access.visible_student_ids(c, user("fx_faculty2")) == set()
    assert access.visible_student_ids(c, user("fx_student1")) == {env["s1"]}
    c.close()
