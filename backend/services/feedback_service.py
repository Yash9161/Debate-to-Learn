"""Faculty feedback on recommendations (accept / reject / correct) and the gated,
reversible feedback-based weight update.

Feedback is always stored. Weights change only when an admin applies an update and
all gates pass: learning enabled, at least `feedback.min_sample_size` validated
records not used by an earlier update, and both accepted and rejected examples.
"""
from __future__ import annotations

import json
import sqlite3

from backend.ai import feedback_learning as fl
from backend.database.db import transaction
from backend.models import rows, settings
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.services.fields import Field, FieldError, clean

DECISIONS = ("accept", "reject", "correct")
RELEVANCE = {"accept": 2, "reject": 0, "correct": 0}
STORED_ONLY = "Feedback is stored for evaluation only; it does not change recommendations."
MIN_SAMPLE_FLOOR = 10

FEEDBACK_FIELDS = {
    "decision": Field("choice", required=True, choices=DECISIONS, label="Decision"),
    "reason": Field("str", max_length=1000, label="Reason"),
    "corrected_nptel_course_id": Field("fk", fk_table="nptel_courses", label="Better NPTEL course"),
}


def _recommendation(conn, rec_id: int) -> sqlite3.Row:
    r = conn.execute(
        """SELECT rec.*, run.student_id FROM recommendations rec JOIN recommendation_runs run ON run.id = rec.run_id
           WHERE rec.id = ?""", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    return r


def submit(conn, rec_id: int, data: dict, *, user_id: int) -> dict:
    rec = _recommendation(conn, rec_id)
    if not rec["recommended"]:
        raise ServiceError("not_recommended", "Feedback can be given only on recommended courses (the top list).", 409)
    v = clean(FEEDBACK_FIELDS, data or {})
    if v["decision"] in ("reject", "correct") and not v.get("reason"):
        raise FieldError("reason", "Give a reason when rejecting or correcting a recommendation.")
    if v["decision"] == "correct":
        if not v.get("corrected_nptel_course_id"):
            raise FieldError("corrected_nptel_course_id", "Choose the NPTEL course that should have been recommended.")
        if not rows.exists(conn, "nptel_courses", v["corrected_nptel_course_id"]):
            raise FieldError("corrected_nptel_course_id", "That NPTEL course does not exist.")
        if v["corrected_nptel_course_id"] == rec["nptel_course_id"]:
            raise FieldError("corrected_nptel_course_id", "Choose a different course from the one recommended.")
    else:
        v["corrected_nptel_course_id"] = None
    values = {"decision": v["decision"], "reason": v.get("reason"), "relevance_grade": RELEVANCE[v["decision"]],
              "corrected_nptel_course_id": v["corrected_nptel_course_id"]}
    with transaction(conn):
        old = conn.execute("SELECT id FROM recommendation_feedback WHERE recommendation_id = ? AND faculty_user_id = ?",
                           (rec_id, user_id)).fetchone()
        if old:
            conn.execute("""UPDATE recommendation_feedback SET decision = ?, reason = ?, relevance_grade = ?,
                            corrected_nptel_course_id = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?""",
                         (*values.values(), old[0]))
            fid = old[0]
        else:
            fid = rows.insert(conn, "recommendation_feedback", {**values, "recommendation_id": rec_id, "faculty_user_id": user_id})
        log_event(conn, "recommendation_feedback", user_id=user_id, entity_type="recommendation", entity_id=rec_id,
                  details={"decision": v["decision"], "updated": bool(old), "student_id": rec["student_id"],
                           "corrected_nptel_course_id": v["corrected_nptel_course_id"]})
    return {"id": fid, "updated": bool(old)}


def for_latest_run(conn, student_id: int, *, viewer_id: int) -> dict:
    """Feedback on the student's latest recommendation run, grouped by recommendation id."""
    run = conn.execute("SELECT id FROM recommendation_runs WHERE student_id = ? ORDER BY id DESC LIMIT 1",
                       (student_id,)).fetchone()
    if run is None:
        return {"run_id": None, "items": {}}
    items: dict[int, dict] = {}
    for r in conn.execute(
            """SELECT f.*, u.full_name, n.title AS corrected_title FROM recommendation_feedback f
               JOIN recommendations rec ON rec.id = f.recommendation_id
               JOIN users u ON u.id = f.faculty_user_id
               LEFT JOIN nptel_courses n ON n.id = f.corrected_nptel_course_id
               WHERE rec.run_id = ? ORDER BY f.id""", (run["id"],)):
        e = items.setdefault(r["recommendation_id"], {"all": [], "mine": None, "consensus": None})
        entry = {"decision": r["decision"], "reason": r["reason"], "by": r["full_name"], "mine": r["faculty_user_id"] == viewer_id,
                 "corrected_nptel_course_id": r["corrected_nptel_course_id"], "corrected_title": r["corrected_title"],
                 "at": r["updated_at"] or r["created_at"]}
        e["all"].append(entry)
        if entry["mine"]:
            e["mine"] = entry
    for e in items.values():
        c = fl.consensus([x["decision"] for x in e["all"]])
        e["consensus"] = {1: "accepted", 0: "rejected", None: "conflicting"}[c]
    return {"run_id": run["id"], "items": items}


# ---------------------------------------------------------------- learning
def _used_recommendation_ids(conn) -> set[int]:
    used: set[int] = set()
    for (basis,) in conn.execute("SELECT feedback_basis_json FROM weight_sets WHERE feedback_basis_json IS NOT NULL"):
        used.update(json.loads(basis).get("recommendation_ids", []))
    return used


def _examples(conn) -> tuple[list[tuple[dict, int]], list[int], dict]:
    votes: dict[int, list[str]] = {}
    for rid, decision in conn.execute("SELECT recommendation_id, decision FROM recommendation_feedback ORDER BY id"):
        votes.setdefault(rid, []).append(decision)
    used = _used_recommendation_ids(conn)
    examples, ids = [], []
    counts = {"recommendations_with_feedback": len(votes), "conflicting": 0, "already_used": 0}
    for rid, decisions in sorted(votes.items()):
        label = fl.consensus(decisions)
        if label is None:
            counts["conflicting"] += 1
            continue
        if rid in used:
            counts["already_used"] += 1
            continue
        factors = json.loads(conn.execute("SELECT factors_json FROM recommendations WHERE id = ?", (rid,)).fetchone()[0])["factors"]
        examples.append((factors, label))
        ids.append(rid)
    return examples, ids, counts


def _settings(conn) -> dict:
    return {"learning_enabled": bool(settings.get(conn, "feedback.learning_enabled")),
            "min_sample_size": int(settings.get(conn, "feedback.min_sample_size")),
            "learning_rate": float(settings.get(conn, "feedback.learning_rate")),
            "max_step": float(settings.get(conn, "feedback.max_step"))}


def summary(conn) -> dict:
    s = _settings(conn)
    by = dict(conn.execute("SELECT decision, COUNT(*) FROM recommendation_feedback GROUP BY decision").fetchall())
    examples, _ids, counts = _examples(conn)
    active = conn.execute("SELECT * FROM weight_sets WHERE active = 1").fetchone()
    proposal = fl.propose(examples, dict(active) if active else {}, rate=s["learning_rate"], max_step=s["max_step"],
                          min_n=s["min_sample_size"]) if active else {"status": "no_weights", "message": "No active weights."}
    can_apply = s["learning_enabled"] and proposal["status"] == "ready"
    if not s["learning_enabled"]:
        mode = STORED_ONLY + " Feedback-based weight updates are switched off."
    elif proposal["status"] != "ready":
        mode = STORED_ONLY + " " + proposal["message"]
    else:
        mode = "An admin can create a new weight set from validated feedback; earlier sets can be re-activated at any time."
    return {"settings": s, "by_decision": {d: by.get(d, 0) for d in DECISIONS}, "total": sum(by.values()), **counts,
            "validated_unused": len(examples), "proposal": proposal, "can_apply": can_apply, "mode": mode,
            "learned_sets": conn.execute("SELECT COUNT(*) FROM weight_sets WHERE source = 'feedback'").fetchone()[0],
            "definition": "A recommendation counts once, by majority of faculty decisions (accept vs reject/correct); "
                          "ties are conflicting and excluded. Records already used by an earlier update are not reused."}


def update_settings(conn, data: dict, *, user_id: int) -> dict:
    v = clean({"learning_enabled": Field("bool", required=True, label="Feedback learning"),
               "min_sample_size": Field("int", required=True, minimum=MIN_SAMPLE_FLOOR, maximum=100000,
                                        label="Minimum sample size")}, data or {})
    with transaction(conn):
        conn.execute("UPDATE config_settings SET value_json = ? WHERE key = 'feedback.learning_enabled'",
                     (json.dumps(bool(v["learning_enabled"])),))
        conn.execute("UPDATE config_settings SET value_json = ? WHERE key = 'feedback.min_sample_size'",
                     (json.dumps(v["min_sample_size"]),))
        log_event(conn, "feedback_settings_changed", user_id=user_id,
                  details={"learning_enabled": bool(v["learning_enabled"]), "min_sample_size": v["min_sample_size"]})
    return summary(conn)


def apply(conn, *, user_id: int) -> int:
    with transaction(conn):
        s = _settings(conn)
        if not s["learning_enabled"]:
            raise ServiceError("learning_disabled", "Feedback-based weight updates are switched off. " + STORED_ONLY, 409)
        active = conn.execute("SELECT * FROM weight_sets WHERE active = 1").fetchone()
        if active is None:
            raise ServiceError("not_configured", "No active recommendation weights are configured.", 409)
        examples, ids, _counts = _examples(conn)
        p = fl.propose(examples, dict(active), rate=s["learning_rate"], max_step=s["max_step"], min_n=s["min_sample_size"])
        if p["status"] != "ready":
            raise ServiceError("not_ready", p["message"], 409, extra={"proposal": p})
        basis = {"recommendation_ids": ids, "n": p["n"], "accepted": p["accepted"], "rejected": p["rejected"],
                 "learning_rate": s["learning_rate"], "max_step": s["max_step"], "min_sample_size": s["min_sample_size"],
                 "changes": p["changes"]}
        conn.execute("UPDATE weight_sets SET active = 0 WHERE active = 1")
        wid = rows.insert(conn, "weight_sets", {**p["weights"], "name": "Learned from feedback", "source": "feedback",
                                                "parent_id": active["id"], "active": 1, "created_by": user_id,
                                                "note": f"From {p['n']} validated feedback record(s): {p['accepted']} accepted, "
                                                        f"{p['rejected']} rejected/corrected.",
                                                "feedback_basis_json": json.dumps(basis)})
        log_event(conn, "weights_learned_from_feedback", user_id=user_id, entity_type="weight_set", entity_id=wid,
                  details={"parent_id": active["id"], "n": p["n"], "weights": p["weights"]})
    return wid


def activate_weight_set(conn, weight_set_id: int, *, user_id: int) -> None:
    """Re-activate an earlier weight set (e.g. to revert a feedback update)."""
    w = rows.get(conn, "weight_sets", weight_set_id)
    if w is None:
        raise not_found("Weight set")
    if w["active"]:
        raise ServiceError("already_active", "This weight set is already active.", 409)
    with transaction(conn):
        prev = conn.execute("SELECT id FROM weight_sets WHERE active = 1").fetchone()
        conn.execute("UPDATE weight_sets SET active = 0 WHERE active = 1")
        conn.execute("UPDATE weight_sets SET active = 1 WHERE id = ?", (weight_set_id,))
        log_event(conn, "weights_reactivated", user_id=user_id, entity_type="weight_set", entity_id=weight_set_id,
                  details={"previous_active_id": prev[0] if prev else None})
