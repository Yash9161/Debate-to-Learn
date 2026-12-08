"""Create or upgrade the DeepLearnEdu SQLite database.

Usage (from the project root):
    python database/init_db.py            # uses DATABASE_PATH from .env
    python database/init_db.py --db path  # explicit file (relative to project root)

Safe to run repeatedly: only pending migrations are applied; data is preserved.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Config, resolve_path  # noqa: E402
from backend.database.db import connect, pragma_report  # noqa: E402
from backend.database.migrate import MigrationError, apply_migrations, status  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", help="Database file (default: DATABASE_PATH from .env)")
    args = parser.parse_args(argv)

    db_path = resolve_path(args.db) if args.db else Config().DATABASE_PATH
    try:
        applied = apply_migrations(db_path)
    except MigrationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    conn = connect(db_path)
    try:
        st = status(conn)
        pragmas = pragma_report(conn)
    finally:
        conn.close()

    print(f"Database: {db_path}")
    print("Applied now: " + (", ".join(applied) if applied else "nothing (already up to date)"))
    print(f"Schema version: {st['current']}  pending: {st['pending'] or 'none'}")
    print(f"PRAGMAs: {pragmas}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
