"""Minor Degree eligibility from configurable rules in the database (CLAUDE.md rule 8).

Automatic mode (asked for by Yash, 2026-12-15): migration 026 adds VTU's published Minor Degree
criteria (CGPA >= 5.0, no backlogs, registration from the 4th semester) as a confirmed, active rule
set with its sources, so no admin has to type criteria in. Every threshold comes from the cited VTU
document; nothing is invented. Confirmed rules are locked (DB triggers). A student who meets every
rule is recommended for a Minor Degree; the result is advisory, not an official decision.
"""
from __future__ import annotations

import operator

from backend.database.db import transaction
from backend.models import academic, rows
from backend.services import academic_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.services.fields import Field, FieldError, clean

CRITERIA = {
    "cgpa": {"label": "CGPA", "kind": "float", "min": 0, "max": 100},
    "backlogs": {"label": "Number of backlogs (failed courses not yet cleared)", "kind": "int", "min": 0, "max": 100},
    "credits_earned": {"label": "Credits earned", "kind": "float", "min": 0, "max": 1000},
    "current_semester": {"label": "Current semester", "kind": "int", "min": 1, "max": 12},
}
OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "=": operator.eq}
ADVISORY = "This is an advisory recommendation from configured rules, not an official eligibility decision."
AWAITING = "Awaiting institutional confirmation."


# ---------------------------------------------------------------- rule sets (admin)
def list_sets(conn) -> list[dict]:
    out = []
    for s in conn.execute("SELECT * FROM minor_degree_rule_sets ORDER BY active DESC, id DESC"):
        rules = [dict(r) for r in conn.execute("SELECT * FROM minor_degree_rules WHERE rule_set_id = ? ORDER BY id", (s["id"],))]
        out.append({**dict(s), "rules": rules})
    return out


def _get_set(conn, set_id: int):
    s = rows.get(conn, "minor_degree_rule_sets", set_id)
    if s is None:
        raise not_found("Minor Degree rule set")
    return s


def create_set(conn, data: dict, *, user_id: int) -> int:
    v = clean({"name": Field("str", required=True, max_length=200, label="Name"),
               "source_document": Field("str", max_length=300, label="Source document"),
               "note": Field("str", max_length=1000, label="Note")}, data)
    with transaction(conn):
        sid = rows.insert(conn, "minor_degree_rule_sets", {**v, "status": "awaiting_confirmation", "active": 0})
        log_event(conn, "minor_degree_set_created", user_id=user_id, entity_type="minor_degree_rule_set", entity_id=sid, details={"name": v["name"]})
    return sid


def add_rule(conn, set_id: int, data: dict, *, user_id: int) -> int:
    s = _get_set(conn, set_id)
    if s["status"] != "awaiting_confirmation":
        raise ServiceError("locked", "Rules can only be changed while the set is awaiting confirmation.", 409)
    v = clean({"criterion": Field("choice", required=True, choices=tuple(CRITERIA), label="Criterion"),
               "operator": Field("choice", required=True, choices=tuple(OPS), label="Operator"),
               "value": Field("float", required=True, minimum=0, maximum=1000, label="Value"),
               "description": Field("str", max_length=500, label="Description")}, data)
    c = CRITERIA[v["criterion"]]
    if not c["min"] <= v["value"] <= c["max"]:
        raise FieldError("value", f"{c['label']} must be between {c['min']} and {c['max']}.")
    if c["kind"] == "int" and not float(v["value"]).is_integer():
        raise FieldError("value", f"{c['label']} must be a whole number.")
    value = str(int(v["value"])) if c["kind"] == "int" else str(v["value"])
    desc = v.get("description") or f"{c['label']} {v['operator']} {value}"
    with transaction(conn):
        rid = rows.insert(conn, "minor_degree_rules", {"rule_set_id": set_id, "criterion": v["criterion"],
                                                  "operator": v["operator"], "value": value, "description": desc})
        log_event(conn, "minor_degree_rule_added", user_id=user_id, entity_type="minor_degree_rule_set", entity_id=set_id,
                  details={"criterion": v["criterion"], "operator": v["operator"], "value": value})
    return rid


def delete_rule(conn, rule_id: int, *, user_id: int) -> None:
    r = rows.get(conn, "minor_degree_rules", rule_id)
    if r is None:
        raise not_found("Minor Degree rule")
    if _get_set(conn, r["rule_set_id"])["status"] != "awaiting_confirmation":
        raise ServiceError("locked", "Rules can only be changed while the set is awaiting confirmation.", 409)
    with transaction(conn):
        rows.delete(conn, "minor_degree_rules", rule_id)
        log_event(conn, "minor_degree_rule_deleted", user_id=user_id, entity_type="minor_degree_rule_set", entity_id=r["rule_set_id"],
                  details={"criterion": r["criterion"]})


def confirm_set(conn, set_id: int, data: dict, *, user_id: int) -> None:
    s = _get_set(conn, set_id)
    if s["status"] != "awaiting_confirmation":
        raise ServiceError("invalid_state", "Only a set awaiting confirmation can be confirmed.", 409)
    v = clean({"source_document": Field("str", max_length=300, label="Source document")}, data or {})
    source = v.get("source_document") or s["source_document"]
    if not source:
        raise FieldError("source_document", "Name the official document (regulation and clause) these rules come from.")
    if not conn.execute("SELECT 1 FROM minor_degree_rules WHERE rule_set_id = ?", (set_id,)).fetchone():
        raise ServiceError("invalid_state", "Add at least one rule before confirming.", 409)
    with transaction(conn):
        conn.execute("UPDATE minor_degree_rule_sets SET status = 'confirmed', source_document = ? WHERE id = ?", (source, set_id))
        log_event(conn, "minor_degree_set_confirmed", user_id=user_id, entity_type="minor_degree_rule_set", entity_id=set_id,
                  details={"source_document": source})


def activate_set(conn, set_id: int, *, user_id: int) -> None:
    s = _get_set(conn, set_id)
    if s["status"] == "retired":
        raise ServiceError("invalid_state", "A retired set cannot be activated.", 409)
    with transaction(conn):
        conn.execute("UPDATE minor_degree_rule_sets SET active = 0 WHERE active = 1")
        conn.execute("UPDATE minor_degree_rule_sets SET active = 1 WHERE id = ?", (set_id,))
        log_event(conn, "minor_degree_set_activated", user_id=user_id, entity_type="minor_degree_rule_set", entity_id=set_id)


def retire_set(conn, set_id: int, *, user_id: int) -> None:
    s = _get_set(conn, set_id)
    if s["active"]:
        raise ServiceError("invalid_state", "Activate another set before retiring the active one.", 409)
    with transaction(conn):
        conn.execute("UPDATE minor_degree_rule_sets SET status = 'retired' WHERE id = ?", (set_id,))
        log_event(conn, "minor_degree_set_retired", user_id=user_id, entity_type="minor_degree_rule_set", entity_id=set_id)


# ---------------------------------------------------------------- evaluation
def evaluate(conn, student_id: int) -> dict:
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    s = conn.execute("SELECT * FROM minor_degree_rule_sets WHERE active = 1").fetchone()
    if s is None:
        return {"status": "not_configured", "headline": "No Minor Degree rule set is active. " + AWAITING,
                "rules": [], "rule_set": None, "advisory": ADVISORY}
    rules = conn.execute("SELECT * FROM minor_degree_rules WHERE rule_set_id = ? ORDER BY id", (s["id"],)).fetchall()
    set_json = {"id": s["id"], "name": s["name"], "status": s["status"], "source_document": s["source_document"],
                "note": s["note"]}
    if not rules:
        return {"status": "cannot_determine", "rule_set": set_json, "rules": [], "advisory": ADVISORY,
                "headline": "Eligibility cannot be determined: the official Minor Degree criteria have not been configured. " + AWAITING}

    rec = academic_service.student_record(conn, student_id)
    summary = rec["summary"]
    actual = {"cgpa": summary["cgpa"], "backlogs": len(summary["backlogs"]) if rec["student"]["grade_scale_id"] else None,
              "credits_earned": summary["credits_earned"] if rec["student"]["grade_scale_id"] else None,
              "current_semester": rec["student"]["current_semester"]}
    results = []
    for r in rules:
        val = actual.get(r["criterion"])
        if val is None:
            outcome = "unknown"
        else:
            outcome = "pass" if OPS[r["operator"]](float(val), float(r["value"])) else "fail"
        results.append({"criterion": r["criterion"], "label": CRITERIA[r["criterion"]]["label"], "operator": r["operator"],
                        "required": r["value"], "actual": val, "outcome": outcome, "description": r["description"]})
    if any(x["outcome"] == "unknown" for x in results):
        status, headline = "insufficient_data", "Some required information is missing, so eligibility cannot be assessed."
    elif all(x["outcome"] == "pass" for x in results):
        status, headline = "meets", "Meets every Minor Degree criterion: recommended for a Minor Degree."
    else:
        status, headline = "does_not_meet", "Does not meet every configured Minor Degree criterion."
    provisional = s["status"] != "confirmed"
    if provisional:
        headline = "Provisional: " + headline + " The rules are " + AWAITING.lower().rstrip(".") + "."
    notes = []
    if rec["grade_scale_status"] and rec["grade_scale_status"] != "confirmed":
        notes.append("CGPA uses a grade scale that is awaiting institutional confirmation.")
    notes.append("CGPA uses the default formula (Q-03) until the institution confirms its own.")
    return {"status": status, "provisional": provisional, "headline": headline, "rule_set": set_json,
            "rules": results, "notes": notes, "advisory": ADVISORY}
