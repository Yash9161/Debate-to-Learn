"""Admin → Advanced settings (backend/services/advanced_service.py)."""
import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, make_app, sign_in

SPW = "fixture-pass-123"
URL = "/api/admin/advanced-settings"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    c.close()
    app = make_app(db_path)
    return {"db_path": db_path, "admin": Api(sign_in(app, "fx_admin", SPW)), "f1": Api(sign_in(app, "fx_faculty1", SPW)),
            "stu": Api(sign_in(app, "fx_student1", SPW)), "anon": Api(app.test_client())}


def _value(env, key):
    return next(i["value"] for i in env["admin"].get(URL).get_json()["items"] if i["key"] == key)


def test_lists_grouped_settings(env):
    items = env["admin"].get(URL).get_json()["items"]
    keys = {i["key"] for i in items}
    assert "v2.weight.gap_coverage" in keys and "v2.ranker.min_decisions" in keys and "course_match.top_n" in keys
    gap = next(i for i in items if i["key"] == "v2.weight.gap_coverage")
    assert gap["value"] == 0.3 and gap["min"] == 0 and gap["max"] == 1 and gap["group"].startswith("Ranking weights")


def test_update_and_log(env):
    r = env["admin"].patch(URL, {"values": {"v2.weight.gap_coverage": 0.4, "v2.ranker.min_decisions": 40, "course_match.top_n": 5}})
    assert r.status_code == 200, r.get_json()
    assert _value(env, "v2.weight.gap_coverage") == 0.4 and _value(env, "v2.ranker.min_decisions") == 40
    c = connect(env["db_path"])
    row = c.execute("SELECT details_json FROM activity_log WHERE action = 'advanced_settings_changed'").fetchone()
    assert '"v2.weight.gap_coverage"' in row[0] and "course_match.top_n" not in row[0]      # unchanged values are not logged
    c.close()
    # the learned-ranker status follows the new minimum
    assert env["admin"].get("/api/v2/ranker").get_json()["needed"] == 40


@pytest.mark.parametrize("values", [
    {"v2.weight.gap_coverage": 1.5}, {"v2.weight.gap_coverage": -0.1}, {"v2.weight.gap_coverage": "0.3"},
    {"v2.weight.gap_coverage": True}, {"v2.ranker.min_decisions": 5}, {"v2.ranker.min_decisions": 30.5},
    {"users.secret": 1}, {},
    {f"v2.weight.{k}": 0 for k in ("topic_match", "gap_coverage", "prereq_readiness", "video_match", "trend_urgency", "faculty_priority")},
])
def test_invalid_values(env, values):
    assert env["admin"].patch(URL, {"values": values}).status_code == 400
    assert _value(env, "v2.weight.gap_coverage") == 0.3


def test_roles(env):
    for who, code in (("f1", 403), ("stu", 403), ("anon", 401)):
        assert env[who].get(URL).status_code == code
        assert env[who].patch(URL, {"values": {"v2.weight.gap_coverage": 0.5}}).status_code in (code, 403)
