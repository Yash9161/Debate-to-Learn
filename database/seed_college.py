"""Add (or remove) the college data: 10 faculty, 100 students and 10 NPTEL-based subjects.

Decided by Yash on 2026-12-14: these people are kept in the main database as real data. The seed is one batch that
can be removed again with one command. A backup of the database is always made before anything is added.

Usage (from the project root, with the app stopped):
    python database/seed_college.py --check            -> shows what would be added; changes nothing
    python database/seed_college.py --apply            -> backup, then add; asks for the accounts' password
    python database/seed_college.py --apply --password-stdin
    python database/seed_college.py --remove           -> removes exactly the seeded rows (asks to confirm)
    python database/seed_college.py --remove --yes

Options: --db PATH (default DATABASE_PATH from .env), --spec PATH (default database/seed/college_v2.json).
The subjects' syllabi are copied from the NPTEL weekly outlines the catalogue collector already stored; if a course or
its outline is missing, the seed stops and says which one.
"""
from __future__ import annotations

import argparse
import getpass
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from werkzeug.security import generate_password_hash  # noqa: E402

from backend.config import Config, resolve_path  # noqa: E402
from backend.database.db import connect  # noqa: E402
from backend.database.migrate import status  # noqa: E402
from backend.services import seed_service  # noqa: E402
from backend.services.auth_service import AuthError, validate_new_password  # noqa: E402


def backup(db_path: Path, label: str = "before-seed") -> Path:
    """Copy the live database (WAL included) with SQLite's backup API."""
    folder = db_path.parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"{db_path.stem}-{label}-{datetime.now():%Y%m%d-%H%M%S}.db"
    src, dst = sqlite3.connect(db_path), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def _check(conn, spec) -> int:
    p = seed_service.preview(conn, spec)
    print(f"Batch '{p['batch']}': {p['faculty']} faculty, {p['students']} students, {len(p['subjects'])} subjects.")
    for s in p["subjects"]:
        print(f"  {s['code']}  {s['title']}  (NPTEL {s['nptel_id']}): {s['topics']} topics")
    for problem in p["problems"]:
        print(f"NOT READY: {problem}", file=sys.stderr)
    print("Nothing was changed.")
    return 1 if p["problems"] else 0


def main(argv: list[str] | None = None, stdin=None) -> int:
    parser = argparse.ArgumentParser(description="Add or remove the college seed batch.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--remove", action="store_true")
    parser.add_argument("--db", help="Database file (default: DATABASE_PATH from .env)")
    parser.add_argument("--spec", default=str(seed_service.SPEC_FILE))
    parser.add_argument("--password-stdin", action="store_true", help="Read the accounts' password from standard input")
    parser.add_argument("--yes", action="store_true", help="Do not ask before removing")
    args = parser.parse_args(argv)

    db_path = Path(resolve_path(args.db) if args.db else Config().DATABASE_PATH)
    if not db_path.exists():
        print("ERROR: database not found; run database/init_db.py first.", file=sys.stderr)
        return 1
    spec = seed_service.load_spec(args.spec)
    conn = connect(db_path, create=False)
    try:
        if status(conn)["pending"]:
            print("ERROR: database has pending migrations; run database/init_db.py first.", file=sys.stderr)
            return 1
        if args.check:
            return _check(conn, spec)

        if args.remove:
            if not args.yes:
                answer = input(f"Remove every row of seed batch '{spec['batch']}' (people, subjects, marks and what "
                               "was recorded about them)? Type REMOVE to confirm: ")
                if answer.strip() != "REMOVE":
                    print("Nothing was removed.")
                    return 1
            path = backup(db_path, "before-seed-removal")
            print(f"Backup: {path}")
            result = seed_service.remove(conn, spec["batch"])
            print(json.dumps(result, indent=2))
            return 0

        if args.password_stdin:
            password = (stdin or sys.stdin).readline().rstrip("\r\n").lstrip("﻿")
        else:
            password = getpass.getpass("Password for the seeded faculty and student accounts: ")
            if getpass.getpass("Repeat password: ") != password:
                print("ERROR: passwords do not match.", file=sys.stderr)
                return 1
        validate_new_password(password, "")   # one password for many accounts: no single username to compare
        path = backup(db_path)
        print(f"Backup: {path}")
        result = seed_service.apply(conn, spec, password_hash=generate_password_hash(password),
                                    backup_file=str(path))
        print(json.dumps(result, indent=2))
        print("Done. Faculty sign in with first.last (e.g. as listed on Admin > Faculty); students with their USN "
              "in lower case.")
        return 0
    except (seed_service.SeedError, AuthError) as exc:
        print(f"ERROR: {getattr(exc, 'message', None) or exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
