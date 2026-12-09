"""Installation smoke test:  python -m backend.smoke_test   (or: run.bat test)

Checks a fresh installation end to end WITHOUT touching your database or uploads:
everything runs on a temporary database in a temporary folder that is deleted afterwards.
It uses the real embedding model if it is installed (models/all-MiniLM-L6-v2); if the
model is missing, it checks that the app reports that clearly and keeps working.

Exit code 0 = all checks passed.
"""
from __future__ import annotations

import importlib.util
import secrets
import sys
import tempfile
from pathlib import Path

from backend.app import create_app
from backend.config import PROJECT_ROOT, Config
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
        spec = importlib.util.spec_from_file_location("seed_sample_data", PROJECT_ROOT / "database" / "seed_sample_data.py")
        seed = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(seed)
        seed.seed(conn, pw)
        check(conn.execute("SELECT COUNT(*) FROM students WHERE is_sample = 1").fetchone()[0] > 0, "sample data loaded")
        version = conn.execute("SELECT id FROM syllabus_versions WHERE status = 'approved' AND is_sample = 1").fetchone()[0]
        student = conn.execute("SELECT id FROM students WHERE roll_no = 'SMP-0001'").fetchone()[0]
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
        check(admin.call("GET", "/api/dashboard/admin").status_code == 200, "admin dashboard")
        status = admin.call("GET", "/api/system/model-status").get_json()
        print(f"  info  embedding model: {status.get('state')} ({status.get('model_dir')})")

        fac = Client(app)
        check(fac.login("sample_faculty1", pw), "faculty can sign in")
        run = fac.call("POST", "/api/alignment/run", {"version_id": version})
        if run.status_code == 201:
            check(True, "NPTEL matching ran with the embedding model")
            recs = fac.call("POST", f"/api/students/{student}/recommendations/run")
            data = recs.get_json() or {}
            check(recs.status_code in (200, 201) and data.get("recommended"), "recommendations generated")
            if data.get("recommended"):
                rid = data["recommended"][0]["id"]
                x = fac.call("GET", f"/api/recommendations/{rid}/explanation").get_json()
                check(bool(x.get("explanation", {}).get("sentences")), "explanation built")
        else:
            body = run.get_json() or {}
            check(run.status_code == 503 and "unavailable" in body.get("error", "").lower(),
                  "model missing: matching reports a clear error (see docs/OFFLINE_MODEL.md)")
            print(f"  info  {body.get('error')}")
        check(fac.call("GET", "/api/evaluation/report").status_code == 200, "evaluation report")

        stu = Client(app)
        check(stu.login("sample_student1", pw), "student can sign in")
        check(stu.call("GET", "/api/dashboard/student").status_code == 200, "student dashboard")
        check(stu.call("GET", "/api/dashboard/admin").status_code == 403, "student is refused admin data")

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)} of {len(results)} checks passed.")
    if failed:
        print("Failed: " + "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
