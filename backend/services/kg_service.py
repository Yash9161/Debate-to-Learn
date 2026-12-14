"""Academic Knowledge Graph built from the database (read-only view of stored data).

Only APPROVED syllabus versions contribute versions, topics and outcomes (rule 3).
ALIGNS_TO edges come from the latest alignment run of each approved version, band >= weak.
"""
from __future__ import annotations

from backend.ai import kg_builder
from backend.services import access, prerequisite_service
from backend.services.errors import not_found
from backend.services.fields import FieldError

APPROVED = "SELECT id FROM syllabus_versions WHERE status = 'approved'"
LATEST_RUNS = "SELECT MAX(id) FROM alignment_runs WHERE version_id IN (" + APPROVED + ") GROUP BY version_id"

# Independent SQL counts used to check that the graph matches the database.
NODE_COUNT_SQL = {
    "department": "SELECT COUNT(*) FROM departments",
    "program": "SELECT COUNT(*) FROM programs",
    "course": "SELECT COUNT(*) FROM courses",
    "syllabus_version": f"SELECT COUNT(*) FROM ({APPROVED})",
    "topic": f"SELECT COUNT(*) FROM topics WHERE version_id IN ({APPROVED})",
    "outcome": f"SELECT COUNT(*) FROM learning_outcomes WHERE version_id IN ({APPROVED})",
    "faculty": "SELECT COUNT(*) FROM faculty",
    "student": "SELECT COUNT(*) FROM students",
    "nptel_course": "SELECT COUNT(*) FROM nptel_courses",
    "nptel_module": "SELECT COUNT(*) FROM nptel_modules",
}
EDGE_COUNT_SQL = {
    "HAS_PROGRAM": "SELECT COUNT(*) FROM programs",
    "OFFERS": "SELECT COUNT(*) FROM courses",
    "HAS_VERSION": f"SELECT COUNT(*) FROM ({APPROVED})",
    "HAS_TOPIC": f"SELECT COUNT(*) FROM topics WHERE version_id IN ({APPROVED})",
    "MAPS_OUTCOME": f"SELECT COUNT(*) FROM topic_outcomes x JOIN topics t ON t.id = x.topic_id WHERE t.version_id IN ({APPROVED})",
    "TEACHES": "SELECT COUNT(*) FROM (SELECT DISTINCT faculty_id, course_id FROM faculty_courses)",
    "NEEDS_SUPPORT": f"SELECT COUNT(*) FROM faculty_needs n JOIN topics t ON t.id = n.topic_id WHERE t.version_id IN ({APPROVED})",
    "IN_PROGRAM": "SELECT COUNT(*) FROM students",
    "ENROLLED": "SELECT COUNT(*) FROM (SELECT DISTINCT student_id, course_id FROM enrolments)",
    "HAS_EVIDENCE": f"SELECT COUNT(*) FROM (SELECT DISTINCT e.student_id, e.topic_id FROM topic_evidence e JOIN topics t ON t.id = e.topic_id WHERE t.version_id IN ({APPROVED}))",
    "HAS_MODULE": "SELECT COUNT(*) FROM nptel_modules",
    "ALIGNS_TO": f"""SELECT COUNT(*) FROM (SELECT DISTINCT a.topic_id, a.target_type, a.target_id FROM alignments a
                     LEFT JOIN nptel_modules m ON a.target_type = 'nptel_module' AND m.id = a.target_id
                     LEFT JOIN nptel_courses c ON a.target_type = 'nptel_course' AND c.id = a.target_id
                     WHERE a.run_id IN ({LATEST_RUNS}) AND a.band <> 'none' AND COALESCE(m.id, c.id) IS NOT NULL)""",
    "PREREQ_OF": f"""SELECT COUNT(*) FROM prerequisite_edges e
                     WHERE (e.src_type <> 'topic' OR e.src_id IN (SELECT id FROM topics WHERE version_id IN ({APPROVED})))
                       AND (e.dst_type <> 'topic' OR e.dst_id IN (SELECT id FROM topics WHERE version_id IN ({APPROVED})))""",
}


def _rows(conn, sql, *params):
    return conn.execute(sql, params).fetchall()


def load(conn):
    k = kg_builder.key
    nodes, edges = [], []

    def n(kind, r, label, **extra):
        nodes.append({"type": kind, "id": r["id"], "label": label, **extra})

    for r in _rows(conn, "SELECT * FROM departments"):
        n("department", r, f"{r['code']} – {r['name']}")
    for r in _rows(conn, "SELECT * FROM programs"):
        n("program", r, f"{r['code']} – {r['name']}")
        edges.append({"type": "HAS_PROGRAM", "src": k("department", r["department_id"]), "dst": k("program", r["id"])})
    for r in _rows(conn, "SELECT * FROM courses"):
        n("course", r, f"{r['code']} – {r['title']}")
        edges.append({"type": "OFFERS", "src": k("department", r["department_id"]), "dst": k("course", r["id"])})
    for r in _rows(conn, f"SELECT v.*, c.code FROM syllabus_versions v JOIN courses c ON c.id = v.course_id WHERE v.id IN ({APPROVED})"):
        n("syllabus_version", r, f"{r['code']} {r['version_label']}")
        edges.append({"type": "HAS_VERSION", "src": k("course", r["course_id"]), "dst": k("syllabus_version", r["id"])})
    for r in _rows(conn, f"SELECT * FROM topics WHERE version_id IN ({APPROVED})"):
        n("topic", r, r["text"], unit_no=r["unit_no"])
        edges.append({"type": "HAS_TOPIC", "src": k("syllabus_version", r["version_id"]), "dst": k("topic", r["id"])})
    for r in _rows(conn, f"SELECT * FROM learning_outcomes WHERE version_id IN ({APPROVED})"):
        n("outcome", r, f"{r['code']}: {r['description']}")
    for r in _rows(conn, "SELECT topic_id, outcome_id FROM topic_outcomes"):
        edges.append({"type": "MAPS_OUTCOME", "src": k("topic", r["topic_id"]), "dst": k("outcome", r["outcome_id"])})
    for r in _rows(conn, "SELECT f.*, u.full_name FROM faculty f JOIN users u ON u.id = f.user_id"):
        n("faculty", r, r["full_name"])
    for r in _rows(conn, "SELECT DISTINCT faculty_id, course_id FROM faculty_courses"):
        edges.append({"type": "TEACHES", "src": k("faculty", r["faculty_id"]), "dst": k("course", r["course_id"])})
    for r in _rows(conn, "SELECT faculty_id, topic_id, priority FROM faculty_needs"):
        edges.append({"type": "NEEDS_SUPPORT", "src": k("faculty", r["faculty_id"]), "dst": k("topic", r["topic_id"]),
                      "priority": r["priority"]})
    for r in _rows(conn, "SELECT s.*, u.full_name FROM students s JOIN users u ON u.id = s.user_id"):
        n("student", r, f"{r['roll_no']} – {r['full_name']}")
        edges.append({"type": "IN_PROGRAM", "src": k("student", r["id"]), "dst": k("program", r["program_id"])})
    for r in _rows(conn, "SELECT DISTINCT student_id, course_id FROM enrolments"):
        edges.append({"type": "ENROLLED", "src": k("student", r["student_id"]), "dst": k("course", r["course_id"])})
    for r in _rows(conn, "SELECT student_id, topic_id, COUNT(*) n FROM topic_evidence GROUP BY student_id, topic_id"):
        edges.append({"type": "HAS_EVIDENCE", "src": k("student", r["student_id"]), "dst": k("topic", r["topic_id"]),
                      "assessments": r["n"]})
    for r in _rows(conn, "SELECT * FROM nptel_courses"):
        n("nptel_course", r, r["title"], external_id=r["external_id"])
    for r in _rows(conn, "SELECT * FROM nptel_modules"):
        n("nptel_module", r, r["title"], week_no=r["week_no"])
        edges.append({"type": "HAS_MODULE", "src": k("nptel_course", r["course_id"]), "dst": k("nptel_module", r["id"])})
    for r in _rows(conn, f"""SELECT topic_id, target_type, target_id, MAX(cosine) AS cosine, band FROM alignments
                             WHERE run_id IN ({LATEST_RUNS}) AND band <> 'none'
                             GROUP BY topic_id, target_type, target_id"""):
        edges.append({"type": "ALIGNS_TO", "src": k("topic", r["topic_id"]), "dst": k(r["target_type"], r["target_id"]),
                      "cosine": round(r["cosine"], 4), "band": r["band"]})
    for e in prerequisite_service.all_edges(conn):
        edges.append({"type": "PREREQ_OF", "src": k(e["src_type"], e["src_id"]), "dst": k(e["dst_type"], e["dst_id"]),
                      "verified": e["verified"]})
    return kg_builder.build(nodes, edges)


def summary(conn) -> dict:
    g = load(conn)
    c = kg_builder.counts(g)
    expected_nodes = {t: conn.execute(sql).fetchone()[0] for t, sql in NODE_COUNT_SQL.items()}
    expected_edges = {t: conn.execute(sql).fetchone()[0] for t, sql in EDGE_COUNT_SQL.items()}
    mismatches = [f"{t}: graph {c['nodes'][t]} vs database {v}" for t, v in expected_nodes.items() if c["nodes"][t] != v]
    mismatches += [f"{t}: graph {c['edges'][t]} vs database {v}" for t, v in expected_edges.items() if c["edges"][t] != v]

    report = prerequisite_service.report(conn)
    unmatched = conn.execute(f"""SELECT COUNT(*) FROM ({APPROVED}) v
                                 WHERE NOT EXISTS (SELECT 1 FROM alignment_runs a WHERE a.version_id = v.id)""").fetchone()[0]
    no_modules = conn.execute("""SELECT COUNT(*) FROM nptel_courses c
                                 WHERE NOT EXISTS (SELECT 1 FROM nptel_modules m WHERE m.course_id = c.id)""").fetchone()[0]
    topics_no_match = sum(1 for node, d in g.nodes(data=True) if d["type"] == "topic"
                          and not any(kk == "ALIGNS_TO" for _, _, kk in g.out_edges(node, keys=True)))
    isolated = sum(1 for node in g.nodes if g.degree(node) == 0)
    return {**c, "consistent_with_database": not mismatches, "mismatches": mismatches,
            "health": {"prerequisite_cycles": report["cycles"], "approved_versions_not_matched": unmatched,
                       "nptel_courses_without_modules": no_modules, "topics_without_match": topics_no_match,
                       "isolated_nodes": isolated},
            "note": "Built from stored data only: approved syllabi, latest matching run (bands at or above 'weak'), "
                    "and human-entered prerequisites. Nothing is inferred."}


def _node_json(g, k):
    d = dict(g.nodes[k])
    return {"key": k, "type": d.get("type"), "label": d.get("label")}


def _load_for(conn, user) -> "object":
    """The graph as this user may see it: faculty see only student nodes of students in their courses."""
    g = load(conn)
    visible = access.visible_student_ids(conn, user) if user is not None else None
    if visible is not None:
        g.remove_nodes_from([k for k, d in list(g.nodes(data=True))
                             if d.get("type") == "student" and d.get("id") not in visible])
    return g


def node_detail(conn, node_key: str, *, user=None) -> dict:
    g = _load_for(conn, user)
    if node_key not in g:
        raise not_found("Graph node")
    out = [{"type": kk, "direction": "out", "node": _node_json(g, v),
            **{a: d[a] for a in ("cosine", "band", "verified", "priority", "assessments") if a in d}}
           for _, v, kk, d in g.out_edges(node_key, keys=True, data=True)]
    inc = [{"type": kk, "direction": "in", "node": _node_json(g, u),
            **{a: d[a] for a in ("cosine", "band", "verified", "priority", "assessments") if a in d}}
           for u, _, kk, d in g.in_edges(node_key, keys=True, data=True)]
    return {"node": _node_json(g, node_key), "edges": out + inc}


def subgraph(conn, focus: str, depth: int, *, user=None) -> dict:
    if depth not in (1, 2):
        raise FieldError("depth", "Depth must be 1 or 2.")
    g = _load_for(conn, user)
    if focus not in g:
        raise not_found("Graph node")
    keep, edges = kg_builder.neighbourhood(g, focus, depth=depth, limit=150)
    return {"focus": focus, "nodes": [_node_json(g, k) for k in keep],
            "edges": [{"src": u, "dst": v, "type": kk} for u, v, kk in edges], "truncated": len(keep) >= 150}


def search(conn, q: str, limit: int = 30, *, user=None) -> list[dict]:
    g = _load_for(conn, user)
    ql = q.lower()
    hits = [_node_json(g, k) for k, d in g.nodes(data=True) if ql in str(d.get("label", "")).lower()]
    return hits[:limit]

