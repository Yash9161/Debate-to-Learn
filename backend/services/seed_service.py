"""College seed: 10 faculty, 100 students and 10 NPTEL-based subjects, added as one removable batch.

Decided by Yash (2026-12-14): the seeded people are kept in the main database as real data, after a backup, and the
seed must be reversible. Every row the seed creates is listed in seed_rows, so remove() deletes exactly those rows
(and what was later recorded about them) and nothing else.

What is taken from where:
  * subjects: the codes and titles in database/seed/college_v2.json (6 from the college's NPTEL elective list, 4 added
    from the same field); each subject's syllabus is the weekly outline of its NPTEL course as already stored by the
    catalogue collector. If a course or its outline is missing from the catalogue, the seed stops; nothing is invented.
  * people, USNs and topic marks: generated with a fixed random seed (same input, same output).
"""
from __future__ import annotations

import html
import json
import random
import re
import sqlite3
from datetime import date, timedelta
from itertools import product
from pathlib import Path

from backend.database.db import transaction
from backend.services.audit_service import log_event

SPEC_FILE = Path(__file__).resolve().parents[2] / "database" / "seed" / "college_v2.json"
MAX_TOPIC_LEN = 300


class SeedError(Exception):
    """A seed cannot be applied or removed; the message says why. Nothing was changed."""


def load_spec(path: Path | str = SPEC_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _clean(text: str | None) -> str:
    return " ".join(html.unescape(text or "").split())


_LECTURE_PREFIX = re.compile(r"^(lecture|lec)\.?\s*\d+\s*[:.\-–]\s*", re.I)


def _lecture(text: str) -> str:
    """'Lecture 27: Cloud Computing: Security II' -> 'Cloud Computing: Security II'."""
    return _LECTURE_PREFIX.sub("", _clean(text)) or _clean(text)


# ---------------------------------------------------------------- pure planning
def topics_from_modules(modules: list[dict]) -> list[dict]:
    """One topic per lecture of each NPTEL week; the week title when no lecture list is stored.

    modules: [{"week_no", "title", "topics_text"}] in week order. Weeks named only "Week N" with no lectures give no
    topic (there is nothing real to name it by)."""
    out = []
    for m in modules:
        title = _clean(m["title"])
        lectures = [_lecture(x) for x in (m.get("topics_text") or "").split(";")]
        lectures = [x for x in lectures if x]
        if not lectures and title.lower().startswith("week") and len(title.split()) <= 2:
            continue
        for text in (lectures or [title]):
            out.append({"unit_no": m["week_no"], "unit_title": title, "text": text[:MAX_TOPIC_LEN]})
    return out


def people(spec: dict, rng: random.Random) -> tuple[list[dict], list[dict]]:
    """Faculty and students with unique names, usernames, employee codes and USNs."""
    names = list(product(spec["first_names"], spec["last_names"]))
    need = spec["faculty_count"] + spec["student_count"]
    if need > len(names):
        raise SeedError(f"Only {len(names)} unique names for {need} people; add names to the seed file.")
    rng.shuffle(names)
    faculty = []
    for i in range(spec["faculty_count"]):
        first, last = names[i]
        faculty.append({"full_name": f"{rng.choice(spec['faculty_titles'])} {first} {last}",
                        "username": f"{first}.{last}".lower(), "employee_code": f"CSE-F{101 + i}",
                        "designation": spec["designations"][i % len(spec["designations"])],
                        "subject": i % len(spec["subjects"])})
    students = []
    n_sub, per = len(spec["subjects"]), spec["subjects_per_student"]
    for i in range(spec["student_count"]):
        first, last = names[spec["faculty_count"] + i]
        usn = f"{spec['usn_prefix']}{i + 1:03d}"
        subjects = sorted({(i + k * (n_sub // per + 1)) % n_sub for k in range(per)})
        students.append({"full_name": f"{first} {last}", "username": usn.lower(), "roll_no": usn,
                         "subjects": subjects,
                         "ability": min(0.97, max(0.30, rng.gauss(0.68, 0.14))),
                         "trend": rng.choice([-0.02, 0.0, 0.0, 0.015])})   # per week: falling, flat or rising
    return faculty, students


def marks(student: dict, topics: list[dict], *, weeks: int, start: date, rng: random.Random,
          difficulty: dict[int, float]) -> list[dict]:
    """Weekly quiz marks (out of 10) for the first three topics of each assessed week; about 5% are missing."""
    offset = rng.gauss(0, 0.07)
    by_week: dict[int, list[int]] = {}
    for idx, t in enumerate(topics):
        by_week.setdefault(t["unit_no"] or 0, []).append(idx)
    out = []
    for week in sorted(w for w in by_week if 1 <= w <= weeks):
        for idx in by_week[week][:3]:
            if rng.random() < 0.05:
                continue
            frac = student["ability"] + offset - difficulty[idx] + student["trend"] * (week - 1) + rng.gauss(0, 0.06)
            score = round(min(1.0, max(0.0, frac)) * 20) / 2               # 0..10 in half marks
            out.append({"topic": idx, "assessment_name": f"Week {week} quiz", "score": score, "max_score": 10,
                        "assessed_on": (start + timedelta(days=week * 7 + 4)).isoformat()})
    return out


# ---------------------------------------------------------------- database
class _Tracker:
    def __init__(self, conn, batch_id):
        self.conn, self.batch_id, self.counts = conn, batch_id, {}

    def insert(self, table: str, sql: str, params: tuple) -> int:
        row_id = self.conn.execute(sql, params).lastrowid
        self.conn.execute("INSERT INTO seed_rows (batch_id, table_name, row_id) VALUES (?, ?, ?)",
                          (self.batch_id, table, row_id))
        self.counts[table] = self.counts.get(table, 0) + 1
        return row_id


def _catalogue(conn, subjects: list[dict]) -> dict[str, dict]:
    found, problems = {}, []
    for s in subjects:
        c = conn.execute("SELECT id, title, url FROM nptel_courses WHERE external_id = ?", (s["nptel_id"],)).fetchone()
        if c is None:
            problems.append(f"{s['code']}: NPTEL course {s['nptel_id']} is not in the catalogue")
            continue
        mods = [dict(r) for r in conn.execute(
            "SELECT week_no, title, topics_text FROM nptel_modules WHERE course_id = ? "
            "ORDER BY COALESCE(week_no, 999), id", (c["id"],))]
        topics = topics_from_modules(mods)
        if not topics:
            problems.append(f"{s['code']}: NPTEL course {s['nptel_id']} has no weekly outline in the catalogue")
            continue
        found[s["code"]] = {"url": c["url"], "topics": topics}
    if problems:
        raise SeedError("Collect these courses' details first (Admin > Course catalogue), then run the seed again: "
                        + "; ".join(problems))
    return found


def _conflicts(conn, spec, faculty, students) -> list[str]:
    def taken(sql, values):
        return [v for v in values if conn.execute(sql, (v,)).fetchone()]
    out = []
    out += [f"course code {v}" for v in taken("SELECT 1 FROM courses WHERE code = ?", [s["code"] for s in spec["subjects"]])]
    out += [f"username {v}" for v in taken("SELECT 1 FROM users WHERE username = ?",
                                           [p["username"] for p in faculty + students])]
    out += [f"USN {v}" for v in taken("SELECT 1 FROM students WHERE roll_no = ?", [p["roll_no"] for p in students])]
    out += [f"employee code {v}" for v in taken("SELECT 1 FROM faculty WHERE employee_code = ?",
                                                [p["employee_code"] for p in faculty])]
    return out


def preview(conn: sqlite3.Connection, spec: dict) -> dict:
    """What apply() would add, and why it cannot yet (if so). Changes nothing."""
    faculty, students = people(spec, random.Random(2026))
    out = {"batch": spec["batch"], "faculty": len(faculty), "students": len(students), "subjects": [],
           "problems": [f"already in the database: {c}" for c in _conflicts(conn, spec, faculty, students)]}
    try:
        outlines = _catalogue(conn, spec["subjects"])
    except SeedError as exc:
        out["problems"].append(str(exc))
        outlines = {}
    out["subjects"] = [{"code": s["code"], "title": s["title"], "nptel_id": s["nptel_id"],
                        "topics": len(outlines.get(s["code"], {}).get("topics", []))} for s in spec["subjects"]]
    return out


def apply(conn: sqlite3.Connection, spec: dict, *, password_hash: str, backup_file: str | None = None,
          rng_seed: int = 2026) -> dict:
    """Add the whole batch in one transaction. Raises SeedError (nothing changed) if it cannot."""
    old = conn.execute("SELECT id, status FROM seed_batches WHERE name = ?", (spec["batch"],)).fetchone()
    if old is not None and old["status"] != "removed":
        raise SeedError(f"Seed batch '{spec['batch']}' is already in the database. Remove it first to seed again.")
    rng = random.Random(rng_seed)
    faculty, students = people(spec, rng)
    clash = _conflicts(conn, spec, faculty, students)
    if clash:
        raise SeedError("These already exist, so nothing was added: " + ", ".join(clash[:10])
                        + (f" and {len(clash) - 10} more" if len(clash) > 10 else ""))
    outlines = _catalogue(conn, spec["subjects"])
    start = date.fromisoformat(spec["period"]["start_date"])

    with transaction(conn):
        if old is not None:
            conn.execute("DELETE FROM seed_batches WHERE id = ?", (old["id"],))
        batch_id = conn.execute("INSERT INTO seed_batches (name, description, backup_file) VALUES (?, ?, ?)",
                                (spec["batch"], spec.get("description"), backup_file)).lastrowid
        t = _Tracker(conn, batch_id)

        d, p, per = spec["department"], spec["program"], spec["period"]
        row = conn.execute("SELECT id FROM departments WHERE code = ?", (d["code"],)).fetchone()
        dept = row["id"] if row else t.insert("departments", "INSERT INTO departments (code, name) VALUES (?, ?)",
                                               (d["code"], d["name"]))
        row = conn.execute("SELECT id FROM programs WHERE department_id = ? AND code = ?", (dept, p["code"])).fetchone()
        prog = row["id"] if row else t.insert(
            "programs", "INSERT INTO programs (department_id, code, name, degree, duration_semesters) "
                        "VALUES (?, ?, ?, ?, ?)", (dept, p["code"], p["name"], p["degree"], p["duration_semesters"]))
        row = conn.execute("SELECT id FROM academic_periods WHERE code = ?", (per["code"],)).fetchone()
        period = row["id"] if row else t.insert(
            "academic_periods", "INSERT INTO academic_periods (code, label, start_date, end_date) VALUES (?, ?, ?, ?)",
            (per["code"], per["label"], per["start_date"], per["end_date"]))

        subjects = []
        for s in spec["subjects"]:
            cid = t.insert("courses", "INSERT INTO courses (department_id, code, title, credits, course_type) "
                                      "VALUES (?, ?, ?, ?, 'elective')", (dept, s["code"], s["title"], spec["credits"]))
            vid = t.insert("syllabus_versions",
                           "INSERT INTO syllabus_versions (course_id, version_label, regulation, effective_period_id, "
                           "status, source, source_file) VALUES (?, ?, ?, ?, 'draft', 'import', ?)",
                           (cid, f"NPTEL-{s['nptel_id']}", "NPTEL course outline", period, outlines[s["code"]]["url"]))
            topic_ids = [t.insert("topics", "INSERT INTO topics (version_id, unit_no, unit_title, order_no, text) "
                                            "VALUES (?, ?, ?, ?, ?)", (vid, x["unit_no"], x["unit_title"], i + 1, x["text"]))
                         for i, x in enumerate(outlines[s["code"]]["topics"])]
            conn.execute("UPDATE syllabus_versions SET status = 'approved', "
                         "approved_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (vid,))
            subjects.append({"course_id": cid, "topics": outlines[s["code"]]["topics"], "topic_ids": topic_ids,
                             "difficulty": {i: rng.gauss(0, 0.08) for i in range(len(topic_ids))}})

        for f in faculty:
            uid = t.insert("users", "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'faculty', ?)",
                           (f["username"], password_hash, f["full_name"]))
            fid = t.insert("faculty", "INSERT INTO faculty (user_id, department_id, employee_code, designation, expertise) "
                                      "VALUES (?, ?, ?, ?, ?)",
                           (uid, dept, f["employee_code"], f["designation"], spec["subjects"][f["subject"]]["title"]))
            t.insert("faculty_courses", "INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)",
                     (fid, subjects[f["subject"]]["course_id"], period))

        for st in students:
            uid = t.insert("users", "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'student', ?)",
                           (st["username"], password_hash, st["full_name"]))
            sid = t.insert("students", "INSERT INTO students (user_id, program_id, roll_no, admission_year, current_semester) "
                                       "VALUES (?, ?, ?, ?, ?)",
                           (uid, prog, st["roll_no"], spec["admission_year"], spec["current_semester"]))
            for k in st["subjects"]:
                sub = subjects[k]
                t.insert("enrolments", "INSERT INTO enrolments (student_id, course_id, period_id, status) "
                                       "VALUES (?, ?, ?, 'enrolled')", (sid, sub["course_id"], period))
                for m in marks(st, sub["topics"], weeks=spec["weeks_assessed"], start=start, rng=rng,
                               difficulty=sub["difficulty"]):
                    t.insert("topic_evidence",
                             "INSERT INTO topic_evidence (student_id, topic_id, assessment_name, score, max_score, "
                             "assessed_on, source) VALUES (?, ?, ?, ?, ?, ?, 'seed')",
                             (sid, sub["topic_ids"][m["topic"]], m["assessment_name"], m["score"], m["max_score"],
                              m["assessed_on"]))

        summary = {"batch": spec["batch"], "backup_file": backup_file, "added": dict(sorted(t.counts.items())),
                   "reused": {"department": dept if "departments" not in t.counts else None,
                              "program": prog if "programs" not in t.counts else None,
                              "period": period if "academic_periods" not in t.counts else None}}
        conn.execute("UPDATE seed_batches SET summary_json = ? WHERE id = ?", (json.dumps(summary), batch_id))
        log_event(conn, "seed_applied", entity_type="seed_batch", entity_id=batch_id,
                  details={"batch": spec["batch"], **t.counts})
    return summary


# Deleted in this order; later rows depend on earlier ones being gone.
_REMOVE_ORDER = ["topic_evidence", "enrolments", "faculty_courses", "students", "faculty", "users",
                 "topics", "syllabus_versions", "courses", "academic_periods", "programs", "departments"]


def _delete_versions(conn, course_ids: list[int]) -> int:
    """Delete every syllabus version of these courses, newest descendants first (parent links are RESTRICT)."""
    n = 0
    for cid in course_ids:
        while True:
            leaves = [r[0] for r in conn.execute(
                "SELECT v.id FROM syllabus_versions v WHERE v.course_id = ? AND NOT EXISTS "
                "(SELECT 1 FROM syllabus_versions c WHERE c.parent_version_id = v.id)", (cid,))]
            if not leaves:
                break
            for vid in leaves:
                n += conn.execute("DELETE FROM syllabus_versions WHERE id = ?", (vid,)).rowcount
    return n


def remove(conn: sqlite3.Connection, name: str) -> dict:
    """Delete every row the batch created, plus what was recorded later about those people and subjects
    (marks, recommendations, paths, feedback, ratings, labels, later syllabus versions of the seeded subjects).
    A department, program or period the seed created is kept if other data now uses it."""
    batch = conn.execute("SELECT * FROM seed_batches WHERE name = ?", (name,)).fetchone()
    if batch is None:
        raise SeedError(f"No seed batch named '{name}'.")
    if batch["status"] == "removed":
        raise SeedError(f"Seed batch '{name}' was already removed on {batch['removed_at']}.")
    ids = {tbl: [r[0] for r in conn.execute("SELECT row_id FROM seed_rows WHERE batch_id = ? AND table_name = ?",
                                            (batch["id"], tbl))] for tbl in _REMOVE_ORDER}
    removed, kept = {}, []

    def run(sql, values):
        n = 0
        for i in range(0, len(values), 500):
            chunk = values[i:i + 500]
            n += conn.execute(sql.format(q=",".join("?" * len(chunk))), chunk).rowcount
        return n

    with transaction(conn):
        conn.execute("UPDATE seed_batches SET status = 'removing' WHERE id = ?", (batch["id"],))
        users, courses = ids["users"], ids["courses"]
        # what the seeded people did later (these rows block deleting the user)
        for tbl, col in [("alignment_labels", "labelled_by"), ("legacy_recommendation_feedback", "faculty_user_id"),
                         ("legacy_explanation_ratings", "rated_by")]:
            removed[tbl] = run(f"DELETE FROM {tbl} WHERE {col} IN ({{q}})", users)
        # anything later recorded against the seeded subjects
        removed["enrolments_other"] = run("DELETE FROM enrolments WHERE course_id IN ({q}) AND id NOT IN "
                                          "(SELECT row_id FROM seed_rows WHERE table_name = 'enrolments')", courses)
        for tbl in _REMOVE_ORDER:
            if tbl in ("academic_periods", "programs", "departments"):
                continue
            if tbl == "syllabus_versions":
                removed[tbl] = _delete_versions(conn, courses)   # includes later versions of the seeded subjects
                continue
            key = "rowid" if tbl == "faculty_courses" else "id"
            removed[tbl] = run(f"DELETE FROM {tbl} WHERE {key} IN ({{q}})", ids[tbl])
        for tbl in ("academic_periods", "programs", "departments"):
            for rid in ids[tbl]:
                try:
                    with transaction(conn):                      # nested: a savepoint
                        removed[tbl] = removed.get(tbl, 0) + conn.execute(
                            f"DELETE FROM {tbl} WHERE id = ?", (rid,)).rowcount
                except sqlite3.IntegrityError:
                    kept.append(f"{tbl} {rid} (now used by other data)")
        conn.execute("UPDATE seed_batches SET status = 'removed', removed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
                     "WHERE id = ?", (batch["id"],))
        conn.execute("DELETE FROM seed_rows WHERE batch_id = ?", (batch["id"],))
        log_event(conn, "seed_removed", entity_type="seed_batch", entity_id=batch["id"],
                  details={"batch": name, **{k: v for k, v in removed.items() if v}})
    return {"batch": name, "removed": {k: v for k, v in removed.items() if v}, "kept": kept}
