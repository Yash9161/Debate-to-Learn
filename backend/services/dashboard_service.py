"""Dashboard aggregates. Every number is computed from the database at request time;
student and faculty figures reuse the same services as the detail pages so they agree."""
from __future__ import annotations

from datetime import date, timedelta

from backend.models import academic
from backend.services import (academic_service, competency_service, honours_service, nptel_service, path_service,
                              recommendation_service)
from backend.services.errors import not_found


def _count(conn, sql: str, *params) -> int:
    return conn.execute(sql, params).fetchone()[0]


# ---------------------------------------------------------------- student
def student(conn, student_id: int) -> dict:
    rec = academic_service.student_record(conn, student_id)
    comp = competency_service.student_competency(conn, student_id)
    recs = recommendation_service.latest(conn, student_id)
    path = path_service.latest(conn, student_id)["path"]
    hon = honours_service.evaluate(conn, student_id)
    top = recs["recommended"][0] if recs["recommended"] else None
    s = rec["summary"]
    return {
        "student": {"full_name": rec["student"]["full_name"], "roll_no": rec["student"]["roll_no"],
                    "is_sample": rec["student"]["is_sample"]},
        "record": {"cgpa": s["cgpa"], "cgpa_reason": s["cgpa_reason"], "credits_earned": s["credits_earned"],
                   "backlogs": len(s["backlogs"]), "sgpa": s["sgpa"], "grade_scale_status": rec["grade_scale_status"]},
        "competency": {**comp["totals"], "coverage": comp["evidence_coverage"],
                       "by_course": [{"course_code": c["course_code"], **c["counts"]} for c in comp["courses"]],
                       "top_gaps": comp["gaps"][:5]},
        "recommendations": {"generated_at": recs["run"]["created_at"] if recs["run"] else None,
                            "reason_text": recs["run"]["reason_text"] if recs["run"] else None,
                            "recommended": len(recs["recommended"]),
                            "top": ({"title": top["title"], "score": top["score"], "confidence": top["confidence"],
                                     "confidence_level": top["confidence_level"], "is_sample": top["is_sample"]} if top else None)},
        "path": ({"status": path["status"], "steps": len(path["steps"]), "outdated": path["outdated"]} if path else None),
        "honours": {"status": hon["status"], "provisional": hon.get("provisional", False), "headline": hon["headline"]},
    }


# ---------------------------------------------------------------- faculty
def faculty(conn, user) -> dict:
    fid = academic.faculty_id_for_user(conn, user["id"])
    if fid is None:
        raise not_found("Faculty profile (ask an admin to create it)")
    courses = []
    gap_topics = []
    for c in conn.execute("""SELECT DISTINCT c.id, c.code, c.title, c.is_sample FROM faculty_courses fc
                             JOIN courses c ON c.id = fc.course_id WHERE fc.faculty_id = ? ORDER BY c.code""", (fid,)):
        summ = competency_service.course_summary(conn, c["id"], user=user)
        totals = {"met": sum(t["met"] for t in summ["topics"]), "gap": sum(t["gap"] for t in summ["topics"]),
                  "insufficient": sum(t["insufficient"] for t in summ["topics"])}
        for t in summ["topics"]:
            if t["gap"]:
                gap_topics.append({"course_code": c["code"], "text": t["text"], "students_with_gap": t["gap"],
                                   "mean_mastery": t["mean_mastery"]})
        courses.append({
            "id": c["id"], "code": c["code"], "title": c["title"], "is_sample": c["is_sample"],
            "students": len(summ["students"]),
            "approved_versions": _count(conn, "SELECT COUNT(*) FROM syllabus_versions WHERE course_id = ? AND status = 'approved'", c["id"]),
            "draft_versions": _count(conn, "SELECT COUNT(*) FROM syllabus_versions WHERE course_id = ? AND status IN ('draft','extraction_failed')", c["id"]),
            "matched": bool(summ["version"]) and _count(conn, "SELECT COUNT(*) FROM alignment_runs WHERE version_id = ?", summ["version"]["id"]) > 0,
            "competency": totals})
    gap_topics.sort(key=lambda g: (-g["students_with_gap"], g["mean_mastery"] if g["mean_mastery"] is not None else 1))
    return {"courses": courses, "top_gap_topics": gap_topics[:6],
            "labels_by_me": _count(conn, "SELECT COUNT(*) FROM alignment_labels WHERE labelled_by = ?", user["id"]),
            "needs_flagged": _count(conn, "SELECT COUNT(*) FROM faculty_needs WHERE faculty_id = ?", fid),
            "prerequisite_edges": _count(conn, "SELECT COUNT(*) FROM prerequisite_edges")}


# ---------------------------------------------------------------- admin
def admin(conn, embedder_status: dict) -> dict:
    roles = {r[0]: {"active": r[1], "inactive": r[2]} for r in conn.execute(
        "SELECT role, SUM(is_active = 1), SUM(is_active = 0) FROM users GROUP BY role")}
    syllabi = {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM syllabus_versions GROUP BY status")}
    nptel = nptel_service.list_courses(conn, q=None, status=None)
    fresh, avail = {}, {}
    for n in nptel:
        fresh[n["freshness"]["status"]] = fresh.get(n["freshness"]["status"], 0) + 1
        avail[n["availability"]["status"]] = avail.get(n["availability"]["status"], 0) + 1
    paths = {r[0]: r[1] for r in conn.execute(
        """SELECT p.status, COUNT(*) FROM learning_paths p
           WHERE p.id IN (SELECT MAX(id) FROM learning_paths GROUP BY student_id) GROUP BY p.status""")}
    judged = sum(v for k, v in paths.items() if k != "empty")
    thr = conn.execute("SELECT strong, partial, weak, calibration, eval_f1, eval_n FROM similarity_thresholds WHERE active = 1").fetchone()
    hon = conn.execute("""SELECT s.name, s.status, (SELECT COUNT(*) FROM honours_rules r WHERE r.rule_set_id = s.id) AS rules
                          FROM honours_rule_sets s WHERE s.active = 1""").fetchone()
    start = date.today() - timedelta(days=13)
    by_day = {r[0]: r[1] for r in conn.execute(
        "SELECT substr(created_at, 1, 10) d, COUNT(*) FROM activity_log WHERE substr(created_at, 1, 10) >= ? GROUP BY d",
        (start.isoformat(),))}
    activity = [{"date": (start + timedelta(days=i)).isoformat(), "events": by_day.get((start + timedelta(days=i)).isoformat(), 0)}
                for i in range(14)]
    return {
        "users": roles,
        "academic": {"departments": _count(conn, "SELECT COUNT(*) FROM departments"),
                     "programs": _count(conn, "SELECT COUNT(*) FROM programs"),
                     "courses": _count(conn, "SELECT COUNT(*) FROM courses"),
                     "students": _count(conn, "SELECT COUNT(*) FROM students"),
                     "faculty": _count(conn, "SELECT COUNT(*) FROM faculty"),
                     "enrolments": _count(conn, "SELECT COUNT(*) FROM enrolments")},
        "syllabi": syllabi,
        "nptel": {"courses": len(nptel), "modules": _count(conn, "SELECT COUNT(*) FROM nptel_modules"),
                  "freshness": fresh, "availability": avail},
        "evidence": {"records": _count(conn, "SELECT COUNT(*) FROM topic_evidence"),
                     "students_with_evidence": _count(conn, "SELECT COUNT(DISTINCT student_id) FROM topic_evidence")},
        "recommendations": {"runs": _count(conn, "SELECT COUNT(*) FROM recommendation_runs"),
                            "students_with_runs": _count(conn, "SELECT COUNT(DISTINCT student_id) FROM recommendation_runs"),
                            "runs_last_30_days": _count(conn, "SELECT COUNT(*) FROM recommendation_runs WHERE created_at >= ?",
                                                        (date.today() - timedelta(days=30)).isoformat())},
        "paths": {"latest_by_status": paths, "judged": judged,
                  "feasible_share": round(paths.get("feasible", 0) / judged, 4) if judged else None},
        "matching": {"runs": _count(conn, "SELECT COUNT(*) FROM alignment_runs"),
                     "labels": _count(conn, "SELECT COUNT(*) FROM alignment_labels"),
                     "thresholds": dict(thr) if thr else None, "model": embedder_status},
        "honours": dict(hon) if hon else None,
        "activity_14_days": activity,
        "sample_data_present": any(conn.execute(f"SELECT 1 FROM {t} WHERE is_sample = 1 LIMIT 1").fetchone()
                                   for t in ("users", "courses", "nptel_courses", "students")),
    }
