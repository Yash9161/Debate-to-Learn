"""Admin → Advanced: the v2 tuning values (ranking weights, coverage threshold, learned-ranker minimums, Auto match).

Faculty and students never see these. Every value is validated by its type and range, changed in one transaction,
and logged with the old and new values.
"""
from __future__ import annotations

import json

from backend.database.db import transaction
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError

# key -> (group, minimum, maximum)
RANGES: dict[str, tuple[str, float, float]] = {
    **{f"v2.weight.{k}": ("Ranking weights (fixed-weight ranking)", 0.0, 1.0) for k in
       ("topic_match", "gap_coverage", "prereq_readiness", "video_match", "trend_urgency", "faculty_priority")},
    "v2.cover_threshold": ("Gap coverage", 0.0, 1.0),
    "v2.ranker.min_decisions": ("Learned ranker", 10, 100000),
    "v2.ranker.min_groups": ("Learned ranker", 2, 100000),
    "course_match.weight_outline": ("Auto match", 0.0, 1.0),
    "course_match.weight_text": ("Auto match", 0.0, 1.0),
    "course_match.weight_image": ("Auto match", 0.0, 1.0),
    "course_match.top_n": ("Auto match", 1, 50),
    "course_match.shortlist": ("Auto match", 5, 1000),
    "course_match.max_image_mb": ("Auto match", 1, 20),
}


def list_settings(conn) -> list[dict]:
    keys = list(RANGES)
    rows = {r["key"]: r for r in conn.execute(
        f"SELECT key, value_json, value_type, description FROM config_settings WHERE key IN ({','.join('?' * len(keys))})", keys)}
    out = []
    for k in keys:
        if k in rows:
            group, lo, hi = RANGES[k]
            r = rows[k]
            out.append({"key": k, "group": group, "value": json.loads(r["value_json"]), "type": r["value_type"],
                        "min": lo, "max": hi, "description": r["description"]})
    return out


def update(conn, data: dict, *, user) -> list[dict]:
    values = data.get("values") if isinstance(data, dict) else None
    if not isinstance(values, dict) or not values:
        raise ServiceError("validation", "Send the values to change.", 400, "values")
    current = {s["key"]: s for s in list_settings(conn)}
    changes = {}
    for k, v in values.items():
        if k not in current:
            raise ServiceError("validation", f"'{k}' is not an advanced setting.", 400, k)
        s = current[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ServiceError("validation", f"{k} must be a number.", 400, k)
        if s["type"] == "int":
            if float(v) != int(v):
                raise ServiceError("validation", f"{k} must be a whole number.", 400, k)
            v = int(v)
        else:
            v = float(v)
        if not s["min"] <= v <= s["max"]:
            raise ServiceError("validation", f"{k} must be between {s['min']} and {s['max']}.", 400, k)
        if v != s["value"]:
            changes[k] = (s["value"], v)
    weights = {k: (changes[k][1] if k in changes else current[k]["value"]) for k in current if k.startswith("v2.weight.")}
    if weights and sum(weights.values()) <= 0:
        raise ServiceError("validation", "At least one ranking weight must be above 0.", 400, "v2.weight.gap_coverage")
    with transaction(conn):
        for k, (_, new) in changes.items():
            conn.execute("UPDATE config_settings SET value_json = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), "
                         "updated_by = ? WHERE key = ?", (json.dumps(new), user["id"], k))
        if changes:
            log_event(conn, "advanced_settings_changed", user_id=user["id"], entity_type="config", entity_id=None,
                      details={k: {"from": a, "to": b} for k, (a, b) in changes.items()})
    return list_settings(conn)
