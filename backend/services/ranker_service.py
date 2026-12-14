"""v2 learned ranker: status, training (admin) and scoring. See backend/ai/ranker.py.

Honesty rule: the learned ranker is used only after `v2.ranker.min_decisions` real student decisions with both
accepts and change requests, and `v2.ranker.min_groups` student-subject pairs with more than one decided course.
Until then ranking uses the fixed weights and the status says so. Demo or generated decisions are never used:
the training rows are recommendations whose decision event was made by the student themself.
"""
from __future__ import annotations

import json

from backend.ai import features as feat
from backend.ai import ranker
from backend.database.db import transaction
from backend.models import settings
from backend.services import kb_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError

_cache: dict[int, object] = {}


def _samples(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT r.id, r.student_id, r.course_id, r.status, r.features_json FROM recommendations_v2 r
           JOIN recommendation_events e ON e.recommendation_id = r.id AND e.event = r.status
           JOIN students s ON s.id = r.student_id
           WHERE r.status IN ('accepted', 'change_requested') AND e.actor_id = s.user_id""").fetchall()
    return [{"id": r["id"], "group": f"{r['student_id']}:{r['course_id']}", "label": 1 if r["status"] == "accepted" else 0,
             "features": json.loads(r["features_json"])} for r in rows]


def _counts(samples: list[dict]) -> dict:
    sizes: dict[str, int] = {}
    for s in samples:
        sizes[s["group"]] = sizes.get(s["group"], 0) + 1
    return {"decisions": len(samples), "accepted": sum(s["label"] for s in samples),
            "changed": sum(1 - s["label"] for s in samples), "groups": sum(1 for n in sizes.values() if n > 1)}


def _active_row(conn):
    return conn.execute("SELECT * FROM ranker_models WHERE status = 'active'").fetchone()


def status(conn) -> dict:
    need = int(settings.get(conn, "v2.ranker.min_decisions"))
    need_groups = int(settings.get(conn, "v2.ranker.min_groups"))
    c = _counts(_samples(conn))
    ready = c["decisions"] >= need and c["accepted"] > 0 and c["changed"] > 0 and c["groups"] >= need_groups
    m = _active_row(conn)
    active = None
    if m is not None:
        active = {k: m[k] for k in ("id", "algorithm", "n_decisions", "n_accepted", "n_changed", "n_groups", "trained_at")}
        active["metrics"] = json.loads(m["metrics_json"])
    if active:
        msg = (f"Ranking uses the learned model trained on {active['n_decisions']} real decisions "
               f"({active['trained_at'][:10]}). The six features and fixed weights are still shown for every course.")
    elif ready:
        msg = "Enough real decisions exist; an administrator can train the learned ranker. Until then ranking uses fixed weights."
    else:
        msg = (f"Ranking uses fixed weights; learning starts after {need} real student decisions with both accepts and "
               f"change requests, and {need_groups} students with more than one decided course in a subject "
               f"(now: {c['decisions']} decisions, {c['accepted']} accepted, {c['changed']} change requests, {c['groups']} such students).")
    return {**c, "needed": need, "needed_groups": need_groups, "ready": ready, "active": active,
            "method": "learned" if active else "fixed_weights", "message": msg}


def train(conn, *, user) -> dict:
    if user["role"] != "admin":
        raise ServiceError("forbidden", "Only an administrator can train the ranker.", 403)
    st = status(conn)
    if not st["ready"]:
        raise ServiceError("not_enough_data", st["message"], 409)
    samples = _samples(conn)
    try:
        text, info = ranker.train(samples)
    except ranker.RankerUnavailable as e:
        raise ServiceError("ranker_unavailable", str(e), 503) from e
    booster = ranker.load(text)
    learned = ranker.pairwise_accuracy(samples, ranker.predict(booster, [s["features"] for s in samples]))
    w = kb_service.weights(conn)
    fixed = ranker.pairwise_accuracy(samples, [feat.day_one(s["features"], w)[0] or 0.0 for s in samples])
    metrics = {"pairwise_accuracy_training": learned, "pairwise_accuracy_fixed_weights": fixed,
               "note": "Measured on the same decisions the model was trained on (no held-out set yet); a fit check, not proof."}
    c = _counts(samples)
    with transaction(conn):
        conn.execute("UPDATE ranker_models SET status = 'retired' WHERE status = 'active'")
        mid = conn.execute(
            "INSERT INTO ranker_models (algorithm, features_json, model_text, n_decisions, n_accepted, n_changed, n_groups, "
            "metrics_json, trained_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (info["algorithm"], json.dumps(list(feat.FEATURES)), text, c["decisions"], c["accepted"], c["changed"],
             c["groups"], json.dumps(metrics), user["id"])).lastrowid
        log_event(conn, "v2_ranker_trained", user_id=user["id"], entity_type="ranker_model", entity_id=mid,
                  details={**c, **{k: v for k, v in metrics.items() if k != "note"}})
    return status(conn)


def retire(conn, *, user) -> dict:
    if user["role"] != "admin":
        raise ServiceError("forbidden", "Only an administrator can switch the ranker off.", 403)
    with transaction(conn):
        n = conn.execute("UPDATE ranker_models SET status = 'retired' WHERE status = 'active'").rowcount
        if n:
            log_event(conn, "v2_ranker_retired", user_id=user["id"], entity_type="ranker_model", entity_id=None, details={})
    return status(conn)


def active_model(conn):
    """(model_id, booster) of the active learned ranker, or None. Cached per model id."""
    m = _active_row(conn)
    if m is None:
        return None
    if m["id"] not in _cache:
        try:
            _cache[m["id"]] = ranker.load(m["model_text"])
        except ranker.RankerUnavailable:
            return None
    return m["id"], _cache[m["id"]]


def model_by_id(conn, model_id: int):
    if model_id in _cache:
        return _cache[model_id]
    m = conn.execute("SELECT model_text FROM ranker_models WHERE id = ?", (model_id,)).fetchone()
    if m is None:
        return None
    try:
        _cache[model_id] = ranker.load(m["model_text"])
    except ranker.RankerUnavailable:
        return None
    return _cache[model_id]
