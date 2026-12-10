"""Forward-only migration runner.

Migration 001_baseline is database/schema.sql; later ones are
database/migrations/NNN_name.sql (NNN >= 002), applied in order, each in its
own transaction. A SHA-256 checksum is stored so an edited, already-applied
migration is detected instead of being silently ignored.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from backend.config import PROJECT_ROOT
from backend.database.db import connect

SCHEMA_FILE = PROJECT_ROOT / "database" / "schema.sql"
MIGRATIONS_DIR = PROJECT_ROOT / "database" / "migrations"
BASELINE_VERSION = "001_baseline"
FK_OFF_MARKER = "-- dle:foreign_keys=off"
_NAME_RE = re.compile(r"^(\d{3})_[a-z0-9_]+$")


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: str
    path: Path

    @property
    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8")

    @property
    def checksum(self) -> str:
        # Normalize line endings so a git CRLF/LF checkout does not look like an edit.
        data = self.path.read_bytes().replace(b"\r\n", b"\n")
        return hashlib.sha256(data).hexdigest()


def discover(schema_file: Path = SCHEMA_FILE, migrations_dir: Path = MIGRATIONS_DIR) -> list[Migration]:
    found = [Migration(BASELINE_VERSION, schema_file)]
    numbers = {"001"}
    for path in sorted(migrations_dir.glob("*.sql")):
        m = _NAME_RE.match(path.stem)
        if not m:
            raise MigrationError(f"Invalid migration file name: {path.name} (expected NNN_name.sql)")
        if m.group(1) in numbers:
            raise MigrationError(f"Duplicate migration number {m.group(1)}: {path.name}")
        numbers.add(m.group(1))
        found.append(Migration(path.stem, path))
    return found


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
               version    TEXT PRIMARY KEY,
               checksum   TEXT NOT NULL,
               applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
           )"""
    )


def check_sqlite_features(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("SELECT json_valid('{}')").fetchone()
    except sqlite3.OperationalError as exc:
        raise MigrationError(
            f"This SQLite build ({sqlite3.sqlite_version}) lacks JSON support; "
            "install Python 3.10+ from python.org."
        ) from exc


def applied_versions(conn: sqlite3.Connection) -> dict[str, str]:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    ).fetchone()
    if not exists:
        return {}
    return {r["version"]: r["checksum"] for r in conn.execute("SELECT version, checksum FROM schema_migrations")}


def status(conn: sqlite3.Connection, migrations: list[Migration] | None = None) -> dict:
    migrations = migrations if migrations is not None else discover()
    applied = applied_versions(conn)
    pending = [m.version for m in migrations if m.version not in applied]
    modified = [m.version for m in migrations if m.version in applied and applied[m.version] != m.checksum]
    current = max(applied) if applied else None
    return {"current": current, "applied": sorted(applied), "pending": pending, "modified": modified}


def apply_migrations(db_path: str | Path, migrations: list[Migration] | None = None) -> list[str]:
    """Apply pending migrations. Returns the versions applied in this call."""
    migrations = migrations if migrations is not None else discover()
    conn = connect(db_path, create=True)
    try:
        check_sqlite_features(conn)
        _ensure_table(conn)
        st = status(conn, migrations)
        if st["modified"]:
            raise MigrationError(
                "Already-applied migrations were modified: " + ", ".join(st["modified"])
                + ". Add a new migration instead of editing an applied one."
            )
        done: list[str] = []
        for m in migrations:
            if m.version not in st["pending"]:
                continue
            # A migration that rebuilds a table other tables point at must run with foreign keys off (SQLite's
            # documented procedure; dropping the old table with them on would cascade into the children). It
            # says so in its first line, "-- dle:foreign_keys=off". The pragma cannot change inside a
            # transaction, so it is set here, and foreign_key_check must pass before the commit.
            fk_off = m.sql.lstrip().startswith(FK_OFF_MARKER)
            try:
                if fk_off:
                    conn.execute("PRAGMA foreign_keys = OFF")
                # executescript does not accept parameters; the version string is
                # validated by _NAME_RE / BASELINE_VERSION and inserted separately.
                conn.executescript("BEGIN IMMEDIATE;\n" + m.sql)
                conn.execute(
                    "INSERT INTO schema_migrations (version, checksum) VALUES (?, ?)",
                    (m.version, m.checksum),
                )
                if fk_off:
                    broken = conn.execute("PRAGMA foreign_key_check").fetchall()
                    if broken:
                        raise sqlite3.IntegrityError(
                            f"{len(broken)} foreign-key violation(s) after the migration, first in table "
                            f"{broken[0][0]!r}; nothing was changed")
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise MigrationError(f"Migration {m.version} failed: {exc}") from exc
            finally:
                if fk_off:
                    conn.execute("PRAGMA foreign_keys = ON")
            done.append(m.version)
        return done
    finally:
        conn.close()
