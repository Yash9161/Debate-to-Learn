"""Build, check or remove the DeepLearnEdu demo database (a separate file; the real database is never written).

Usage (from the project root, with the app stopped):
    python database/demo/build_demo_db.py build                  fresh demo database (asks for the demo password)
    python database/demo/build_demo_db.py build --from-real      start from a copy of your real database
    python database/demo/build_demo_db.py build --password-stdin
    python database/demo/build_demo_db.py check                  what the demo database holds
    python database/demo/build_demo_db.py remove [--yes]         delete the demo database and its uploads (after a backup)

Then start the app on it with:  run.bat demo
Options: --out PATH (default database/demo/deeplearnedu-demo.db), --snapshot PATH.
Building again replaces the demo database (the old one is backed up to database/demo/backups/ first): same input, same data.
It takes a few minutes, mostly for the embedding model (models/all-MiniLM-L6-v2 must be installed).
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Config, resolve_path  # noqa: E402
from backend.database.db import connect  # noqa: E402
from backend.services.auth_service import AuthError  # noqa: E402
from database.demo import demo_builder as demo  # noqa: E402


def main(argv=None, stdin=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=("build", "check", "remove"))
    ap.add_argument("--out", default=str(demo.DEMO_DB))
    ap.add_argument("--from-real", action="store_true", help="Start from a copy of DATABASE_PATH (only read)")
    ap.add_argument("--snapshot", default=str(demo.SNAPSHOT))
    ap.add_argument("--password-stdin", action="store_true")
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args(argv)
    out = resolve_path(args.out)
    try:
        if args.action == "remove":
            if not args.yes and input(f"Delete the demo database {out} and its uploads? Type REMOVE: ").strip() != "REMOVE":
                print("Nothing was removed.")
                return 1
            demo.remove(out)
            return 0
        if args.action == "check":
            if not out.exists() or not demo.is_demo_db(out):
                print(f"No demo database at {out}. Build it with: python database/demo/build_demo_db.py build")
                return 1
            conn = connect(out, create=False)
            try:
                print(json.dumps(demo.summary(conn), indent=2))
            finally:
                conn.close()
            return 0
        if args.password_stdin:
            password = (stdin or sys.stdin).readline().rstrip("\r\n").lstrip("﻿")
        else:
            password = getpass.getpass("Password for every demo account (admin, faculty, students): ")
            if getpass.getpass("Repeat password: ") != password:
                print("ERROR: passwords do not match.", file=sys.stderr)
                return 1
        source = Path(Config().DATABASE_PATH) if args.from_real else None
        res = demo.build(out, password=password, source_db=source, snapshot=Path(args.snapshot))
        print(json.dumps(res["counts"], indent=2))
        print(f"\nDemo database ready: {res['database']}\nStart the app on it with:  run.bat demo   "
              f"(sign in as {demo.ADMIN_USERNAME}; see docs/DEMO_GUIDE.md)")
        return 0
    except (demo.DemoError, AuthError) as exc:
        print(f"ERROR: {getattr(exc, 'message', None) or exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
