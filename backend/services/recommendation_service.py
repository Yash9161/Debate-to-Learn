"""Heuristic NPTEL course recommendations for one student.

Inputs, all from the database:
  * gap / met topics from topic-level evidence (competency_service; grades never used)
  * the latest alignment run of each relevant syllabus version (only matches at or above 'weak')
  * prerequisite edges (graph; missing data flagged, never guessed)
  * NPTEL run dates (availability) and verification (freshness)
  * faculty teaching needs (priority)
  * multimodal evidence (optional): each candidate's analysed introduction video (speech and pictures)
    and the student's score-history trend per gap topic (see multimodal_service). A course without
    analysed media gets no multimodal factor, so its score is what the text-only pipeline gives.
Every candidate is stored with its factor values, weights and uncertainty flags, so
each score can be recomputed and explained. Scores are heuristic, not probabilities.
"""
from __future__ import annotations

import json
import sqlite3

from backend.ai import confidence as confidence_ai
from backend.ai import multimodal as mm
from backend.ai import prereq_graph
from backend.ai.competency import topic_mastery
from backend.ai.ranking import FORMULA, coverage, redundancy, weighted_score
from backend.database.db import transaction
from backend.models import academic, rows, settings
from backend.services import competency_service, multimodal_service, nptel_service, prerequisite_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found

REASONS = {
    "no_evidence": "No topic-level assessments are recorded for this student, so gaps cannot be identified. "
                   "Nothing is recommended (grades and CGPA are not used as evidence).",
    "no_gaps": "Every assessed topic is at or above the mastery threshold, so there are no gaps to address.",
    "not_matched": "The syllabi containing this student's gap topics have not been matched with NPTEL yet. "
                   "Run NPTEL matching for them first.",
    "no_candidates": "No NPTEL course was matched (at or above the 'weak' band) to any of this student's gap topics.",
}


def _active_weights(conn) -> sqlite3.Row:
    w = conn.execute("SELECT * FROM weight_sets WHERE active = 1").fetchone()
    if w is None:
        raise ServiceError("not_configured", "No active recommendation weights are configured.", 409)
    return w


def _topic_status_lookup(conn, student_id: int, min_n: int, thr: float):
    cache: dict[int, dict] = {}

    def status(topic_id: int) -> dict:
        if topic_id not in cache:
            recs = [dict(r) for r in conn.execute("SELECT score, max_score FROM topic_evidence WHERE student_id = ? AND topic_id = ?",
                                                  (student_id, topic_id))]
            cache[topic_id] = topic_mastery(recs, min_assessments=min_n, threshold=thr)
        return cache[topic_id]
    return status


def run_for_student(conn, student_id: int, *, user_id: int, text_embedder=None, vision=None) -> int:
    """text_embedder / vision: the text and image models for the multimodal step (None = skipped and said so)."""
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    comp = competency_service.student_competency(conn, student_id)
    weights_row = _active_weights(conn)
    weights = {k: weights_row[k] for k in ("coverage", "prereq_fit", "redundancy_penalty", "availability", "freshness",
                                           "faculty_priority")}
    thr_row = conn.execute("SELECT id FROM similarity_thresholds WHERE active = 1").fetchone()
    k = int(settings.get(conn, "recommendation.top_k"))
    avail_scores = settings.get(conn, "recommendation.availability_scores")
    fresh_scores = settings.get(conn, "recommendation.freshness_scores")
    missing_val = float(settings.get(conn, "recommendation.missing_prerequisite_value"))
    max_age = int(settings.get(conn, "nptel.freshness_max_age_days"))
    mcfg = multimodal_service.config(conn)

    gaps, met = [], []
    for c in comp["courses"]:
        for t in c["topics"]:
            item = {"topic_id": t["topic_id"], "text": t["text"], "course_code": c["course_code"],
                    "version_id": c["version"]["id"] if c["version"] else None, "mastery": t["mastery"], "n": t["n"]}
            if t["status"] == "gap":
                gaps.append({**item, "need": round(1 - t["mastery"], 6)})
            elif t["status"] == "met":
                met.append(item)

    snapshot = {"weights": weights, "weight_set_id": weights_row["id"], "formula": FORMULA, "top_k": k,
                "mastery_threshold": comp["settings"]["mastery_threshold"], "gaps": gaps,
                "met_topics": len(met), "insufficient_topics": comp["totals"]["insufficient"],
                "availability_scores": avail_scores, "freshness_scores": fresh_scores,
                "missing_prerequisite_value": missing_val, "reason": None, "alignment_runs": {},
                "unmatched_versions": [],
                "multimodal": {"weight": mcfg["weight"], "speech_share": mcfg["speech_share"],
                               "trend_min_points": mcfg["trend_min_points"], "trend_max_boost": mcfg["trend_max_boost"],
                               "notes": [], "models": None, "courses_with_media": 0, "trends": {}}}

    # Latest alignment run per syllabus version involved.
    versions = {g["version_id"] for g in gaps + met if g["version_id"]}
    runs = {}
    for vid in versions:
        r = conn.execute("SELECT MAX(id) FROM alignment_runs WHERE version_id = ?", (vid,)).fetchone()[0]
        if r:
            runs[vid] = r
    snapshot["alignment_runs"] = {str(v): r for v, r in runs.items()}
    gap_versions = {g["version_id"] for g in gaps}
    snapshot["unmatched_versions"] = sorted(v for v in gap_versions if v not in runs)

    if comp["totals"]["met"] + comp["totals"]["gap"] == 0:
        snapshot["reason"] = "no_evidence"
    elif not gaps:
        snapshot["reason"] = "no_gaps"
    elif not any(v in runs for v in gap_versions):
        snapshot["reason"] = "not_matched"

    sims: dict[tuple[int, int], float] = {}          # (topic_id, nptel_course_id) -> best cosine
    best_module: dict[tuple[int, int], dict] = {}
    if snapshot["reason"] is None:
        topic_ids = [t["topic_id"] for t in gaps + met]
        marks = ",".join("?" for _ in topic_ids)
        run_ids = list(runs.values())
        rmarks = ",".join("?" for _ in run_ids)
        for a in conn.execute(
                f"""SELECT a.topic_id, a.target_type, a.target_id, a.cosine, a.band,
                           COALESCE(m.course_id, a.target_id) AS nptel_course_id, m.title AS module_title, m.week_no
                    FROM alignments a LEFT JOIN nptel_modules m ON a.target_type = 'nptel_module' AND m.id = a.target_id
                    WHERE a.run_id IN ({rmarks}) AND a.topic_id IN ({marks}) AND a.band <> 'none'""",
                (*run_ids, *topic_ids)):
            if a["target_type"] == "nptel_module" and a["module_title"] is None:
                continue  # module deleted after the run
            key = (a["topic_id"], a["nptel_course_id"])
            if a["cosine"] > sims.get(key, -1):
                sims[key] = a["cosine"]
                best_module[key] = {"band": a["band"], "module_title": a["module_title"], "week_no": a["week_no"],
                                    "via": a["target_type"]}
        gap_ids = {g["topic_id"] for g in gaps}
        candidates = sorted({c for (t, c) in sims if t in gap_ids})
        if not candidates:
            snapshot["reason"] = "no_candidates"
    else:
        candidates = []

    items = []
    trend_by_topic: dict[int, dict] = {}
    mm_ev = {"courses": {}, "notes": [], "models": None}
    if candidates:
        trend_by_topic = multimodal_service.trends(conn, student_id, [gp["topic_id"] for gp in gaps],
                                                   min_points=mcfg["trend_min_points"])
        for gp in gaps:
            gp["boost"] = mm.trend_boost(trend_by_topic.get(gp["topic_id"]), max_boost=mcfg["trend_max_boost"])
        mm_ev = multimodal_service.course_evidence(conn, gaps, candidates, text_embedder=text_embedder, vision=vision,
                                                   cfg=mcfg)
        snapshot["multimodal"].update({
            "notes": mm_ev["notes"], "models": mm_ev["models"],
            "courses_with_media": sum(1 for c in mm_ev["courses"].values() if c["has_media"]),
            "trends": {str(k): v for k, v in trend_by_topic.items()}})
        g = prerequisite_service.graph(conn)
        in_cycle = prereq_graph.nodes_in_cycles(g)
        labels = prerequisite_service.labels(conn)
        completed = {r[0] for r in conn.execute("SELECT course_id FROM enrolments WHERE student_id = ? AND status = 'completed'",
                                                (student_id,))}
        status_of = _topic_status_lookup(conn, student_id, comp["settings"]["min_assessments"],
                                         comp["settings"]["mastery_threshold"])
        needs = {r[0]: r[1] for r in conn.execute("SELECT topic_id, MAX(priority) FROM faculty_needs GROUP BY topic_id")}
        runs_by_course = nptel_service.model.runs_by_course(conn)

        for cid in candidates:
            course = nptel_service.model.get_course(conn, cid)
            flags = []
            gap_sims = {gp["topic_id"]: sims.get((gp["topic_id"], cid), 0.0) for gp in gaps}
            cov = coverage(gaps, gap_sims)
            red = redundancy([sims.get((m["topic_id"], cid), 0.0) for m in met], list(gap_sims.values()))

            # prerequisite fit (direct prerequisites only)
            pre_details, pre_values = [], []
            for p, verified in prereq_graph.direct_prerequisites(g, prereq_graph.node("nptel_course", cid)):
                kind, pid = p.split(":")
                pid = int(pid)
                if kind == "course":
                    ok = pid in completed
                    val, state = (1.0, "completed") if ok else (0.0, "not completed")
                elif kind == "topic":
                    st = status_of(pid)
                    val, state = {"met": (1.0, "mastered"), "gap": (0.0, "gap")}.get(
                        st["status"], (missing_val, "no evidence"))
                    if st["status"] == "insufficient_evidence":
                        flags.append({"code": "prerequisite_unknown", "message": f"No evidence for prerequisite {labels.get(p, p)}."})
                else:
                    val, state = missing_val, "cannot be checked"
                    flags.append({"code": "prerequisite_unknown",
                                  "message": f"Completion of {labels.get(p, p)} is not recorded, so it cannot be checked."})
                if not verified:
                    flags.append({"code": "prerequisite_unverified", "message": f"Prerequisite {labels.get(p, p)} is not verified."})
                pre_values.append(val)
                pre_details.append({"node": p, "label": labels.get(p, p), "state": state, "value": val, "verified": verified})
            if pre_values:
                prereq = sum(pre_values) / len(pre_values)
            else:
                prereq = missing_val
                flags.append({"code": "prerequisite_data_missing",
                              "message": "No prerequisite information is recorded for this course; prerequisite fit is neutral, not assumed."})
            if prereq_graph.node("nptel_course", cid) in in_cycle:
                flags.append({"code": "prerequisite_cycle", "message": "This course is part of a prerequisite cycle; see the prerequisites report."})

            avail = nptel_service.availability(runs_by_course.get(cid, []), self_paced=bool(course["self_paced"]))
            if avail["status"] == "unknown":
                flags.append({"code": "availability_unknown", "message": "No run dates are recorded, so availability is unknown."})
            fresh = nptel_service.freshness(course, max_age)
            if fresh["status"] != "verified":
                flags.append({"code": f"data_{fresh['status']}", "message": f"{course['provider']} data: {fresh['label']}."})

            fac = max((needs.get(gp["topic_id"], 0) / 3 * gap_sims[gp["topic_id"]] for gp in gaps), default=0.0)
            factors = {"coverage": round(cov, 6), "prereq_fit": round(prereq, 6), "redundancy": round(red, 6),
                       "availability": float(avail_scores.get(avail["status"], avail_scores.get("unknown", 0.5))),
                       "freshness": float(fresh_scores.get(fresh["status"], 0.3)), "faculty_priority": round(fac, 6)}
            mmc = mm_ev["courses"].get(cid)
            if mmc and mmc["factor"] is not None and mcfg["weight"] > 0:
                factors["multimodal"] = round(mmc["factor"], 6)
            scored = weighted_score(factors, {**weights, "multimodal": mcfg["weight"]})

            matched = [{"topic_id": gp["topic_id"], "text": gp["text"], "course_code": gp["course_code"],
                        "mastery": gp["mastery"], "assessments": gp["n"], "similarity": round(gap_sims[gp["topic_id"]], 4),
                        **best_module[(gp["topic_id"], cid)]}
                       for gp in gaps if gap_sims[gp["topic_id"]] > 0]
            unmatched = [{"topic_id": gp["topic_id"], "text": gp["text"], "course_code": gp["course_code"]}
                         for gp in gaps if gap_sims[gp["topic_id"]] <= 0]
            if any(m["assessments"] < 2 for m in matched):
                flags.append({"code": "thin_evidence", "message": "Some addressed gaps rest on a single assessment."})
            if snapshot["unmatched_versions"]:
                flags.append({"code": "partial_matching", "message": "Some gap topics come from syllabi not yet matched with NPTEL."})
            if mmc and mmc["has_media"] and mmc["factor"] is None:
                flags.append({"code": "video_not_used", "message": "This course has analysed media, but it could not be "
                              "compared with your weak topics in this run (see the multimodal notes)."})
            item = {"nptel_course_id": cid, "title": course["title"], "factors": factors, **scored,
                    "matched_gaps": matched, "unmatched_gaps": unmatched, "prerequisites": pre_details,
                    "availability": avail, "freshness": fresh, "flags": flags,
                    "multimodal": {"weight": mcfg["weight"], "used": "multimodal" in factors,
                                   **({k: mmc[k] for k in ("has_media", "media", "factor", "gaps", "speech_used",
                                                           "visual_used")} if mmc else {"has_media": False})}}
            item["modalities"] = multimodal_service.modalities(item, mmc, trend_by_topic, mcfg)
            items.append(item)

        items.sort(key=lambda x: (-x["score"], -x["factors"]["coverage"], x["title"]))

    thr_full = conn.execute("SELECT calibration FROM similarity_thresholds WHERE active = 1").fetchone()
    calibrated = bool(thr_full and thr_full["calibration"] == "evaluated")
    with transaction(conn):
        run_id = rows.insert(conn, "recommendation_runs", {
            "student_id": student_id, "weight_set_id": weights_row["id"],
            "threshold_id": thr_row[0] if thr_row else None, "status": "completed",
            "data_snapshot_json": json.dumps(snapshot, default=str), "created_by": user_id})
        for rank, it in enumerate(items, start=1):
            details = {k: it[k] for k in ("factors", "contributions", "raw", "matched_gaps", "unmatched_gaps",
                                          "prerequisites", "availability", "freshness", "multimodal", "modalities")}
            conf_value = confidence_ai.compute(details, thresholds_calibrated=calibrated)["value"]
            conn.execute("INSERT INTO recommendations (run_id, nptel_course_id, rank, recommended, score, confidence, "
                         "factors_json, uncertainty_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (run_id, it["nptel_course_id"], rank, 1 if rank <= k else 0, it["score"], conf_value,
                          json.dumps(details, default=str), json.dumps(it["flags"])))
        log_event(conn, "recommendations_generated", user_id=user_id, entity_type="student", entity_id=student_id,
                  details={"run_id": run_id, "candidates": len(items), "recommended": min(k, len(items)),
                           "reason": snapshot["reason"], "weight_set_id": weights_row["id"]})
    return run_id


def latest(conn, student_id: int) -> dict:
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    run = conn.execute(
        """SELECT r.*, u.full_name AS created_by_name FROM recommendation_runs r LEFT JOIN users u ON u.id = r.created_by
           WHERE r.student_id = ? ORDER BY r.id DESC LIMIT 1""", (student_id,)).fetchone()
    if run is None:
        return {"run": None, "recommended": [], "other_candidates": []}
    snap = json.loads(run["data_snapshot_json"] or "{}")
    thr_row = rows.get(conn, "similarity_thresholds", run["threshold_id"]) if run["threshold_id"] else None
    calibrated_now = bool(thr_row and thr_row["calibration"] == "evaluated")
    out_items = []
    for r in conn.execute(
            """SELECT rec.*, n.title, n.external_id, n.institute, n.url, n.duration_weeks, n.provider, n.self_paced
               FROM recommendations rec JOIN nptel_courses n ON n.id = rec.nptel_course_id
               WHERE rec.run_id = ? ORDER BY rec.rank""", (run["id"],)):
        d = json.loads(r["factors_json"])
        cval = r["confidence"]
        if cval is None:
            cval = confidence_ai.compute(d, thresholds_calibrated=calibrated_now)["value"]
        out_items.append({"id": r["id"], "rank": r["rank"], "recommended": bool(r["recommended"]), "score": r["score"],
                          "confidence": cval,
                          "confidence_level": "high" if cval >= 0.75 else "medium" if cval >= 0.5 else "low",
                          "nptel_course_id": r["nptel_course_id"], "title": r["title"], "external_id": r["external_id"],
                          "institute": r["institute"], "url": r["url"],
                          "duration_weeks": r["duration_weeks"], "provider": r["provider"], **d, "flags": json.loads(r["uncertainty_json"] or "[]")})
    reason = snap.get("reason")
    return {
        "run": {"id": run["id"], "created_at": run["created_at"], "created_by_name": run["created_by_name"],
                "weights": snap.get("weights"), "weight_set_id": run["weight_set_id"], "formula": snap.get("formula"),
                "top_k": snap.get("top_k"), "gaps": snap.get("gaps", []), "reason": reason,
                "reason_text": REASONS.get(reason) if reason else None,
                "unmatched_versions": snap.get("unmatched_versions", []),
                "multimodal": snap.get("multimodal"),
                "score_note": "Scores are heuristic rankings from weighted factors, not probabilities."},
        "recommended": [i for i in out_items if i["recommended"]],
        "other_candidates": [i for i in out_items if not i["recommended"]],
    }
