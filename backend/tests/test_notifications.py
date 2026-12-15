"""Notifications, messages and tickets (backend/services/notification_service.py). Fixture world."""
import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    uid = {u: c.execute("SELECT id FROM users WHERE username = ?", (u,)).fetchone()[0]
           for u in ("fx_admin", "fx_faculty1", "fx_faculty2", "fx_student1", "fx_student2")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    return {"uid": uid, "db_path": db_path, "app": app,
            "admin": Api(sign_in(app, "fx_admin", SPW)), "f1": Api(sign_in(app, "fx_faculty1", SPW)),
            "f2": Api(sign_in(app, "fx_faculty2", SPW)), "s1": Api(sign_in(app, "fx_student1", SPW)),
            "s2": Api(sign_in(app, "fx_student2", SPW)), "anon": Api(app.test_client())}


def _send(env, who, to, kind="message", subject="Hello", body="Some text"):
    return env[who].post("/api/notifications", {"recipient_id": env["uid"][to], "kind": kind, "subject": subject, "body": body})


def test_anonymous_is_refused_everywhere(env):
    a = env["anon"]
    assert a.get("/api/notifications").status_code == 401
    assert a.get("/api/notifications/unread-count").status_code == 401
    assert a.get("/api/notifications/recipients?q=fi").status_code == 401
    assert a.post("/api/notifications", {}).status_code in (401, 403)


def test_empty_inbox(env):
    r = env["admin"].get("/api/notifications")
    assert r.status_code == 200 and r.get_json() == {"items": [], "unread": 0}


def test_message_anyone_to_anyone_and_unread_count(env):
    r = _send(env, "s1", "fx_admin", subject="Timetable", body="When is the lab?")
    assert r.status_code == 201, r.get_json()
    mid = r.get_json()["id"]
    assert env["admin"].get("/api/notifications/unread-count").get_json() == {"unread": 1}
    items = env["admin"].get("/api/notifications").get_json()["items"]
    assert len(items) == 1 and items[0]["kind"] == "message" and items[0]["direction"] == "received" and items[0]["unread"] == 1
    sent = env["s1"].get("/api/notifications").get_json()["items"]
    assert sent[0]["direction"] == "sent" and sent[0]["unread"] == 0
    # reading marks it read for the recipient only
    assert env["admin"].post(f"/api/notifications/{mid}/read").get_json() == {"marked": 1, "unread": 0}
    # reply goes back to the sender
    r = env["admin"].post(f"/api/notifications/{mid}/reply", {"body": "Tuesday."})
    assert r.status_code == 201 and len(r.get_json()["messages"]) == 2
    assert env["s1"].get("/api/notifications/unread-count").get_json()["unread"] == 1


def test_student_ticket_to_faculty_allowed_but_not_to_admin(env):
    r = _send(env, "s1", "fx_faculty1", kind="ticket", subject="Please change my course")
    assert r.status_code == 201, r.get_json()
    assert r.get_json()["item"]["ticket_status"] == "open"
    r = _send(env, "s1", "fx_admin", kind="ticket")
    assert r.status_code == 403 and "faculty only" in r.get_json()["error"]
    # nothing was stored for the refused ticket
    assert env["admin"].get("/api/notifications").get_json()["items"] == []


def test_faculty_ticket_to_admin_and_admin_cannot_raise_tickets(env):
    assert _send(env, "f1", "fx_admin", kind="ticket").status_code == 201
    assert _send(env, "f1", "fx_faculty2", kind="ticket").status_code == 201
    assert _send(env, "admin", "fx_faculty1", kind="ticket").status_code == 403
    assert _send(env, "f1", "fx_student1", kind="ticket").status_code == 403


def test_only_the_ticket_recipient_resolves_it_and_the_sender_is_told(env):
    tid = _send(env, "f1", "fx_admin", kind="ticket", subject="Add a subject").get_json()["id"]
    assert env["f1"].post(f"/api/notifications/{tid}/status", {"status": "resolved"}).status_code == 403
    r = env["admin"].post(f"/api/notifications/{tid}/status", {"status": "resolved"})
    assert r.status_code == 200 and r.get_json()["item"]["ticket_status"] == "resolved"
    notices = env["f1"].get("/api/notifications?kind=notice").get_json()["items"]
    assert len(notices) == 1 and "resolved" in notices[0]["subject"] and notices[0]["sender_name"] == "DeepLearnEdu"
    assert env["admin"].post(f"/api/notifications/{tid}/status", {"status": "maybe"}).status_code == 400
    mid = _send(env, "f1", "fx_admin").get_json()["id"]
    assert env["admin"].post(f"/api/notifications/{mid}/status", {"status": "resolved"}).status_code == 409


def test_outsiders_cannot_read_or_reply(env):
    mid = _send(env, "s1", "fx_faculty1").get_json()["id"]
    for who in ("s2", "f2", "admin"):
        assert env[who].get(f"/api/notifications/{mid}").status_code == 404
        assert env[who].post(f"/api/notifications/{mid}/reply", {"body": "x"}).status_code == 404
        assert env[who].post(f"/api/notifications/{mid}/read").status_code == 404
    assert env["s1"].get("/api/notifications/999999").status_code == 404


@pytest.mark.parametrize("body,field", [
    ({"kind": "message", "subject": "s", "body": "b"}, "recipient_id"),
    ({"recipient_id": "x", "subject": "s", "body": "b"}, "recipient_id"),
    ({"recipient_id": 999999, "subject": "s", "body": "b"}, "recipient_id"),
    ({"recipient_id": None, "kind": "fax", "subject": "s", "body": "b"}, "kind"),
    ({"subject": " ", "body": "b"}, "subject"),
    ({"subject": "s", "body": ""}, "body"),
    ({"subject": "s" * 201, "body": "b"}, "subject"),
    ({"subject": "s", "body": "b" * 4001}, "body"),
])
def test_invalid_input(env, body, field):
    if field != "recipient_id" or body.get("recipient_id", 0) is None:
        body = {**body, "recipient_id": env["uid"]["fx_faculty1"]}
    r = env["s1"].post("/api/notifications", body)
    assert r.status_code == 400 and r.get_json()["field"] == field, r.get_json()


def test_cannot_message_yourself_or_a_switched_off_account(env):
    assert _send(env, "s1", "fx_student1").status_code == 400
    c = connect(env["db_path"])
    c.execute("UPDATE users SET is_active = 0 WHERE id = ?", (env["uid"]["fx_faculty2"],))
    c.close()
    assert _send(env, "s1", "fx_faculty2").status_code == 400


def test_recipient_search(env):
    d = env["s1"].get("/api/notifications/recipients?q=Fixture").get_json()
    roles = {i["role"] for i in d["items"]}
    assert roles == {"admin", "faculty", "student"}
    assert all(i["id"] != env["uid"]["fx_student1"] for i in d["items"])
    assert {i["role"]: i["can_ticket"] for i in d["items"] if i["role"] != "student"} == {"admin": False, "faculty": True}
    assert env["s1"].get("/api/notifications/recipients?q=F").get_json()["items"] == []
    by_usn = env["f1"].get("/api/notifications/recipients?q=FX-0002").get_json()["items"]
    assert [i["detail"] for i in by_usn] == ["FX-0002"]


def test_read_all(env):
    _send(env, "s1", "fx_faculty1")
    _send(env, "s2", "fx_faculty1")
    assert env["f1"].post("/api/notifications/read-all").get_json() == {"marked": 2}
    assert env["f1"].get("/api/notifications/unread-count").get_json() == {"unread": 0}


def test_notices_cannot_be_answered(env):
    c = connect(env["db_path"])
    from backend.services import notification_service as svc
    nid = svc.notify(c, env["uid"]["fx_student1"], "Hi", "From the app", key="t:1")
    assert svc.notify(c, env["uid"]["fx_student1"], "Hi", "Again", key="t:1") is None
    c.close()
    d = env["s1"].get(f"/api/notifications/{nid}").get_json()
    assert d["can_reply"] is False
    assert env["s1"].post(f"/api/notifications/{nid}/reply", {"body": "ok"}).status_code == 409


# ---------------------------------------------------------------- Minor Degree notices
def test_minor_degree_notify_is_admin_only(env):
    for who in ("f1", "s1"):
        assert env[who].post("/api/minor-degree/notify").status_code == 403
    assert env["anon"].post("/api/minor-degree/notify").status_code in (401, 403)


def test_minor_degree_notice_sent_once_to_qualifying_students(env):
    c = connect(env["db_path"])
    assert env["admin"].post("/api/minor-degree/notify").get_json()["qualify"] == 0     # all in semester 3: too early
    c.execute("UPDATE students SET current_semester = 4")     # VTU: registration from the 4th semester
    c.close()
    d = env["admin"].post("/api/minor-degree/notify").get_json()
    # students 1 and 2 meet every rule; student 3 has a backlog and no CGPA (insufficient data): no notice
    assert d == {"checked": 3, "qualify": 2, "sent": 2, "rule_set": "VTU Minor Degree eligibility (automatic)"}
    assert env["admin"].post("/api/minor-degree/notify").get_json()["sent"] == 0          # never twice
    items = env["s2"].get("/api/notifications").get_json()["items"]
    assert [i["subject"] for i in items] == ["You qualify for a Minor Degree"]
    assert items[0]["link"] == "/student/index.html#minor-degree"


def test_student_gets_minor_degree_notice_when_they_qualify(env):
    assert env["s1"].get("/api/notifications").get_json()["items"] == []      # semester 3: not yet
    c = connect(env["db_path"])
    c.execute("UPDATE students SET current_semester = 4 WHERE roll_no = 'FX-0001'")
    c.close()
    assert env["s1"].get("/api/notifications/unread-count").get_json() == {"unread": 1}
    items = env["s1"].get("/api/notifications").get_json()["items"]
    assert len(items) == 1 and items[0]["kind"] == "notice" and items[0]["sender_name"] == "DeepLearnEdu"
