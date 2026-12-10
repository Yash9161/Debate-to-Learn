import io
import json
import re

import pytest
from flask import jsonify
from werkzeug.security import check_password_hash

from backend.database.db import connect
from backend.services.audit_service import log_event
from backend.services.auth_service import AuthError, create_user
from backend.tests.conftest import TEST_PASSWORD, make_app
from backend.utils.security import role_required

PW = "Correct-horse-1"
USERS = {"admin1": "admin", "fac1": "faculty", "stu1": "student"}


@pytest.fixture
def app(db_path):
    c = connect(db_path)
    for username, role in USERS.items():
        create_user(c, username=username, password=PW, role=role, full_name=f"{role} user")
    c.close()
    app = make_app(db_path)

    @app.get("/api/_test/faculty-only")
    @role_required("faculty")
    def faculty_only():
        return jsonify(ok=True)

    @app.get("/api/_test/student-or-admin")
    @role_required("student", "admin")
    def student_or_admin():
        return jsonify(ok=True)

    return app


def new_client(app, ip="10.0.0.1"):
    client = app.test_client()
    client.environ_base["REMOTE_ADDR"] = ip
    return client


@pytest.fixture
def anon(app):
    return new_client(app)


def token(client):
    return client.get("/api/auth/me").get_json()["csrf_token"]


def login(client, username, password=PW):
    return client.post("/api/auth/login", json={"username": username, "password": password},
                       headers={"X-CSRF-Token": token(client)})


def signed_in(app, username):
    c = new_client(app)
    assert login(c, username).status_code == 200
    return c


def post(client, path, body=None):
    return client.post(path, json=body or {}, headers={"X-CSRF-Token": token(client)})


def actions(db_path):
    c = connect(db_path)
    rows = [dict(r) for r in c.execute("SELECT action, user_id, details_json FROM activity_log ORDER BY id")]
    c.close()
    return rows


# ---------------------------------------------------------------- login
def test_me_anonymous_returns_csrf_token(anon):
    body = anon.get("/api/auth/me").get_json()
    assert body["authenticated"] is False and body["user"] is None and len(body["csrf_token"]) > 20


def test_login_success(anon, db_path):
    res = login(anon, "stu1")
    assert res.status_code == 200
    user = res.get_json()["user"]
    assert user["role"] == "student" and user["home"] == "/student/index.html"
    assert "password_hash" not in json.dumps(res.get_json())
    me = anon.get("/api/auth/me").get_json()
    assert me["authenticated"] and me["user"]["username"] == "stu1"
    assert any(a["action"] == "login_success" for a in actions(db_path))


@pytest.mark.parametrize("username, password", [("stu1", "wrong-password"), ("nobody", PW)])
def test_login_failure_is_generic_and_logged(anon, db_path, username, password):
    res = login(anon, username, password)
    assert res.status_code == 401
    assert res.get_json()["error"] == "Invalid username or password."
    failed = [a for a in actions(db_path) if a["action"] == "login_failed"]
    assert failed and "password" not in (failed[-1]["details_json"] or "").replace('"reason": "bad_password"', "")
    assert anon.get("/api/auth/me").get_json()["authenticated"] is False


def test_login_requires_csrf(anon):
    anon.get("/api/auth/me")
    res = anon.post("/api/auth/login", json={"username": "stu1", "password": PW})
    assert res.status_code == 403 and res.get_json()["code"] == "csrf_failed"
    res = anon.post("/api/auth/login", json={"username": "stu1", "password": PW},
                    headers={"X-CSRF-Token": "forged"})
    assert res.status_code == 403


@pytest.mark.parametrize("kwargs", [
    {"data": "username=stu1&password=x", "content_type": "application/x-www-form-urlencoded"},
    {"json": ["stu1", PW]},
    {"json": {"username": "stu1"}},
    {"json": {"username": 5, "password": PW}},
])
def test_login_rejects_malformed_bodies(anon, kwargs):
    res = anon.post("/api/auth/login", headers={"X-CSRF-Token": token(anon)}, **kwargs)
    assert res.status_code == 400


def test_overlong_credentials_rejected(anon):
    assert login(anon, "x" * 65).status_code == 400
    assert login(anon, "stu1", "p" * 129).status_code == 400


def test_session_cookie_rotates_and_flags(anon):
    anon.get("/api/auth/me")
    before_cookie = anon.get_cookie("dle_session").value
    before_token = token(anon)
    res = login(anon, "stu1")
    set_cookie = res.headers.get("Set-Cookie", "")
    assert "HttpOnly" in set_cookie and "SameSite=Lax" in set_cookie
    assert anon.get_cookie("dle_session").value != before_cookie
    assert res.get_json()["csrf_token"] != before_token


# ---------------------------------------------------------------- rate limiting
def test_lockout_after_max_failures(anon, db_path):
    for _ in range(5):
        assert login(anon, "stu1", "bad-password").status_code == 401
    res = login(anon, "stu1")  # correct password, but locked
    assert res.status_code == 429 and res.get_json()["code"] == "too_many_attempts"
    assert any(a["action"] == "login_blocked" for a in actions(db_path))


def test_old_failures_outside_window_do_not_count(anon, db_path):
    c = connect(db_path)
    for _ in range(10):
        c.execute("INSERT INTO login_attempts (username, ip_address, success, attempted_at) "
                  "VALUES ('stu1', '10.0.0.1', 0, strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-16 minutes'))")
    c.close()
    assert login(anon, "stu1").status_code == 200


def test_successful_login_resets_user_failure_count(app):
    c = new_client(app)
    for _ in range(4):
        login(c, "stu1", "bad-password")
    assert login(c, "stu1").status_code == 200
    c2 = new_client(app, "10.0.0.2")
    for _ in range(4):
        login(c2, "stu1", "bad-password")
    assert login(c2, "stu1").status_code == 200


def test_ip_limit_across_usernames(app):
    c = new_client(app, "10.9.9.9")
    for i in range(20):
        login(c, f"ghost{i}", "bad-password")
    assert login(c, "fac1").status_code == 429
    assert login(new_client(app, "10.9.9.10"), "fac1").status_code == 200


# ---------------------------------------------------------------- account state & session invalidation
def test_inactive_user_cannot_login_and_is_signed_out(app, db_path):
    client = signed_in(app, "stu1")
    c = connect(db_path)
    c.execute("UPDATE users SET is_active = 0 WHERE username = 'stu1'")
    c.close()
    assert client.get("/api/auth/me").get_json()["authenticated"] is False
    assert login(new_client(app), "stu1").status_code == 401


def test_user_without_password_cannot_login(app, db_path):
    c = connect(db_path)
    c.execute("INSERT INTO users (username, role, full_name) VALUES ('nopw', 'student', 'No PW')")
    c.close()
    assert login(new_client(app), "nopw", "anything-here").status_code == 401


def test_role_change_invalidates_session(app, db_path):
    client = signed_in(app, "fac1")
    c = connect(db_path)
    c.execute("UPDATE users SET role = 'admin' WHERE username = 'fac1'")
    c.close()
    assert client.get("/api/auth/me").get_json()["authenticated"] is False
    assert client.get("/api/admin/audit-log").status_code == 401


def test_logout_requires_csrf_and_revokes_cookie(app):
    client = signed_in(app, "stu1")
    assert client.post("/api/auth/logout").status_code == 403
    stolen = client.get_cookie("dle_session").value
    assert post(client, "/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").get_json()["authenticated"] is False
    replay = new_client(app)
    replay.set_cookie("dle_session", stolen)
    assert replay.get("/api/auth/me").get_json()["authenticated"] is False


def test_logout_requires_login(anon):
    assert post(anon, "/api/auth/logout").status_code == 401


# ---------------------------------------------------------------- change password
@pytest.mark.parametrize("current, new, code", [
    ("wrong-current", "Another-pass-9", "wrong_password"),
    (PW, "short", "weak_password"),
    (PW, "my-stu1-password", "weak_password"),
    (PW, PW, "weak_password"),
    (PW, "x" * 129, "invalid_request"),
])
def test_change_password_rejections(app, current, new, code):
    client = signed_in(app, "stu1")
    res = post(client, "/api/auth/change-password", {"current_password": current, "new_password": new})
    assert res.status_code == 400 and res.get_json()["code"] == code


def test_change_password_success_signs_out_other_sessions(app, db_path):
    a = signed_in(app, "stu1")
    b = signed_in(app, "stu1")
    res = post(a, "/api/auth/change-password", {"current_password": PW, "new_password": "Brand-new-pass-7"})
    assert res.status_code == 200
    assert a.get("/api/auth/me").get_json()["authenticated"] is True
    assert b.get("/api/auth/me").get_json()["authenticated"] is False
    assert login(new_client(app, "10.1.1.1"), "stu1", PW).status_code == 401
    assert login(new_client(app, "10.1.1.2"), "stu1", "Brand-new-pass-7").status_code == 200
    assert "password_changed" in [x["action"] for x in actions(db_path)]


# ---------------------------------------------------------------- authorization
@pytest.mark.parametrize("path, allowed", [
    ("/api/admin/audit-log", {"admin"}),
    ("/api/_test/faculty-only", {"faculty"}),
    ("/api/_test/student-or-admin", {"student", "admin"}),
])
def test_role_matrix(app, path, allowed):
    assert new_client(app).get(path).status_code == 401
    for username, role in USERS.items():
        status = signed_in(app, username).get(path).status_code
        assert status == (200 if role in allowed else 403), (path, role, status)


def test_authorization_denied_is_logged(app, db_path):
    signed_in(app, "stu1").get("/api/admin/audit-log")
    denied = [a for a in actions(db_path) if a["action"] == "authorization_denied"]
    assert denied and "/api/admin/audit-log" in denied[-1]["details_json"]


def test_every_api_route_declares_access(app):
    """Guards future phases: each /api view must be @public, @login_required or @role_required."""
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith("/api/"):
            continue
        view = app.view_functions[rule.endpoint]
        assert getattr(view, "_public", False) or getattr(view, "_auth_required", False), rule.rule


def test_every_protected_route_rejects_anonymous(app):
    client = new_client(app)
    for rule in app.url_map.iter_rules():
        view = app.view_functions[rule.endpoint]
        if rule.rule.startswith("/api/") and getattr(view, "_auth_required", False):
            url = re.sub(r"<[^>]+>", "1", rule.rule)
            for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
                headers = {} if method == "GET" else {"X-CSRF-Token": token(client)}
                status = client.open(url, method=method, headers=headers, json={}).status_code
                assert status == 401, (method, url, status)


def test_role_required_validates_roles():
    with pytest.raises(ValueError):
        role_required("superuser")
    with pytest.raises(ValueError):
        role_required()


# ---------------------------------------------------------------- role pages (defense in depth)
@pytest.mark.parametrize("path", ["/admin/index.html", "/Admin/index.html", "/./admin/index.html",
                                  "/student/../admin/index.html", "/ADMIN/"])
def test_admin_pages_hidden_from_anonymous(anon, path):
    res = anon.get(path)
    assert res.status_code in (302, 404)
    if res.status_code == 302:
        assert res.headers["Location"].endswith("/login.html")


def test_role_pages_redirect_other_roles(app):
    student = signed_in(app, "stu1")
    res = student.get("/admin/index.html")
    assert res.status_code == 302 and res.headers["Location"].endswith("/student/index.html")
    assert student.get("/student/index.html").status_code == 200
    assert signed_in(app, "admin1").get("/admin/index.html").status_code == 200


def test_public_pages_and_assets(anon):
    assert anon.get("/login.html").status_code == 200
    assert anon.get("/assets/vendor/bootstrap-5.3.9/css/bootstrap.min.css").status_code == 200


# ---------------------------------------------------------------- audit log API
def test_audit_log_listing_and_validation(app):
    admin = signed_in(app, "admin1")
    login(new_client(app, "10.2.2.2"), "stu1", "bad-password")
    body = admin.get("/api/admin/audit-log?limit=5").get_json()
    assert body["total"] >= 2 and len(body["items"]) <= 5
    assert "login_failed" in body["actions"]
    filtered = admin.get("/api/admin/audit-log?action=login_failed").get_json()
    assert filtered["items"] and all(i["action"] == "login_failed" for i in filtered["items"])
    text = json.dumps(body)
    assert "password_hash" not in text and "bad-password" not in text and PW not in text
    for bad in ["limit=0", "limit=201", "limit=abc", "offset=-1", "action=" + "x" * 65]:
        assert admin.get("/api/admin/audit-log?" + bad).status_code == 400, bad


def test_log_event_refuses_secret_fields(conn):
    with pytest.raises(ValueError):
        log_event(conn, "x", details={"password": "p"})


# ---------------------------------------------------------------- security headers
def test_security_headers(anon):
    page = anon.get("/login.html")
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    assert page.headers["X-Content-Type-Options"] == "nosniff"
    assert page.headers["X-Frame-Options"] == "DENY"
    assert anon.get("/api/auth/me").headers["Cache-Control"] == "no-store"


# ---------------------------------------------------------------- user creation & CLI
@pytest.mark.parametrize("kwargs, code", [
    ({"username": "ab"}, "invalid_username"),
    ({"username": "bad name"}, "invalid_username"),
    ({"role": "root"}, "invalid_role"),
    ({"full_name": "  "}, "invalid_name"),
    ({"password": "short"}, "weak_password"),
    ({"username": "admin1"}, "username_taken"),
])
def test_create_user_validation(app, db_path, kwargs, code):
    params = {"username": "newuser", "password": "Good-password-1", "role": "student", "full_name": "N"}
    params.update(kwargs)
    c = connect(db_path)
    try:
        with pytest.raises(AuthError) as exc:
            create_user(c, **params)
        assert exc.value.code == code
    finally:
        c.close()


def _run_create_admin(db_path, username, password):
    import importlib.util
    from backend.config import PROJECT_ROOT
    spec = importlib.util.spec_from_file_location("create_admin", PROJECT_ROOT / "database" / "create_admin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.main(["--db", str(db_path), "--username", username, "--full-name", "Head Admin",
                     "--password-stdin"], stdin=io.StringIO(password + "\n"))


def test_create_admin_cli(db_path):
    assert _run_create_admin(db_path, "headadmin", "Strong-admin-pw1") == 0
    c = connect(db_path)
    row = c.execute("SELECT role, password_hash FROM users WHERE username = 'headadmin'").fetchone()
    c.close()
    assert row["role"] == "admin" and check_password_hash(row["password_hash"], "Strong-admin-pw1")
    assert _run_create_admin(db_path, "headadmin", "Strong-admin-pw1") == 1   # duplicate
    assert _run_create_admin(db_path, "otheradmin", "short") == 1            # weak password


def test_create_admin_ignores_a_byte_order_mark_on_piped_passwords(tmp_path):
    """Windows PowerShell puts U+FEFF before piped text; it must not become part of the password."""
    db = tmp_path / "bom.db"
    from backend.database.migrate import apply_migrations
    apply_migrations(db)
    assert _run_create_admin(db, "bomadmin", chr(0xFEFF) + "Strong-admin-pw1") == 0
    assert login(make_app(db).test_client(), "bomadmin", "Strong-admin-pw1").status_code == 200


def test_create_admin_requires_database(tmp_path):
    assert _run_create_admin(tmp_path / "missing.db", "headadmin", "Strong-admin-pw1") == 1


def test_fixture_users_can_sign_in(db_path, world):
    c = connect(db_path)
    world.build(c, TEST_PASSWORD)
    c.close()
    client = make_app(db_path).test_client()
    res = login(client, "fx_admin", TEST_PASSWORD)
    assert res.status_code == 200 and "is_sample" not in res.get_json()["user"]
