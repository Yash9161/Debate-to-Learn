"""SQLite connection factory and transaction helper.

Every connection gets: foreign keys ON, WAL journal, busy_timeout, Row factory.
Connections run in autocommit mode; use `transaction()` for atomic work.
"""
from __future__ import annotations

import itertools
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BUSY_TIMEOUT_MS = 5000


class DatabaseNotInitialized(RuntimeError):
    """Raised when the database file does not exist and creation was not requested."""


def connect(path: str | Path, *, create: bool = True) -> sqlite3.Connection:
    path = Path(path)
    if not create and not path.exists():
        raise DatabaseNotInitialized(f"Database file not found: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path), timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_MS)}")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


_savepoint_ids = itertools.count(1)


@contextmanager
def transaction(conn: sqlite3.Connection, *, immediate: bool = True) -> Iterator[sqlite3.Connection]:
    """Run a block atomically. Nested calls use SAVEPOINTs.

    BEGIN IMMEDIATE takes the write lock up front, so concurrent writers wait
    (up to busy_timeout) instead of failing midway through.
    """
    if conn.in_transaction:
        name = f"sp_{next(_savepoint_ids)}"
        conn.execute(f"SAVEPOINT {name}")
        try:
            yield conn
        except BaseException:
            conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
            conn.execute(f"RELEASE SAVEPOINT {name}")
            raise
        else:
            conn.execute(f"RELEASE SAVEPOINT {name}")
        return

    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def pragma_report(conn: sqlite3.Connection) -> dict:
    return {
        "foreign_keys": bool(conn.execute("PRAGMA foreign_keys").fetchone()[0]),
        "journal_mode": conn.execute("PRAGMA journal_mode").fetchone()[0],
        "busy_timeout_ms": conn.execute("PRAGMA busy_timeout").fetchone()[0],
    }


# ---------------------------------------------------------------- Flask integration
def get_db() -> sqlite3.Connection:
    """Per-request connection stored on flask.g (never creates the DB file)."""
    from flask import current_app, g

    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"], create=False)
    return g.db


def close_db(_exc: BaseException | None = None) -> None:
    from flask import g

    conn = g.pop("db", None)
    if conn is not None:
        conn.close()
