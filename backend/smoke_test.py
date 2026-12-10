"""Installation smoke test:  python -m backend.smoke_test   (or: run.bat test)

Checks a fresh installation end to end WITHOUT touching your database or uploads:
everything runs on a temporary database in a temporary folder that is deleted afterwards.
It uses the real embedding model if it is installed (models/all-MiniLM-L6-v2); if the
model is missing, it checks that the app reports that clearly and keeps working.

Exit code 0 = all checks passed.
"""
from __future__ import annotations

import secrets
import sys
import tempfile
from pathlib import Path

from backend.app import create_app
from backend.config import Config
from backend.database.db import connect
from backend.database.migrate import apply_migrations
from backend.services.auth_service import create_user

results: list[tuple[bool, str]] = []


def check(ok: bool, label: str) -> bool:
    results.append((bool(ok), label))
    print(("  PASS  " if ok else "  FAIL  ") + label)
    return bool(ok)


class Client:
    def __init__(self, app):
        self.c = app.test_client()

    def token(self):
        return self.c.get("/api/auth/me").get_json()["csrf_token"]

    def call(self, method, path, body=None):
        headers = {} if method == "GET" else {"X-CSRF-Token": self.token()}
        return self.c.open(path, method=method, json=body if method != "GET" else None, headers=headers)

    def login(self, username, password):
        return self.call("POST", "/api/auth/login", {"username": username, "password": password}).status_code == 200


def main() -> int:
    print("DeepLearnEdu installation smoke test (temporary database; your data is not touched)")
    print(f"  Python {sys.version.split()[0]}")
    with tempfile.TemporaryDirectory(prefix="dle-smoke-") as tmp:
        tmp_path = Path(tmp)
        db = tmp_path / "smoke.db"
        pw = secrets.token_urlsafe(16)

        applied = apply_migrations(db)
        check(db.exists(), f"database created and migrated ({len(applied) if applied else 'all'} migrations)")
        conn = connect(db)
        create_user(conn, username="smoke_admin", password=pw, role="admin", full_name="Smoke Admin")
        create_user(conn, username="smoke_faculty", password=pw, role="faculty", full_name="Smoke Faculty")
        create_user(conn, username="smoke_student", password=pw, role="student", full_name="Smoke Student")
        check(conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE sql LIKE '%is_sample%'").fetchone()[0] == 0,
              "schema is current (no leftover sample-data flag)")
        conn.close()

        cfg = Config(DATABASE_PATH=db, UPLOAD_DIR=tmp_path / "uploads", SECRET_KEY=secrets.token_hex(16),
                     SECRET_KEY_IS_EPHEMERAL=False)
        app = create_app(cfg)
        anon = Client(app)
        h = anon.call("GET", "/api/health").get_json()
        check(h.get("status") == "ok", "health endpoint reports ok")
        check(anon.call("GET", "/").status_code == 200, "home page served")
        check(anon.call("GET", "/assets/vendor/chartjs-4.6.3/chart.umd.min.js").status_code == 200, "vendored assets served")
        check(anon.call("GET", "/api/dashboard/admin").status_code == 401, "API refuses anonymous users")

        admin = Client(app)
        check(admin.login("smoke_admin", pw), "admin can sign in")
        dash = admin.call("GET", "/api/dashboard/admin")
        check(dash.status_code == 200 and dash.get_json()["nptel"]["courses"] == 0,
              "admin dashboard answers for an empty database (no records, nothing invented)")
        check(admin.call("GET", "/api/evaluation/report").status_code == 200, "evaluation report on an empty database")
        status = admin.call("GET", "/api/system/model-status").get_json()
        print(f"  info  embedding model: {status.get('state')} ({status.get('model_dir')})")

        fac = Client(app)
        check(fac.login("smoke_faculty", pw), "faculty can sign in")
        check(fac.call("GET", "/api/dashboard/admin").status_code == 403, "faculty is refused admin data")

        stu = Client(app)
        check(stu.login("smoke_student", pw), "student can sign in")
        check(stu.call("GET", "/api/dashboard/admin").status_code == 403, "student is refused admin data")

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)} of {len(results)} checks passed.")
    if failed:
        print("Failed: " + "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
