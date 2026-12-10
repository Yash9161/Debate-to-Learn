"""Create an administrator account (no default or hardcoded password).

Usage (from the project root):
    python database/create_admin.py --username admin --full-name "Admin Name"
        -> prompts for the password twice (not echoed)
    ... --password-stdin
        -> reads the password from the first line of standard input (for scripts)
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Config, resolve_path  # noqa: E402
from backend.database.db import connect  # noqa: E402
from backend.database.migrate import status  # noqa: E402
from backend.services.auth_service import AuthError, create_user  # noqa: E402


def main(argv: list[str] | None = None, stdin=None) -> int:
    parser = argparse.ArgumentParser(description="Create an administrator account.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--full-name", required=True)
    parser.add_argument("--email")
    parser.add_argument("--db", help="Database file (default: DATABASE_PATH from .env)")
    parser.add_argument("--password-stdin", action="store_true", help="Read the password from standard input")
    args = parser.parse_args(argv)

    db_path = resolve_path(args.db) if args.db else Config().DATABASE_PATH
    if not Path(db_path).exists():
        print("ERROR: database not found; run database/init_db.py first.", file=sys.stderr)
        return 1

    if args.password_stdin:
        password = (stdin or sys.stdin).readline().rstrip("\r\n").lstrip("\ufeff")   # Windows PowerShell prepends a byte-order mark to piped text
    else:
        password = getpass.getpass("New admin password: ")
        if getpass.getpass("Repeat password: ") != password:
            print("ERROR: passwords do not match.", file=sys.stderr)
            return 1

    conn = connect(db_path, create=False)
    try:
        if status(conn)["pending"]:
            print("ERROR: database has pending migrations; run database/init_db.py first.", file=sys.stderr)
            return 1
        user_id = create_user(conn, username=args.username, password=password, role="admin",
                              full_name=args.full_name, email=args.email)
    except AuthError as exc:
        print(f"ERROR: {exc.message}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(f"Admin account '{args.username.strip()}' created (id {user_id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
