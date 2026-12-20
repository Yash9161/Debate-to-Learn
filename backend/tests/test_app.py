from pathlib import Path

from backend.config import PROJECT_ROOT, Config, resolve_path
from backend.tests.conftest import TEST_PASSWORD, make_app


def test_health_on_fresh_database(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    db = body["database"]
    assert db["initialized"] is True
    from backend.database.migrate import discover
    assert db["schema_version"] == discover()[-1].version
    assert db["pending_migrations"] == []
    assert db["foreign_keys"] is True and db["journal_mode"] == "wal"
    assert "sample_data_present" not in db


def test_health_when_database_missing_does_not_create_it(tmp_path):
    missing = tmp_path / "nope.db"
    res = make_app(missing).test_client().get("/api/health")
    assert res.status_code == 503
    body = res.get_json()
    assert body["database"]["initialized"] is False
    assert "init_db" in body["database"]["message"]
    assert not missing.exists()


def test_unknown_api_route_returns_json_404(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404
    assert res.is_json and res.get_json()["code"] == "not_found"


def test_unexpected_error_hides_stack_trace(db_path):
    app = make_app(db_path)

    @app.get("/api/_boom")
    def boom():
        raise ValueError("secret internal detail")

    res = app.test_client().get("/api/_boom")
    assert res.status_code == 500
    text = res.get_data(as_text=True)
    assert "Traceback" not in text and "secret internal detail" not in text
    assert res.get_json()["code"] == "internal_error"


def test_index_page_served(client):
    res = client.get("/")
    assert res.status_code == 200 and b"DeepLearnEdu" in res.data


def test_static_path_traversal_blocked(client):
    for path in ["/../CLAUDE.md", "/..%2fCLAUDE.md", "/css/../../backend/config.py"]:
        assert client.get(path).status_code == 404, path


def test_config_paths_are_relative_to_project_root():
    assert resolve_path("database/x.db") == (PROJECT_ROOT / "database" / "x.db").resolve()
    cfg = Config()
    assert Path(cfg.DATABASE_PATH).is_relative_to(PROJECT_ROOT) or Path(cfg.DATABASE_PATH).is_absolute()
    assert cfg.SESSION_COOKIE_HTTPONLY is True and cfg.SESSION_COOKIE_SAMESITE == "Lax"


def test_no_hardcoded_secret_key(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    a, b = Config(), Config()
    assert a.SECRET_KEY_IS_EPHEMERAL and a.SECRET_KEY != b.SECRET_KEY


def test_demo_notice_is_off_by_default_and_shown_when_configured(db_path):
    assert make_app(db_path).test_client().get("/api/auth/me").get_json()["demo_notice"] is None
    app = make_app(db_path, DEMO_NOTICE="Demo data: the student and marks are fictional")
    assert app.test_client().get("/api/auth/me").get_json()["demo_notice"] == "Demo data: the student and marks are fictional"


def test_retired_v1_page_redirects_to_its_replacement(app3):
    r = app3.test_client().get("/faculty/recommendations.html")
    assert r.status_code == 302 and r.headers["Location"].endswith("/faculty/run.html")
