"""Learning paths built from a student's latest recommendation run.

Steps: the recommended NPTEL courses plus their NPTEL prerequisites (ancestors in the
prerequisite graph). Institutional-course and topic prerequisites cannot be steps of an
NPTEL path; they become blockers (not completed / topic is a gap) or unknowns (no evidence).
"""
from __future__ import annotations

import json

import networkx as nx

from backend.ai import paths, prereq_graph
from backend.database.db import transaction
from backend.models import academic, rows
from backend.models import nptel as nptel_model
from backend.services import competency_service, prerequisite_service, recommendation_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found

STATUS_TEXT = {
    "feasible": "Every step can be taken in this order with the recorded run dates.",
    "feasible_with_unknowns": "The order is known, but some dates or prerequisites cannot be checked; see the notes.",
    "infeasible": "This path cannot be completed as recorded; see the blocking issues.",
    "empty": "There is nothing to plan.",
}


def build_for_student(conn, student_id: int, *, user_id: int) -> int:
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    run = conn.execute("SELECT * FROM recommendation_runs WHERE student_id = ? ORDER BY id DESC LIMIT 1",
                       (student_id,)).fetchone()
    if run is None:
        raise ServiceError("no_recommendations", "Generate recommendations first; the path is built from them.", 409)
    snap = json.loads(run["data_snapshot_json"] or "{}")
    recs = conn.execute("""SELECT r.nptel_course_id, r.rank, n.title FROM recommendations r
                           JOIN nptel_courses n ON n.id = r.nptel_course_id
                           WHERE r.run_id = ? AND r.recommended = 1 ORDER BY r.rank""", (run["id"],)).fetchall()

    issues: list[dict] = []
    if not recs:
        reason = recommendation_service.REASONS.get(snap.get("reason"), "No course was recommended.")
        result = {"status": "empty", "steps": [], "issues": [{"code": "no_recommendations", "severity": "info",
                                                               "message": reason}]}
    else:
        g = prerequisite_service.graph(conn)
        labels = prerequisite_service.labels(conn)
        comp = competency_service.student_competency(conn, student_id)
        status_of = recommendation_service._topic_status_lookup(conn, student_id, comp["settings"]["min_assessments"],
                                                                comp["settings"]["mastery_threshold"])
        completed = {r[0] for r in conn.execute(
            "SELECT course_id FROM enrolments WHERE student_id = ? AND status = 'completed'", (student_id,))}

        course_ids = {r["nptel_course_id"]: {"title": r["title"], "rank": r["rank"]} for r in recs}
        for cid in list(course_ids):
            node = prereq_graph.node("nptel_course", cid)
            if g.has_node(node):
                for anc in nx.ancestors(g, node):
                    kind, aid = anc.split(":")
                    if kind == "nptel_course" and int(aid) not in course_ids:
                        c = nptel_model.get_course(conn, int(aid))
                        course_ids[int(aid)] = {"title": c["title"], "rank": None}

        runs = nptel_model.runs_by_course(conn)
        courses = {}
        for cid, info in course_ids.items():
            blockers, unknowns = [], []
            node = prereq_graph.node("nptel_course", cid)
            for p, _verified in prereq_graph.direct_prerequisites(g, node):
                kind, pid = p.split(":")
                pid = int(pid)
                if kind == "course" and pid not in completed:
                    blockers.append(f"complete {labels.get(p, p)} first.")
                elif kind == "topic":
                    st = status_of(pid)["status"]
                    if st == "gap":
                        blockers.append(f"{labels.get(p, p)} is still a gap.")
                    elif st == "insufficient_evidence":
                        unknowns.append(f"no evidence yet for {labels.get(p, p)}.")
            courses[cid] = {**info, "runs": [dict(r) for r in runs.get(cid, [])], "external_blockers": blockers,
                            "external_unknowns": unknowns,
                            "self_paced": bool((nptel_model.get_course(conn, cid) or {"self_paced": 0})["self_paced"])}
        # Order edges: p before c whenever p is an ancestor of c in the prerequisite graph.
        edges = []
        for c in courses:
            node = prereq_graph.node("nptel_course", c)
            if g.has_node(node):
                anc = nx.ancestors(g, node)
                edges += [(p, c) for p in courses if p != c and prereq_graph.node("nptel_course", p) in anc]
        result = paths.plan(courses, edges)
        issues = result["issues"]
        if any(s["role"] == "prerequisite" for s in result["steps"] if "role" in s):
            issues.append({"code": "added_prerequisites", "severity": "info",
                           "message": "Some steps are NPTEL prerequisites of the recommended courses. Completion of NPTEL "
                                      "courses is not recorded, so skip any you have already done."})

    with transaction(conn):
        pid = rows.insert(conn, "learning_paths", {
            "student_id": student_id, "recommendation_run_id": run["id"], "status": result["status"],
            "steps_json": json.dumps(result["steps"]), "issues_json": json.dumps(result["issues"] if recs else result["issues"]),
            "created_by": user_id})
        log_event(conn, "learning_path_built", user_id=user_id, entity_type="student", entity_id=student_id,
                  details={"path_id": pid, "status": result["status"], "steps": len(result["steps"]),
                           "recommendation_run_id": run["id"]})
    return pid


def latest(conn, student_id: int) -> dict:
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    p = conn.execute("""SELECT p.*, u.full_name AS created_by_name FROM learning_paths p
                        LEFT JOIN users u ON u.id = p.created_by WHERE p.student_id = ? ORDER BY p.id DESC LIMIT 1""",
                     (student_id,)).fetchone()
    if p is None:
        return {"path": None}
    latest_run = conn.execute("SELECT MAX(id) FROM recommendation_runs WHERE student_id = ?", (student_id,)).fetchone()[0]
    return {"path": {"id": p["id"], "status": p["status"], "status_text": STATUS_TEXT[p["status"]],
                     "steps": json.loads(p["steps_json"]), "issues": json.loads(p["issues_json"]),
                     "created_at": p["created_at"], "created_by_name": p["created_by_name"],
                     "recommendation_run_id": p["recommendation_run_id"],
                     "outdated": latest_run is not None and p["recommendation_run_id"] != latest_run}}
