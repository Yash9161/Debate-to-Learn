"""Generic row helpers. Table and column names must come from code constants
(they are checked against an identifier pattern); values are always bound parameters."""
from __future__ import annotations

import re
import sqlite3
from typing import Any

_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


def _ident(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"Unsafe SQL identifier: {name!r}")
    return name


def get(conn: sqlite3.Connection, table: str, row_id: int) -> sqlite3.Row | None:
    return conn.execute(f"SELECT * FROM {_ident(table)} WHERE id = ?", (row_id,)).fetchone()


def exists(conn: sqlite3.Connection, table: str, row_id: int) -> bool:
    return conn.execute(f"SELECT 1 FROM {_ident(table)} WHERE id = ?", (row_id,)).fetchone() is not None


def insert(conn: sqlite3.Connection, table: str, values: dict[str, Any]) -> int:
    cols = [_ident(c) for c in values]
    sql = f"INSERT INTO {_ident(table)} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})"
    return conn.execute(sql, tuple(values.values())).lastrowid


def update(conn: sqlite3.Connection, table: str, row_id: int, values: dict[str, Any]) -> bool:
    if not values:
        return False
    sets = ", ".join(f"{_ident(c)} = ?" for c in values)
    cur = conn.execute(f"UPDATE {_ident(table)} SET {sets} WHERE id = ?", (*values.values(), row_id))
    return cur.rowcount > 0


def delete(conn: sqlite3.Connection, table: str, row_id: int) -> bool:
    return conn.execute(f"DELETE FROM {_ident(table)} WHERE id = ?", (row_id,)).rowcount > 0


def find_id(conn: sqlite3.Connection, table: str, column: str, value: Any) -> int | None:
    row = conn.execute(f"SELECT id FROM {_ident(table)} WHERE {_ident(column)} = ?", (value,)).fetchone()
    return row[0] if row else None
