"""Activity logging. Never log passwords, tokens or hashes."""
from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any

from backend.models import activity_log

log = logging.getLogger(__name__)

_FORBIDDEN_KEYS = {"password", "new_password", "current_password", "password_hash", "csrf_token", "token"}


def _request_ip() -> str | None:
    try:
        from flask import has_request_context, request
        return request.remote_addr if has_request_context() else None
    except ImportError:  # pragma: no cover
        return None


def log_event(conn: sqlite3.Connection, action: str, *, user_id: int | None = None,
              entity_type: str | None = None, entity_id: int | None = None,
              details: dict[str, Any] | None = None, ip: str | None = None) -> int:
    if details:
        leaked = _FORBIDDEN_KEYS.intersection(k.lower() for k in details)
        if leaked:
            raise ValueError(f"Refusing to log secret fields: {sorted(leaked)}")
    details_json = json.dumps(details, ensure_ascii=False, default=str) if details else None
    return activity_log.insert(
        conn, action=action, user_id=user_id, entity_type=entity_type, entity_id=entity_id,
        details_json=details_json, ip=ip if ip is not None else _request_ip(),
    )
