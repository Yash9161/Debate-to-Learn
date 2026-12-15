"""Learning path (SYN-17), worked out from the student's v2 recommendations every time it is asked for.

Steps: the external courses the student accepted or still has to answer (published), one per subject, plus their
NPTEL prerequisites (ancestors in the prerequisite graph, entered by people and never guessed). Institutional-course
and topic prerequisites cannot be steps of an NPTEL path; they become blockers (course not completed / topic is a gap)
or unknowns (no evidence). Nothing is stored: the path always matches the current recommendations, so it can never be
out of date. The v1 stored paths are kept untouched in legacy_learning_paths (migration 027).
"""
from __future__ import annotations

import networkx as nx

from backend.ai import paths, prereq_graph
from backend.ai.competency import topic_mastery
from backend.models import academic
from backend.models import nptel as nptel_model
from backend.models import settings
from backend.services import prerequisite_service
from backend.services.errors import not_found

STATUS_TEXT = {
    "feasible": "Every step can be taken in this order with the recorded run dates.",
    "feasible_with_unknowns": "The order is known, but some dates or prerequisites cannot be checked; see the notes.",
    "infeasible": "This path cannot be completed as recorded; see the blocking issues.",
    "empty": "There is nothing to plan.",
}


def _topic_status(conn, student_id: int):
    min_n = int(settings.get(conn, "competency.min_assessments_per_topic"))
    thr = float(settings.get(conn, "competency.mastery_threshold"))
    cache: dict[int, str] = {}

    def status(topic_id: int) -> str:
        if topic_id not in cache:
            recs = [dict(r) for r in conn.execute(
                "SELECT score, max_score FROM topic_evidence WHERE student_id = ? AND topic_id = ?", (student_id, topic_id))]
            cache[topic_id] = topic_mastery(recs, min_assessments=min_n, threshold=thr)["status"]
        return cache[topic_id]
    return status


def for_student(conn, student_id: int) -> dict:
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    recs = conn.execute(
        """SELECT r.nptel_course_id, r.status, c.code AS course_code, n.title FROM recommendations_v2 r
           JOIN courses c ON c.id = r.course_id JOIN nptel_courses n ON n.id = r.nptel_course_id
           WHERE r.student_id = ? AND r.status IN ('accepted', 'published') ORDER BY c.code""", (student_id,)).fetchall()
    if not recs:
        result = {"status": "empty", "steps": [], "issues": [{
            "code": "no_recommendations", "severity": "info",
            "message": "No course has been published to you yet. The path is built from the courses your faculty "
                       "publish for your subjects."}]}
    else:
        g = prerequisite_service.graph(conn)
        labels = prerequisite_service.labels(conn)
        status_of = _topic_status(conn, student_id)
        completed = {r[0] for r in conn.execute(
            "SELECT course_id FROM enrolments WHERE student_id = ? AND status = 'completed'", (student_id,))}

        course_ids: dict[int, dict] = {}
        for rank, r in enumerate(recs, 1):
            course_ids.setdefault(r["nptel_course_id"], {"title": r["title"], "rank": rank, "subject": r["course_code"],
                                                         "recommendation_status": r["status"]})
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
                    st = status_of(pid)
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
        for s in result["steps"]:
            info = course_ids.get(s.get("nptel_course_id")) or {}
            s["subject"] = info.get("subject")
            s["recommendation_status"] = info.get("recommendation_status")
        if any(s.get("role") == "prerequisite" for s in result["steps"]):
            result["issues"].append({"code": "added_prerequisites", "severity": "info",
                                     "message": "Some steps are NPTEL prerequisites of your courses. Completion of NPTEL "
                                                "courses is not recorded, so skip any you have already done."})
    return {"path": {"status": result["status"], "status_text": STATUS_TEXT[result["status"]], "steps": result["steps"],
                     "issues": result["issues"]}}
