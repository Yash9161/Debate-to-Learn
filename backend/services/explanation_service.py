"""Explanations, 'why not' answers and confidence for recommendations.

Everything is derived from what a recommendation run stored (factors, contributions,
matched gaps, prerequisites, availability, freshness, flags) plus the run snapshot.
"""
from __future__ import annotations

import json
import sqlite3

from backend.ai import confidence as conf
from backend.ai import explainer
from backend.models import academic, rows
from backend.services import access, recommendation_service
from backend.services.errors import ServiceError, not_found


def _calibrated(conn, threshold_id: int | None) -> bool:
    if not threshold_id:
        return False
    t = rows.get(conn, "similarity_thresholds", threshold_id)
    return bool(t and t["calibration"] == "evaluated")


def _item(r: sqlite3.Row) -> dict:
    d = json.loads(r["factors_json"])
    return {"id": r["id"], "rank": r["rank"], "recommended": bool(r["recommended"]), "score": r["score"],
            "nptel_course_id": r["nptel_course_id"], "title": r["title"],
            "provider": r["provider"] if "provider" in r.keys() else "NPTEL", **d,
            "flags": json.loads(r["uncertainty_json"] or "[]"), "stored_confidence": r["confidence"]}


def _run_items(conn, run_id: int) -> list[dict]:
    return [_item(r) for r in conn.execute(
        """SELECT rec.*, n.title, n.provider FROM recommendations rec JOIN nptel_courses n ON n.id = rec.nptel_course_id
           WHERE rec.run_id = ? ORDER BY rec.rank""", (run_id,))]


def check_access(conn, viewer: sqlite3.Row, student_id: int) -> None:
    """Admin: anyone; faculty: students in their courses; student: themselves (services/access.py)."""
    if not access.can_view_student(conn, viewer, student_id):
        raise ServiceError("forbidden", access.FORBIDDEN if viewer["role"] == "faculty"
                           else "You do not have permission to see this.", 403)


def confidence_for(conn, item: dict, threshold_id: int | None) -> dict:
    return conf.compute(item, thresholds_calibrated=_calibrated(conn, threshold_id))


def _freshness(conn, run: sqlite3.Row, snap: dict, item: dict) -> dict:
    nptel = rows.get(conn, "nptel_courses", item["nptel_course_id"])
    runs = snap.get("alignment_runs", {})
    matched_at = None
    if runs:
        marks = ",".join("?" for _ in runs.values())
        matched_at = conn.execute(f"SELECT MAX(created_at) FROM alignment_runs WHERE id IN ({marks})",
                                  tuple(runs.values())).fetchone()[0]
    topic_ids = [m["topic_id"] for m in item.get("matched_gaps", [])]
    evidence_at = None
    if topic_ids:
        marks = ",".join("?" for _ in topic_ids)
        evidence_at = conn.execute(f"SELECT MAX(COALESCE(assessed_on, substr(created_at, 1, 10))) FROM topic_evidence "
                                   f"WHERE student_id = ? AND topic_id IN ({marks})", (run["student_id"], *topic_ids)).fetchone()[0]
    return {"recommendation_generated_at": run["created_at"], "matching_run_at": matched_at,
            "latest_evidence_on": evidence_at, "nptel_last_verified": nptel["last_verified_date"] if nptel else None,
            "nptel_updated_at": nptel["updated_at"] if nptel else None}


def explanation(conn, rec_id: int, *, viewer: sqlite3.Row) -> dict:
    r = conn.execute("""SELECT rec.*, n.title, n.provider, run.student_id, run.threshold_id, run.data_snapshot_json, run.created_at AS run_at,
                               run.id AS run_id FROM recommendations rec JOIN nptel_courses n ON n.id = rec.nptel_course_id
                        JOIN recommendation_runs run ON run.id = rec.run_id WHERE rec.id = ?""", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    check_access(conn, viewer, r["student_id"])
    snap = json.loads(r["data_snapshot_json"] or "{}")
    item = _item(r)
    run = conn.execute("SELECT * FROM recommendation_runs WHERE id = ?", (r["run_id"],)).fetchone()
    latest_run = conn.execute("SELECT MAX(id) FROM recommendation_runs WHERE student_id = ?", (r["student_id"],)).fetchone()[0]
    return {
        "recommendation": {"id": rec_id, "title": item["title"], "rank": item["rank"], "recommended": item["recommended"],
                           "score": item["score"], "run_id": r["run_id"], "is_latest_run": r["run_id"] == latest_run},
        "explanation": explainer.recommendation(item, snap["weights"], rank=item["rank"], recommended=item["recommended"],
                                                top_k=snap.get("top_k", 5)),
        "confidence": confidence_for(conn, item, r["threshold_id"]),
        "data_freshness": _freshness(conn, run, snap, item),
        "formula": snap.get("formula"),
        "modalities": item.get("modalities") or [],
        "multimodal_notes": (snap.get("multimodal") or {}).get("notes", []),
    }


def why_not(conn, student_id: int, nptel_course_id: int, *, viewer: sqlite3.Row) -> dict:
    if academic.get_student(conn, student_id) is None:
        raise not_found("Student")
    check_access(conn, viewer, student_id)
    course = rows.get(conn, "nptel_courses", nptel_course_id)
    if course is None:
        raise not_found("NPTEL course")
    run = conn.execute("SELECT * FROM recommendation_runs WHERE student_id = ? ORDER BY id DESC LIMIT 1",
                       (student_id,)).fetchone()
    if run is None:
        raise ServiceError("no_recommendations", "Generate recommendations first.", 409)
    snap = json.loads(run["data_snapshot_json"] or "{}")
    top_k = snap.get("top_k", 5)
    items = _run_items(conn, run["id"])
    base = {"nptel_course_id": nptel_course_id, "title": course["title"], "run_id": run["id"]}
    mine = next((i for i in items if i["nptel_course_id"] == nptel_course_id), None)

    if mine and mine["recommended"]:
        return {**base, "status": "recommended", "recommendation_id": mine["id"],
                "reasons": [f"This course is recommended (#{mine['rank']}). Open its explanation for the details."]}
    if mine:
        cutoff = next(i for i in items if i["rank"] == top_k)
        return {**base, "status": "ranked_lower", "rank": mine["rank"], "score": mine["score"],
                "reasons": explainer.why_not_ranked(mine, cutoff, rank=mine["rank"], top_k=top_k),
                "confidence": confidence_for(conn, mine, run["threshold_id"])}
    reason = snap.get("reason")
    if reason:
        return {**base, "status": "nothing_recommended", "reasons": [recommendation_service.REASONS[reason]]}

    # Not a candidate: look for the closest match below the 'weak' band in the runs used.
    gaps = {g["topic_id"]: g for g in snap.get("gaps", [])}
    runs = list(snap.get("alignment_runs", {}).values())
    reasons = ["None of your gap topics matched this course at or above the 'weak' similarity band, so it was not a candidate."]
    best = None
    if runs and gaps:
        rmarks, tmarks = ",".join("?" for _ in runs), ",".join("?" for _ in gaps)
        best = conn.execute(
            f"""SELECT a.topic_id, a.cosine, a.band FROM alignments a
                LEFT JOIN nptel_modules m ON a.target_type = 'nptel_module' AND m.id = a.target_id
                WHERE a.run_id IN ({rmarks}) AND a.topic_id IN ({tmarks})
                  AND ((a.target_type = 'nptel_module' AND m.course_id = ?) OR (a.target_type = 'nptel_course' AND a.target_id = ?))
                ORDER BY a.cosine DESC LIMIT 1""", (*runs, *gaps, nptel_course_id, nptel_course_id)).fetchone()
    if best:
        thr = rows.get(conn, "similarity_thresholds", run["threshold_id"])
        g = gaps[best["topic_id"]]
        reasons.append(f"The closest was your gap '{g['text']}' with similarity {best['cosine']:.2f}, below the weak "
                       f"threshold {thr['weak'] if thr else '—'}.")
    else:
        reasons.append("It was not among the closest matches stored for any of your gap topics in the latest matching run.")
    return {**base, "status": "not_candidate", "reasons": reasons}
