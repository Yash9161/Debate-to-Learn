"""Prerequisite edges (entered by faculty/admin; never guessed) and graph health reports."""
from __future__ import annotations

import sqlite3

from backend.ai import prereq_graph
from backend.database.db import transaction
from backend.models import rows
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.services.fields import Field, FieldError, clean

KINDS = ("course", "topic", "nptel_course")
EDGE_FIELDS = {
    "src_type": Field("choice", required=True, choices=KINDS, label="Prerequisite type"),
    "src_id": Field("int", required=True, minimum=1, label="Prerequisite"),
    "dst_type": Field("choice", required=True, choices=KINDS, label="Dependent type"),
    "dst_id": Field("int", required=True, minimum=1, label="Dependent item"),
    "note": Field("str", max_length=500, label="Note"),
}
TABLE = {"course": "courses", "topic": "topics", "nptel_course": "nptel_courses"}


def all_edges(conn) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM prerequisite_edges ORDER BY id").fetchall()


def graph(conn):
    return prereq_graph.build(all_edges(conn))


def labels(conn) -> dict[str, str]:
    out = {}
    for r in conn.execute("SELECT id, code, title, is_sample FROM courses"):
        out[f"course:{r['id']}"] = f"Course {r['code']} – {r['title']}"
    for r in conn.execute("""SELECT t.id, t.text, c.code FROM topics t JOIN syllabus_versions v ON v.id = t.version_id
                             JOIN courses c ON c.id = v.course_id"""):
        out[f"topic:{r['id']}"] = f"Topic ({r['code']}) {r['text']}"
    for r in conn.execute("SELECT id, title, external_id FROM nptel_courses"):
        out[f"nptel_course:{r['id']}"] = f"NPTEL {r['title']}" + (f" [{r['external_id']}]" if r["external_id"] else "")
    return out


def list_edges(conn) -> list[dict]:
    lab = labels(conn)
    users = {r[0]: r[1] for r in conn.execute("SELECT id, full_name FROM users")}
    return [{**dict(e), "src_label": lab.get(f"{e['src_type']}:{e['src_id']}", "?"),
             "dst_label": lab.get(f"{e['dst_type']}:{e['dst_id']}", "?"),
             "created_by_name": users.get(e["created_by"])} for e in all_edges(conn)]


def report(conn) -> dict:
    g = graph(conn)
    lab = labels(conn)
    cyc = [[lab.get(n, n) for n in c] for c in prereq_graph.cycles(g)]
    missing = []
    for r in conn.execute("SELECT id, title, external_id, prerequisites_text, is_sample FROM nptel_courses ORDER BY title"):
        key = f"nptel_course:{r['id']}"
        if not g.has_node(key) or g.in_degree(key) == 0:
            missing.append({"id": r["id"], "title": r["title"], "external_id": r["external_id"], "is_sample": r["is_sample"],
                            "stated_prerequisites": r["prerequisites_text"]})
    unverified = sum(1 for _, _, d in g.edges(data=True) if not d["verified"])
    return {"edges": g.number_of_edges(), "cycles": cyc, "cycles_truncated": len(cyc) >= prereq_graph.MAX_CYCLES_REPORTED,
            "nptel_without_prerequisite_data": missing, "unverified_edges": unverified,
            "note": "Edges are entered by faculty or admins and are never inferred. NPTEL courses with no edges are treated "
                    "as 'prerequisite data missing' in recommendations (flagged, not guessed)."}


def add_edge(conn, data: dict, *, user_id: int) -> int:
    v = clean(EDGE_FIELDS, data)
    for side in ("src", "dst"):
        if not rows.exists(conn, TABLE[v[f"{side}_type"]], v[f"{side}_id"]):
            raise FieldError(f"{side}_id", "That item does not exist.")
        if v[f"{side}_type"] == "topic" and not conn.execute(
                "SELECT 1 FROM topics t JOIN syllabus_versions s ON s.id = t.version_id WHERE t.id = ? AND s.status = 'approved'",
                (v[f"{side}_id"],)).fetchone():
            raise FieldError(f"{side}_id", "Only topics of approved syllabi can be used in prerequisites.")
    src, dst = prereq_graph.node(v["src_type"], v["src_id"]), prereq_graph.node(v["dst_type"], v["dst_id"])
    path = prereq_graph.would_create_cycle(graph(conn), src, dst)
    if path is not None:
        lab = labels(conn)
        chain = " → ".join(lab.get(n, n) for n in path + [path[0]]) if len(path) > 1 else lab.get(src, src)
        raise ServiceError("cycle", f"This edge would create a prerequisite cycle: {chain}. It was not added.", 409,
                           extra={"cycle": [lab.get(n, n) for n in path]})
    try:
        with transaction(conn):
            eid = rows.insert(conn, "prerequisite_edges", {**{k: v[k] for k in ("src_type", "src_id", "dst_type", "dst_id")},
                                                          "note": v.get("note"), "source": "manual", "verified": 1,
                                                          "created_by": user_id})
            log_event(conn, "prerequisite_added", user_id=user_id, entity_type="prerequisite_edge", entity_id=eid,
                      details={"src": src, "dst": dst})
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            raise ServiceError("duplicate", "This prerequisite already exists.", 409) from exc
        raise
    return eid


def delete_edge(conn, edge_id: int, *, user_id: int) -> None:
    e = rows.get(conn, "prerequisite_edges", edge_id)
    if e is None:
        raise not_found("Prerequisite")
    with transaction(conn):
        rows.delete(conn, "prerequisite_edges", edge_id)
        log_event(conn, "prerequisite_removed", user_id=user_id, entity_type="prerequisite_edge", entity_id=edge_id,
                  details={"src": f"{e['src_type']}:{e['src_id']}", "dst": f"{e['dst_type']}:{e['dst_id']}"})


# ---------------------------------------------------------------- weight sets
WEIGHT_FIELDS = {k: Field("float", required=True, minimum=0, maximum=10, label=k.replace("_", " "))
                 for k in ("coverage", "prereq_fit", "redundancy_penalty", "availability", "freshness", "faculty_priority")}


def list_weights(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT w.*, u.full_name AS created_by_name FROM weight_sets w LEFT JOIN users u ON u.id = w.created_by ORDER BY w.id DESC")]


def set_weights(conn, data: dict, *, user_id: int) -> int:
    payload = {k: v for k, v in (data or {}).items() if k not in ("name", "note")}
    v = clean(WEIGHT_FIELDS, payload)
    if v["coverage"] + v["prereq_fit"] + v["availability"] + v["freshness"] + v["faculty_priority"] <= 0:
        raise FieldError("coverage", "At least one of the positive weights must be greater than zero.")
    extra = clean({"name": Field("str", max_length=100, label="Name"), "note": Field("str", max_length=500, label="Note")},
                  {k: data.get(k) for k in ("name", "note") if k in data})
    with transaction(conn):
        parent = conn.execute("SELECT id FROM weight_sets WHERE active = 1").fetchone()
        conn.execute("UPDATE weight_sets SET active = 0 WHERE active = 1")
        wid = rows.insert(conn, "weight_sets", {**v, "name": extra.get("name") or "Manual weights", "note": extra.get("note"),
                                                "source": "manual", "parent_id": parent[0] if parent else None,
                                                "active": 1, "created_by": user_id})
        log_event(conn, "weights_changed", user_id=user_id, entity_type="weight_set", entity_id=wid, details=v)
    return wid
