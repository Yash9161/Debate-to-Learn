"""Read access to config_settings (typed values)."""
from __future__ import annotations

import json
import sqlite3
from typing import Any


class MissingSetting(KeyError):
    pass


def get(conn: sqlite3.Connection, key: str) -> Any:
    row = conn.execute("SELECT value_json FROM config_settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        raise MissingSetting(key)
    return json.loads(row[0])
