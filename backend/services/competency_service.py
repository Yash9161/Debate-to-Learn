"""Topic-level evidence and competency (mastery, gaps, insufficient evidence).

Evidence rules:
  * Only topics of APPROVED syllabus versions (rule 3).
  * Only for students enrolled in that course.
  * Faculty may record evidence only for courses they teach; admins for any course.
  * A score given against a course outcome (CO) is applied to every topic linked to
    that CO in the version, and remembered as "via COn".
Competency rules:
  * Mastery is a heuristic share of marks, never a probability; CGPA/grades are not used.
  * Topics without enough evidence show "Insufficient evidence" and are never gaps.
"""
from __future__ import annotations

import re
import sqlite3

from backend.ai.competency import GAP, INSUFFICIENT, MET, topic_mastery
from backend.database.db import transaction
from backend.models import academic, rows, settings, users
from backend.models import syllabus as syllabus_model
from backend.services import syllabus_service
from backend.services.audit_service import log_event
from backend.services.crud import check_foreign_keys
from backend.services.errors import ServiceError, not_found
from backend.services.fields import Field, FieldError, clean

MASTERY_NOTE = ("Mastery = marks obtained ÷ marks available across this topic's assessments. It is a heuristic "
                "summary of recorded evidence, not a probability. Course grades and CGPA are not used.")

EVIDENCE_FIELDS = {
    "student_id": Field("fk", required=True, fk_table="students", label="Student"),
    "topic_id": Field("fk", fk_table="topics", label="Topic"),
    "version_id": Field("fk", fk_table="syllabus_versions", label="Syllabus version"),
    "outcome_code": Field("str", max_length=6, label="Course outcome"),
    "assessment_name": Field("str", required=True, max_length=120, label="Assessment"),
    "score": Field("float", required=True, minimum=0, maximum=10000, label="Score"),
    "max_score": Field("float", required=True, minimum=0.01, maximum=10000, label="Max score"),
    "assessed_on": Field("date", label="Assessed on"),
}


def _settings(conn) -> tuple[int, float]:
    return (int(settings.get(conn, "competency.min_assessments_per_topic")),
            float(settings.get(conn, "competency.mastery_threshold")))


# ---------------------------------------------------------------- recording evidence
def _resolve_topics(conn, values: dict) -> tuple[list[int], int, str | None]:
    """Return (topic_ids, version_id, outcome_code) for a direct topic or a CO in a version."""
    if values.get("topic_id"):
        if values.get("outcome_code"):
            raise FieldError("outcome_code", "Give either a topic or a course outcome, not both.")
        t = conn.execute("SELECT version_id FROM topics WHERE id = ?", (values["topic_id"],)).fetchone()
        return [values["topic_id"]], t[0], None
    code = re.sub(r"[\s.\-]", "", values.get("outcome_code") or "").upper()
    if not code:
        raise FieldError("topic_id", "Give a topic or a course outcome (CO) code.")
    if not values.get("version_id"):
        raise FieldError("version_id", "A syllabus version is needed when scores are given per course outcome.")
    oc = conn.execute("SELECT id FROM learning_outcomes WHERE version_id = ? AND code = ?",
                      (values["version_id"], code)).fetchone()
    if oc is None:
        raise FieldError("outcome_code", f"Outcome {code} is not defined in this syllabus version.")
    topic_ids = [r[0] for r in conn.execute("SELECT topic_id FROM topic_outcomes WHERE outcome_id = ? ORDER BY topic_id",
                                            (oc[0],))]
    if not topic_ids:
        raise FieldError("outcome_code", f"No topics are linked to {code}; link topics to it in the syllabus first.")
    return topic_ids, values["version_id"], code


def record_evidence(conn, data: dict, *, user: sqlite3.Row, source: str = "manual") -> list[int]:
    values = clean(EVIDENCE_FIELDS, data)
    check_foreign_keys(conn, EVIDENCE_FIELDS, values)
    if values["score"] > values["max_score"]:
        raise FieldError("score", "Score cannot be greater than the maximum score.")
    topic_ids, version_id, code = _resolve_topics(conn, values)
    v = syllabus_model.get_version(conn, version_id)
    if v["status"] != "approved":
        raise FieldError("topic_id", "Evidence can only be recorded for topics of an approved syllabus.")
    if not syllabus_service.can_edit_course(conn, user, v["course_id"]):
        raise ServiceError("forbidden", "Only faculty assigned to this course (or an admin) can record its evidence.", 403)
    if not conn.execute("SELECT 1 FROM enrolments WHERE student_id = ? AND course_id = ?",
                        (values["student_id"], v["course_id"])).fetchone():
        raise FieldError("student_id", f"The student is not enrolled in {v['course_code']}.")
    ids = []
    try:
        with transaction(conn):
            for tid in topic_ids:
                ids.append(rows.insert(conn, "topic_evidence", {
                    "student_id": values["student_id"], "topic_id": tid, "assessment_name": values["assessment_name"],
                    "score": values["score"], "max_score": values["max_score"], "assessed_on": values.get("assessed_on"),
                    "source": source, "imported_by": user["id"], "outcome_code": code}))
            log_event(conn, "evidence_recorded", user_id=user["id"], entity_type="student", entity_id=values["student_id"],
                      details={"topics": topic_ids, "assessment": values["assessment_name"], "via": code,
                               "score": values["score"], "max_score": values["max_score"], "source": source})
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc):
            raise FieldError("assessment_name",
                             f"'{values['assessment_name']}' is already recorded for this student and topic.") from exc
        raise
    return ids


def delete_evidence(conn, evidence_id: int, *, user: sqlite3.Row) -> None:
    row = conn.execute("""SELECT e.*, v.course_id FROM topic_evidence e JOIN topics t ON t.id = e.topic_id
                          JOIN syllabus_versions v ON v.id = t.version_id WHERE e.id = ?""", (evidence_id,)).fetchone()
    if row is None:
        raise not_found("Evidence record")
    if not syllabus_service.can_edit_course(conn, user, row["course_id"]):
        raise ServiceError("forbidden", "Only faculty assigned to this course (or an admin) can delete its evidence.", 403)
    with transaction(conn):
        rows.delete(conn, "topic_evidence", evidence_id)
        log_event(conn, "evidence_deleted", user_id=user["id"], entity_type="student", entity_id=row["student_id"],
                  details={"topic_id": row["topic_id"], "assessment": row["assessment_name"]})


def import_evidence_row(conn, r: dict, user_id: int) -> dict:
    """One CSV/Excel row: roll_no, course_code, version_label, topic_id | co_code, assessment_name, score, max_score, assessed_on."""
    user = users.get_by_id(conn, user_id)
    roll = (r.get("roll_no") or "").strip()
    sid = rows.find_id(conn, "students", "roll_no", roll) if roll else None
    if sid is None:
        raise FieldError("roll_no", f"Roll number '{roll}' does not exist." if roll else "Roll number is required.")
    code = (r.get("course_code") or "").strip()
    cid = rows.find_id(conn, "courses", "code", code) if code else None
    if cid is None:
        raise FieldError("course_code", f"Course '{code}' does not exist." if code else "Course code is required.")
    label = (r.get("version_label") or "").strip()
    v = conn.execute("SELECT id FROM syllabus_versions WHERE course_id = ? AND version_label = ?", (cid, label)).fetchone()
    if v is None:
        raise FieldError("version_label", f"Syllabus version '{label}' does not exist for {code}.")
    topic_raw = (r.get("topic_id") or "").strip()
    if topic_raw:
        if not topic_raw.isdigit() or not conn.execute("SELECT 1 FROM topics WHERE id = ? AND version_id = ?",
                                                       (int(topic_raw), v[0])).fetchone():
            raise FieldError("topic_id", f"Topic {topic_raw} is not part of {code} {label}. Use the topic reference sheet.")
    ids = record_evidence(conn, {
        "student_id": sid, "topic_id": topic_raw or None, "version_id": v[0], "outcome_code": r.get("co_code") or None,
        "assessment_name": r.get("assessment_name"), "score": r.get("score"), "max_score": r.get("max_score"),
        "assessed_on": r.get("assessed_on") or None}, user=user, source="import")
    return {"action": "created", "records": len(ids)}


# ---------------------------------------------------------------- competency views
def _evidence_by_topic(conn, student_id: int, topic_ids: list[int]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    if not topic_ids:
        return out
    marks = ",".join("?" for _ in topic_ids)
    for e in conn.execute(f"""SELECT e.id, e.topic_id, e.assessment_name, e.score, e.max_score, e.assessed_on,
                                     e.source, e.outcome_code, e.is_sample, u.full_name AS recorded_by
                              FROM topic_evidence e LEFT JOIN users u ON u.id = e.imported_by
                              WHERE e.student_id = ? AND e.topic_id IN ({marks})
                              ORDER BY e.assessed_on, e.id""", (student_id, *topic_ids)):
        out.setdefault(e["topic_id"], []).append(dict(e))
    return out


def _choose_version(conn, course_id: int, student_id: int) -> sqlite3.Row | None:
    """Latest approved version the student has evidence for; otherwise the latest approved version."""
    return conn.execute(
        """SELECT v.id, v.version_label, v.approved_at, v.is_sample FROM syllabus_versions v
           WHERE v.course_id = ? AND v.status = 'approved'
           ORDER BY EXISTS (SELECT 1 FROM topic_evidence e JOIN topics t ON t.id = e.topic_id
                            WHERE t.version_id = v.id AND e.student_id = ?) DESC,
                    v.approved_at DESC, v.id DESC LIMIT 1""", (course_id, student_id)).fetchone()


def student_competency(conn, student_id: int, *, viewer: sqlite3.Row | None = None) -> dict:
    student = academic.get_student(conn, student_id)
    if student is None:
        raise not_found("Student")
    min_n, threshold = _settings(conn)
    courses = conn.execute(
        """SELECT DISTINCT c.id, c.code, c.title, c.is_sample FROM enrolments e JOIN courses c ON c.id = e.course_id
           WHERE e.student_id = ? ORDER BY c.code""", (student_id,)).fetchall()
    out_courses, gaps = [], []
    totals = {"topics": 0, "met": 0, "gap": 0, "insufficient": 0}
    for c in courses:
        v = _choose_version(conn, c["id"], student_id)
        entry = {"course_id": c["id"], "course_code": c["code"], "course_title": c["title"], "is_sample": c["is_sample"],
                 "version": None, "topics": [], "counts": {"topics": 0, "met": 0, "gap": 0, "insufficient": 0},
                 "can_record": bool(viewer) and syllabus_service.can_edit_course(conn, viewer, c["id"])}
        if v is None:
            entry["note"] = "No approved syllabus yet, so topic competency cannot be assessed for this course."
            out_courses.append(entry)
            continue
        entry["version"] = {"id": v["id"], "label": v["version_label"], "is_sample": v["is_sample"]}
        topics = syllabus_model.topics(conn, v["id"])
        evidence = _evidence_by_topic(conn, student_id, [t["id"] for t in topics])
        for t in topics:
            recs = evidence.get(t["id"], [])
            m = topic_mastery(recs, min_assessments=min_n, threshold=threshold)
            item = {"topic_id": t["id"], "text": t["text"], "unit_no": t["unit_no"], "unit_title": t["unit_title"],
                    **m, "evidence": recs}
            entry["topics"].append(item)
            key = {GAP: "gap", MET: "met", INSUFFICIENT: "insufficient"}[m["status"]]
            entry["counts"][key] += 1
            entry["counts"]["topics"] += 1
            if m["status"] == GAP:
                gaps.append({"course_code": c["code"], "topic_id": t["id"], "text": t["text"], "mastery": m["mastery"],
                             "n": m["n"]})
        for k in totals:
            totals[k] += entry["counts"][k]
        out_courses.append(entry)
    gaps.sort(key=lambda g: (g["mastery"], g["course_code"]))
    return {
        "student": {"id": student["id"], "roll_no": student["roll_no"], "full_name": student["full_name"],
                    "is_sample": student["is_sample"]},
        "settings": {"min_assessments": min_n, "mastery_threshold": threshold},
        "totals": totals, "gaps": gaps, "courses": out_courses,
        "evidence_coverage": round((totals["met"] + totals["gap"]) / totals["topics"], 4) if totals["topics"] else None,
        "note": MASTERY_NOTE,
    }


def course_summary(conn, course_id: int, *, user: sqlite3.Row, version_id: int | None = None) -> dict:
    """Class view for one course: per topic, how many students met / have a gap / lack evidence."""
    course = rows.get(conn, "courses", course_id)
    if course is None:
        raise not_found("Course")
    if not syllabus_service.can_edit_course(conn, user, course_id):
        raise ServiceError("forbidden", "Only faculty assigned to this course (or an admin) can view its class summary.", 403)
    min_n, threshold = _settings(conn)
    students = conn.execute(
        """SELECT DISTINCT s.id, s.roll_no, u.full_name, s.is_sample FROM enrolments e
           JOIN students s ON s.id = e.student_id JOIN users u ON u.id = s.user_id
           WHERE e.course_id = ? ORDER BY s.roll_no""", (course_id,)).fetchall()
    # Same rule as the student view: by default the approved version with the most recorded
    # evidence, then the most recently approved one. Any approved version can be chosen.
    versions = [dict(r) for r in conn.execute(
        """SELECT v.id, v.version_label, v.is_sample, v.approved_at,
                  (SELECT COUNT(*) FROM topic_evidence e JOIN topics t ON t.id = e.topic_id
                   WHERE t.version_id = v.id) AS evidence_count
           FROM syllabus_versions v WHERE v.course_id = ? AND v.status = 'approved'
           ORDER BY evidence_count DESC, v.approved_at DESC, v.id DESC""", (course_id,))]
    base = {"course": {"id": course_id, "code": course["code"], "title": course["title"], "is_sample": course["is_sample"]},
            "settings": {"min_assessments": min_n, "mastery_threshold": threshold},
            "students": [dict(s) for s in students], "versions": versions, "version": None, "topics": [],
            "note": MASTERY_NOTE}
    if not versions:
        base["message"] = "This course has no approved syllabus yet."
        return base
    if version_id is not None:
        v = next((x for x in versions if x["id"] == version_id), None)
        if v is None:
            raise FieldError("version_id", "That is not an approved syllabus version of this course.")
    else:
        v = versions[0]
    base["version"] = dict(v)
    topics = syllabus_model.topics(conn, v["id"])
    per_student = {s["id"]: _evidence_by_topic(conn, s["id"], [t["id"] for t in topics]) for s in students}
    for t in topics:
        counts = {"met": 0, "gap": 0, "insufficient": 0}
        masteries = []
        for s in students:
            m = topic_mastery(per_student[s["id"]].get(t["id"], []), min_assessments=min_n, threshold=threshold)
            counts[{GAP: "gap", MET: "met", INSUFFICIENT: "insufficient"}[m["status"]]] += 1
            if m["mastery"] is not None:
                masteries.append(m["mastery"])
        base["topics"].append({"topic_id": t["id"], "text": t["text"], "unit_no": t["unit_no"], **counts,
                               "mean_mastery": round(sum(masteries) / len(masteries), 4) if masteries else None})
    return base


def topic_reference(conn, version_id: int) -> list[dict]:
    v = syllabus_model.get_version(conn, version_id)
    if v is None:
        raise not_found("Syllabus version")
    links = syllabus_model.topic_outcome_codes(conn, version_id)
    return [{"course_code": v["course_code"], "version_label": v["version_label"], "topic_id": t["id"],
             "unit_no": t["unit_no"], "topic": t["text"], "outcomes": " ".join(links.get(t["id"], []))}
            for t in syllabus_model.topics(conn, version_id)]
