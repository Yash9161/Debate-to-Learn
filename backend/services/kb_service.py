"""Knowledge base and the six v2 features for one subject (our course) and its students.

compute_for_course() rebuilds, for one subject:
  * kb_edges: course -HAS_TOPIC-> topic, student -HAS_GAP-> topic (weight = need), topic -COVERED_BY-> week
    (weight = text similarity, only at or above v2.cover_threshold), week -PART_OF-> external course,
    course -MATCHES-> external course (Auto match score)
  * student_course_features: for every enrolled student and every candidate external course (Auto match results the
    faculty did not remove), the six features, the day-one score, completeness and the evidence behind them.

Features (0..1, or None when the data does not exist; nothing is guessed):
  topic_match       Auto match score of the external course for this subject
  gap_coverage      need-weighted similarity of the student's weak topics in this subject to the course's weeks
                    (None when the student has no weak topic here)
  prereq_readiness  share of the course's recorded prerequisites the student meets (None without prerequisite data)
  video_match       intro-video evidence for the weak topics (None without analysed media or models)
  trend_urgency     how much the student's scores are falling: per covered weak topic when there is enough dated
                    history, otherwise over the whole subject (None without enough dated marks)
  faculty_priority  highest faculty-flagged priority among the weak topics the course covers (0 when none is flagged)
"""
from __future__ import annotations

import json
import sqlite3

import networkx as nx

from backend.ai import features as feat
from backend.ai import multimodal as mm
from backend.ai import prereq_graph
from backend.ai.competency import topic_mastery
from backend.ai.embedder import EmbeddingUnavailable
from backend.database.db import transaction
from backend.models import settings
from backend.services import course_match_service, embedding_service, multimodal_service, prerequisite_service
from backend.services.alignment_service import _unavailable, module_text
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError


def _trend(points: list[dict], min_points: int) -> dict | None:
    """A score trend needs marks on at least two different dates; same-day marks say nothing about change."""
    if len({p.get("assessed_on") for p in points if p.get("assessed_on")}) < 2:
        return None
    return mm.score_trend(points, min_points=min_points)


def coverage(gaps: list[dict], sims: dict[int, float]) -> float:
    """gaps: [{'topic_id', 'need'}] with need = 1 - mastery; sims: topic_id -> similarity (0 if unmatched)."""
    total = sum(g["need"] for g in gaps)
    if total <= 0:
        return 0.0
    return sum(g["need"] * max(0.0, sims.get(g["topic_id"], 0.0)) for g in gaps) / total


def weights(conn) -> dict[str, float]:
    return {k: float(settings.get(conn, f"v2.weight.{k}")) for k in feat.FEATURES}


def _students(conn, course_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT DISTINCT s.id, s.roll_no, u.full_name FROM enrolments e
           JOIN students s ON s.id = e.student_id JOIN users u ON u.id = s.user_id
           WHERE e.course_id = ? AND e.status <> 'withdrawn' ORDER BY s.roll_no""", (course_id,)).fetchall()


def _candidates(conn, course_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT m.nptel_course_id, m.score, m.status, n.title FROM course_matches m
           JOIN nptel_courses n ON n.id = m.nptel_course_id
           WHERE m.course_id = ? AND m.status <> 'removed' AND n.hidden = 0
           ORDER BY m.status = 'kept' DESC, m.score DESC""", (course_id,)).fetchall()


def compute_for_course(conn, course_id: int, *, user, embedder, vision=None) -> dict:
    c = course_match_service.require_course(conn, user, course_id)
    _, topics = course_match_service._approved_topics(conn, course_id)
    if not topics:
        raise ServiceError("no_syllabus", "This course has no approved syllabus. Approve one first: the features are "
                           "built on its topics.", 409)
    cands = _candidates(conn, course_id)
    if not cands:
        raise ServiceError("no_matches", "No matched external courses. Press Auto match (or add one by hand) first.", 409)
    students = _students(conn, course_id)
    if not students:
        raise ServiceError("no_students", "No students are enrolled in this course.", 409)

    w = weights(conn)
    thr = float(settings.get(conn, "v2.cover_threshold"))
    mcfg = multimodal_service.config(conn)
    min_n = int(settings.get(conn, "competency.min_assessments_per_topic"))
    mastery_thr = float(settings.get(conn, "competency.mastery_threshold"))
    missing_prereq = None

    # topic x week similarities for every candidate (embedding cache makes re-runs cheap)
    cand_ids = [r["nptel_course_id"] for r in cands]
    mods = {cid: [] for cid in cand_ids}
    for m in conn.execute(f"SELECT * FROM nptel_modules WHERE course_id IN ({','.join('?' * len(cand_ids))}) "
                          "ORDER BY COALESCE(week_no, 999), id", cand_ids):
        mods[m["course_id"]].append(m)
    try:
        tv = embedding_service.embed(conn, embedder, [t["text"] for t in topics])
        sims, best = {}, {}
        for cid in cand_ids:
            if not mods[cid]:
                continue
            mv = embedding_service.embed(conn, embedder, [module_text(m) for m in mods[cid]])
            s = tv @ mv.T
            sims[cid], best[cid] = s.max(axis=1), s.argmax(axis=1)
    except EmbeddingUnavailable as exc:
        raise _unavailable(exc) from None
    topic_index = {t["id"]: i for i, t in enumerate(topics)}

    # prerequisites of each candidate (recorded edges only)
    g = prerequisite_service.graph(conn)
    needs = {r[0]: r[1] for r in conn.execute("SELECT topic_id, MAX(priority) FROM faculty_needs GROUP BY topic_id")}

    rows_out, edges = [], []
    for t in topics:
        edges.append(("course", course_id, "HAS_TOPIC", "topic", t["id"], None))
    for cid in cand_ids:
        for i, m in enumerate(mods[cid]):
            edges.append(("nptel_module", m["id"], "PART_OF", "nptel_course", cid, None))
        if cid in sims:
            for ti, t in enumerate(topics):
                if sims[cid][ti] >= thr:
                    edges.append(("topic", t["id"], "COVERED_BY", "nptel_module", mods[cid][int(best[cid][ti])]["id"],
                                  round(float(sims[cid][ti]), 6)))
    for r in cands:
        edges.append(("course", course_id, "MATCHES", "nptel_course", r["nptel_course_id"], r["score"]))

    for st in students:
        evid = {}
        for e in conn.execute(f"SELECT topic_id, score, max_score, assessed_on FROM topic_evidence WHERE student_id = ? "
                              f"AND topic_id IN ({','.join('?' * len(topics))})", (st["id"], *[t["id"] for t in topics])):
            evid.setdefault(e["topic_id"], []).append(dict(e))
        gaps = []
        for t in topics:
            mres = topic_mastery(evid.get(t["id"], []), min_assessments=min_n, threshold=mastery_thr)
            if mres["status"] == "gap":
                gaps.append({"topic_id": t["id"], "text": t["text"], "need": round(1 - mres["mastery"], 6),
                             "mastery": mres["mastery"]})
                edges.append(("student", st["id"], "HAS_GAP", "topic", t["id"], round(1 - mres["mastery"], 6)))
        topic_trends = {gp["topic_id"]: _trend(evid.get(gp["topic_id"], []), mcfg["trend_min_points"]) for gp in gaps}
        subject_trend = _trend([p for ps in evid.values() for p in ps], mcfg["trend_min_points"])
        video = multimodal_service.course_evidence(conn, [{**gp, "boost": 0.0} for gp in gaps], cand_ids,
                                                   text_embedder=embedder, vision=vision, cfg=mcfg) if gaps else None
        completed = {r[0] for r in conn.execute(
            "SELECT course_id FROM enrolments WHERE student_id = ? AND status = 'completed'", (st["id"],))}

        for r in cands:
            cid = r["nptel_course_id"]
            gap_sims = {gp["topic_id"]: (float(sims[cid][topic_index[gp["topic_id"]]]) if cid in sims else 0.0)
                        for gp in gaps}
            covered = [gp for gp in gaps if gap_sims[gp["topic_id"]] >= thr]
            gap_cov = coverage(gaps, gap_sims) if gaps else None

            pre_vals, pre_detail = [], []
            for p, verified in prereq_graph.direct_prerequisites(g, prereq_graph.node("nptel_course", cid)):
                kind, pid = p.split(":")
                pid = int(pid)
                if kind == "course":
                    val = 1.0 if pid in completed else 0.0
                elif kind == "topic":
                    recs = [dict(x) for x in conn.execute("SELECT score, max_score FROM topic_evidence WHERE student_id = ? "
                                                          "AND topic_id = ?", (st["id"], pid))]
                    s_ = topic_mastery(recs, min_assessments=min_n, threshold=mastery_thr)["status"]
                    val = {"met": 1.0, "gap": 0.0}.get(s_, missing_prereq)
                else:
                    val = missing_prereq
                pre_detail.append({"node": p, "value": val, "verified": verified})
                if val is not None:
                    pre_vals.append(val)
            prereq = sum(pre_vals) / len(pre_vals) if pre_vals else None

            vfac = (video["courses"].get(cid) or {}).get("factor") if video else None
            trend = feat.trend_urgency(covered, topic_trends, max_boost=mcfg["trend_max_boost"])
            trend_basis = "topics" if trend is not None else None
            if trend is None and subject_trend is not None:
                trend = feat.trend_urgency([{"topic_id": 0}], {0: subject_trend}, max_boost=mcfg["trend_max_boost"])
                trend_basis = "subject"
            fac = max((needs.get(gp["topic_id"], 0) / 3 for gp in covered), default=0.0)

            f = {"topic_match": feat.clamp01(r["score"]), "gap_coverage": feat.clamp01(gap_cov),
                 "prereq_readiness": feat.clamp01(prereq), "video_match": feat.clamp01(vfac),
                 "trend_urgency": feat.clamp01(trend), "faculty_priority": feat.clamp01(fac)}
            score, complete = feat.day_one(f, w)
            paths = sorted(({"topic": gp["text"], "need": gp["need"],
                             "week": mods[cid][int(best[cid][topic_index[gp["topic_id"]]])]["title"],
                             "week_no": mods[cid][int(best[cid][topic_index[gp["topic_id"]]])]["week_no"],
                             "similarity": round(gap_sims[gp["topic_id"]], 4)} for gp in covered),
                           key=lambda x: -x["need"] * x["similarity"])[:3]
            ev = {"gaps": len(gaps), "covered_gaps": len(covered), "paths": paths, "prerequisites": pre_detail,
                  "trend_basis": trend_basis, "subject_trend": subject_trend,
                  "missing": [k for k in feat.FEATURES if f[k] is None]}
            rows_out.append((st["id"], cid, f, ev, score, complete))

    # rank per student by the day-one score
    by_student: dict[int, list] = {}
    for row in rows_out:
        by_student.setdefault(row[0], []).append(row)
    with transaction(conn):
        conn.execute("DELETE FROM kb_edges WHERE course_id = ?", (course_id,))
        conn.executemany("INSERT OR IGNORE INTO kb_edges (course_id, src_type, src_id, rel, dst_type, dst_id, weight) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?)", [(course_id, *e) for e in edges])
        conn.execute("DELETE FROM student_course_features WHERE course_id = ?", (course_id,))
        for sid, items in by_student.items():
            items.sort(key=lambda x: -(x[4] if x[4] is not None else -1))
            for rank, (sid_, cid, f, ev, score, complete) in enumerate(items, start=1):
                conn.execute("INSERT INTO student_course_features (student_id, course_id, nptel_course_id, features_json, "
                             "evidence_json, score, completeness, rank, computed_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                             (sid_, course_id, cid, json.dumps(f), json.dumps(ev, default=str), score, complete, rank,
                              user["id"]))
        log_event(conn, "v2_features_computed", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"students": len(students), "candidates": len(cands), "edges": len(edges)})
    return {"course_id": course_id, "code": c["code"], "students": len(students), "candidates": len(cands),
            "edges": len(edges), "weights": w}


def features_for_course(conn, course_id: int, *, user) -> dict:
    course_match_service.require_course(conn, user, course_id)
    out = {}
    for r in conn.execute(
            """SELECT f.*, s.roll_no, u.full_name, n.title AS external_title, n.external_id, n.provider
               FROM student_course_features f JOIN students s ON s.id = f.student_id JOIN users u ON u.id = s.user_id
               JOIN nptel_courses n ON n.id = f.nptel_course_id
               WHERE f.course_id = ? ORDER BY s.roll_no, f.rank""", (course_id,)):
        d = dict(r)
        d["features"] = json.loads(d.pop("features_json"))
        d["evidence"] = json.loads(d.pop("evidence_json"))
        out.setdefault(r["student_id"], {"student_id": r["student_id"], "roll_no": r["roll_no"],
                                         "full_name": r["full_name"], "options": []})["options"].append(d)
    computed = conn.execute("SELECT MAX(computed_at) FROM student_course_features WHERE course_id = ?",
                            (course_id,)).fetchone()[0]
    return {"course_id": course_id, "computed_at": computed, "weights": weights(conn), "features": list(feat.FEATURES),
            "labels": feat.LABELS, "students": list(out.values())}


def graph(conn, course_id: int) -> nx.MultiDiGraph:
    """The subject's knowledge base as a NetworkX graph (node keys like 'topic:12')."""
    g = nx.MultiDiGraph()
    for e in conn.execute("SELECT * FROM kb_edges WHERE course_id = ?", (course_id,)):
        g.add_edge(f"{e['src_type']}:{e['src_id']}", f"{e['dst_type']}:{e['dst_id']}", key=e["rel"], weight=e["weight"])
    return g


def student_paths(conn, course_id: int, student_id: int, nptel_course_id: int, *, limit: int = 3) -> list[list[str]]:
    """2-hop explanations from the knowledge base: student -> weak topic -> week of the external course."""
    g = graph(conn, course_id)
    s, target = f"student:{student_id}", f"nptel_course:{nptel_course_id}"
    if s not in g or target not in g:
        return []
    out = []
    for _, topic, rel in g.out_edges(s, keys=True):
        if rel != "HAS_GAP":
            continue
        for _, week, rel2 in g.out_edges(topic, keys=True):
            if rel2 == "COVERED_BY" and g.has_edge(week, target):
                out.append((g[s][topic]["HAS_GAP"]["weight"] * g[topic][week]["COVERED_BY"]["weight"], [s, topic, week]))
    return [p for _, p in sorted(out, key=lambda x: -x[0])[:limit]]
