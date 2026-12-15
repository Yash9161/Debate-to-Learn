"""Build the DeepLearnEdu demo database: a separate SQLite file holding one complete, consistent data set that shows
every feature, driven through the app's own API exactly as people would use it.

Safety
  * The demo database is its own file (default database/demo/deeplearnedu-demo.db, uploads in database/demo/uploads).
    The real database (DATABASE_PATH in .env) is never written: build() refuses that path, and copies it with SQLite's
    backup API when asked to start from it.
  * A demo database that already exists is backed up to database/demo/backups/ before it is rebuilt or removed.
  * App code never imports this module.

Where each piece of data comes from (also in docs/DEMO_GUIDE.md, "What is real and what is synthetic")
  real    NPTEL and MIT OpenCourseWare courses, weekly outlines and run dates: database/demo/data/catalogue_snapshot.json,
          read from nptel.ac.in and ocw.mit.edu by the app's collector (build_catalogue_snapshot.py); unverified.
  real    VTU 2022-scheme CSE course codes, titles and credits for semesters 3 to 6 (database/demo/data/
          vtu_cse_2022_semesters_3_to_6.csv) and the VTU grade scale and Minor Degree rules (migration 026).
  real    The 10 elective subjects and their syllabi: the college seed (database/seed_college.py), whose topics are
          the NPTEL weekly outlines.
  synth.  People, USNs, topic marks (college seed), past-semester grades, faculty decisions, student answers, ratings,
          labels and the demo prerequisite edges. Generated with a fixed random seed, so every build is identical.
"""
from __future__ import annotations

import csv
import io
import json
import random
import secrets
import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from werkzeug.security import generate_password_hash

from backend.config import Config, PROJECT_ROOT
from backend.database.db import connect, transaction
from backend.database.migrate import apply_migrations
from backend.services import catalog_service, seed_service
from backend.services.audit_service import log_event

DEMO_DIR = PROJECT_ROOT / "database" / "demo"
DATA_DIR = DEMO_DIR / "data"
DEMO_DB = DEMO_DIR / "deeplearnedu-demo.db"
SNAPSHOT = DATA_DIR / "catalogue_snapshot.json"
PAST_COURSES = DATA_DIR / "vtu_cse_2022_semesters_3_to_6.csv"
BATCH = "demo-2026-12"
ADMIN_USERNAME = "demo.admin"
VTU_SCALE = "VTU 10-point grade scale (B.E./B.Tech. 2022 scheme)"
VTU_RULES = "VTU Minor Degree eligibility (automatic)"
RNG_SEED = 20261215

# Past semesters of the 2023 batch (now in semester 7). Dates are the usual VTU odd/even halves, at month precision.
PERIODS = [
    {"code": "2024-25-ODD", "label": "2024-25 odd semester (3rd sem, 2023 batch)", "start_date": "2024-08-01",
     "end_date": "2025-01-31", "semester": 3},
    {"code": "2024-25-EVEN", "label": "2024-25 even semester (4th sem, 2023 batch)", "start_date": "2025-02-01",
     "end_date": "2025-07-31", "semester": 4},
    {"code": "2025-26-ODD", "label": "2025-26 odd semester (5th sem, 2023 batch)", "start_date": "2025-08-01",
     "end_date": "2026-01-31", "semester": 5},
    {"code": "2025-26-EVEN", "label": "2025-26 even semester (6th sem, 2023 batch)", "start_date": "2026-02-01",
     "end_date": "2026-07-31", "semester": 6},
]
# VTU grade from a percentage (VTU Regulations 2022, clause 6.1 table: O 90-100 ... P 40-49, F below 40).
GRADE_BANDS = [(90, "O"), (80, "A+"), (70, "A"), (60, "B+"), (55, "B"), (50, "C"), (40, "P"), (0, "F")]
# Reasons students give when they ask for a different course (synthetic, plain and realistic).
CHANGE_REASONS = [
    "I already completed this NPTEL course last semester.",
    "The exam date clashes with my internal assessments; please suggest another course.",
    "I would prefer a course with more hands-on programming.",
    "This course repeats topics I am already strong in.",
    "I am planning a project in a different area and want a course that supports it.",
]
NOT_PUBLISHED_SUBJECTS = ("MCSE313", "MCSE322")   # left as "proposed, waiting to publish" for the demo
RATING_WEIGHTS = {5: 3, 4: 5, 3: 2, 2: 1}       # explanation ratings: mostly useful, some neutral, one or two low


class DemoError(Exception):
    """The demo database cannot be built or removed; the message says why. The real database is never touched."""


@dataclass
class Report:
    steps: list[str] = field(default_factory=list)
    counts: dict = field(default_factory=dict)

    def add(self, text: str, log) -> None:
        self.steps.append(text)
        log(text)


# ---------------------------------------------------------------- safety
def real_db_path() -> Path:
    return Path(Config().DATABASE_PATH).resolve()


def _same(a: Path, b: Path) -> bool:
    return Path(a).resolve() == Path(b).resolve()


def _check_target(out: Path, source: Path | None) -> None:
    if _same(out, real_db_path()):
        raise DemoError(f"Refusing to build the demo into the real database ({out}). Choose another file.")
    if source is not None and _same(out, source):
        raise DemoError("The demo database must be a different file from the database it is copied from.")


def is_demo_db(path: Path) -> bool:
    try:
        c = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        try:
            return c.execute("SELECT 1 FROM seed_batches WHERE name = ? AND status = 'applied'", (BATCH,)).fetchone() \
                is not None
        finally:
            c.close()
    except sqlite3.Error:
        return False


def backup(path: Path, label: str) -> Path:
    folder = Path(path).parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{path.stem}-{label}-{datetime.now():%Y%m%d-%H%M%S}.db"
    src, dst = sqlite3.connect(path), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def _delete_db_files(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        if p.exists():
            p.unlink()


def uploads_dir(out: Path) -> Path:
    return out.parent / "uploads"


def remove(out: Path = DEMO_DB, *, log=print) -> dict:
    """Delete the demo database and its uploads, after a backup. Only a file built by this module is deleted."""
    out = Path(out)
    if _same(out, real_db_path()):
        raise DemoError("Refusing to remove the real database.")
    if not out.exists():
        raise DemoError(f"No demo database at {out}.")
    if not is_demo_db(out):
        raise DemoError(f"{out} was not built by the demo builder (no '{BATCH}' marker); nothing was removed.")
    saved = backup(out, "before-demo-removal")
    _delete_db_files(out)
    up = uploads_dir(out)
    if up.exists() and up.resolve() != Path(Config().UPLOAD_DIR).resolve():
        shutil.rmtree(up)
    log(f"Removed {out} (backup: {saved}).")
    return {"removed": str(out), "backup": str(saved)}


# ---------------------------------------------------------------- catalogue snapshot
def load_snapshot(conn, path: Path = SNAPSHOT) -> dict:
    """Add the snapshot's courses that the database does not have yet. Existing records are never overwritten; a
    collected record only gains runs it does not have (e.g. the announced next run)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    added = runs_added = skipped = 0
    cols = ("external_id", "title", "provider", "discipline", "institute", "instructor", "duration_weeks", "level",
            "language", "prerequisites_text", "description", "url", "self_paced", "collector", "collected_from",
            "collected_at", "details_collected_at")
    with transaction(conn):
        for c in data["courses"]:
            row = conn.execute("SELECT id, collector FROM nptel_courses WHERE external_id = ?", (c["external_id"],)).fetchone()
            if row is None:
                values = {k: c.get(k) for k in cols if c.get(k) is not None}
                cid = conn.execute(f"INSERT INTO nptel_courses ({', '.join(values)}, source) "
                                   f"VALUES ({', '.join('?' * len(values))}, 'import')", tuple(values.values())).lastrowid
                for m in c.get("modules", []):
                    conn.execute("INSERT INTO nptel_modules (course_id, week_no, title, topics_text) VALUES (?, ?, ?, ?)",
                                 (cid, m["week_no"], m["title"], m["topics_text"]))
                added += 1
            elif row["collector"] is None:
                skipped += 1
                continue
            else:
                cid = row["id"]
                skipped += 1
            for r in c.get("runs", []):
                cur = conn.execute("INSERT OR IGNORE INTO nptel_runs (course_id, run_period, start_date, end_date, exam_date) "
                                   "VALUES (?, ?, ?, ?, ?)",
                                   (cid, r["run_period"], r["start_date"], r["end_date"], r["exam_date"]))
                runs_added += cur.rowcount
        log_event(conn, "demo_catalogue_loaded", details={"file": Path(path).name, "added": added,
                                                          "kept_existing": skipped, "runs_added": runs_added,
                                                          "collected_at": data.get("collected_at")})
    return {"added": added, "kept_existing": skipped, "runs_added": runs_added, "collected_at": data.get("collected_at")}


# ---------------------------------------------------------------- pure helpers
def grade_for(percent: float) -> str:
    return next(g for floor, g in GRADE_BANDS if percent >= floor)


def past_courses(path: Path = PAST_COURSES) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return [{**r, "credits": float(r["credits"]), "semester": int(r["semester"])} for r in csv.DictReader(f)]


def grade_rows(students: list[dict], courses: list[dict], rng: random.Random) -> list[dict]:
    """Past-semester results for each student, consistent with the student's ability in the college seed (the same
    ability drives the topic marks). A failed course is usually cleared in the next semester's supplementary exam
    (attempt 2); failures of the 6th semester are still open, so they are backlogs now."""
    difficulty = {c["code"]: rng.gauss(0, 0.05) for c in courses}
    period_of = {p["semester"]: p["code"] for p in PERIODS}
    out = []
    for st in students:
        for c in courses:
            lab = c["course_type"] == "lab"
            pct = 100 * (st["ability"] + (0.08 if lab else 0) - difficulty[c["code"]] + rng.gauss(0, 0.07))
            g = grade_for(max(0.0, min(100.0, pct)))
            out.append({"roll_no": st["roll_no"], "course_code": c["code"], "period_code": period_of[c["semester"]],
                        "attempt_no": 1, "grade": g})
            if g == "F" and c["semester"] < 6 and rng.random() < 0.7:
                retry = grade_for(max(0.0, min(100.0, pct + 12 + rng.gauss(0, 4))))
                out.append({"roll_no": st["roll_no"], "course_code": c["code"],
                            "period_code": period_of[c["semester"] + 1], "attempt_no": 2, "grade": retry})
    return out


def to_csv(rows: list[dict], columns: list[str]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in columns})
    return buf.getvalue().encode("utf-8")


def syllabus_pdf(code: str, title: str, units: list[tuple[str, list[str]]], *, source_url: str) -> bytes:
    """A syllabus PDF in the layout the extractor reads ("Module N: title" + bulleted topics), made from the
    subject's real NPTEL weekly outline. Used to demonstrate upload, draft review and approval."""
    import pymupdf
    lines = [f"{code}  {title}", "Syllabus (from the NPTEL weekly outline)", f"Source: {source_url}", ""]
    for i, (unit, topics) in enumerate(units, 1):
        lines.append(f"Module {i}: {unit}")
        lines += [f"- {t}" for t in topics]
        lines.append("")
    doc = pymupdf.open()
    per_page = 48
    for start in range(0, len(lines), per_page):
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(48, 48, 560, 800), "\n".join(lines[start:start + per_page]), fontsize=9.5)
    data = doc.tobytes()
    doc.close()
    return data


def scanned_pdf() -> bytes:
    """A PDF with no text layer (like a scanned page): extraction must fail and say so."""
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(60, 60, 540, 300), color=(0.4, 0.4, 0.4), fill=(0.92, 0.92, 0.92))
    data = doc.tobytes()
    doc.close()
    return data


# ---------------------------------------------------------------- the API driver
class Api:
    """A signed-in client of the real app (CSRF and role checks included)."""

    def __init__(self, app, username: str, password: str):
        self.c = app.test_client()
        self.c.environ_base["REMOTE_ADDR"] = "127.0.0.1"
        r = self.c.post("/api/auth/login", json={"username": username, "password": password},
                        headers={"X-CSRF-Token": self._csrf()})
        if r.status_code != 200:
            raise DemoError(f"Could not sign in as {username}: {r.get_json()}")
        self.username = username

    def _csrf(self) -> str:
        return self.c.get("/api/auth/me").get_json()["csrf_token"]

    def call(self, method: str, path: str, body=None, *, ok=(200, 201), **kw):
        headers = {} if method == "GET" else {"X-CSRF-Token": self._csrf()}
        r = self.c.open(path, method=method, json=body, headers=headers, **kw)
        if r.status_code not in ok:
            raise DemoError(f"{self.username}: {method} {path} -> {r.status_code} {r.get_data(as_text=True)[:300]}")
        return r.get_json(silent=True)

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, body if body is not None else {}, **kw)

    def patch(self, path, body):
        return self.call("PATCH", path, body)

    def put(self, path, body):
        return self.call("PUT", path, body)

    def upload(self, path, data: bytes, filename: str, form: dict | None = None, *, ok=(200, 201)):
        r = self.c.post(path, data={"file": (io.BytesIO(data), filename), **(form or {})},
                        content_type="multipart/form-data", headers={"X-CSRF-Token": self._csrf()})
        if r.status_code not in ok:
            raise DemoError(f"{self.username}: upload {path} -> {r.status_code} {r.get_data(as_text=True)[:300]}")
        return r.get_json(silent=True)


# ---------------------------------------------------------------- build
def build(out: Path = DEMO_DB, *, password: str, source_db: Path | None = None, snapshot: Path = SNAPSHOT,
          embedder=None, files_dir: Path = DATA_DIR, log=print) -> dict:
    """files_dir: where the import CSVs and syllabus PDFs the build uses are written (kept for live demos)."""
    """Build (or rebuild from scratch) the demo database. Same inputs give the same data set."""
    out = Path(out).resolve()
    source_db = Path(source_db).resolve() if source_db else None
    _check_target(out, source_db)
    if source_db is not None and not source_db.exists():
        raise DemoError(f"Source database not found: {source_db}")
    if not Path(snapshot).exists():
        raise DemoError(f"Catalogue snapshot not found: {snapshot}. Run database/demo/build_catalogue_snapshot.py.")
    from backend.services.auth_service import validate_new_password
    validate_new_password(password, "")

    rep = Report()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not is_demo_db(out):
        raise DemoError(f"{out} exists and is not a demo database; move it away first. Nothing was changed.")
    # Built in a work file and moved into place at the end: a failed build leaves the previous demo untouched.
    work, work_up = out.with_name(out.stem + ".building.db"), out.parent / "uploads.building"
    _delete_db_files(work)
    if work_up.exists():
        shutil.rmtree(work_up)
    if source_db is not None:
        src, dst = sqlite3.connect(f"file:{source_db.as_posix()}?mode=ro", uri=True), sqlite3.connect(work)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        rep.add(f"Copied {source_db.name} into the demo file (the original was only read).", log)
    apply_migrations(work)
    try:
        result = _build_into(work, work_up, password=password, snapshot=snapshot, embedder=embedder, rep=rep, log=log,
                             files_dir=Path(files_dir))
    except BaseException:
        _delete_db_files(work)
        if work_up.exists():
            shutil.rmtree(work_up)
        raise
    if out.exists():
        rep.add(f"Backed up the previous demo database: {backup(out, 'before-demo-rebuild')}", log)
        _delete_db_files(out)
    up = uploads_dir(out)
    if up.exists():
        shutil.rmtree(up)
    c = sqlite3.connect(work)              # fold the write-ahead log into the file before moving it
    try:
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        c.close()
    work.rename(out)
    for suffix in ("-wal", "-shm"):
        leftover = Path(str(work) + suffix)
        if leftover.exists():
            leftover.unlink()
    if work_up.exists():
        work_up.rename(up)
    return {**result, "database": str(out), "uploads": str(up), "steps": rep.steps}


def _build_into(out: Path, up: Path, *, password: str, snapshot: Path, embedder, rep: Report, log, files_dir: Path) -> dict:
    pw_hash = generate_password_hash(password)
    conn = connect(out)
    try:
        _require_vtu(conn)
        admin_id = _ensure_admin(conn, pw_hash)
        cat = load_snapshot(conn, snapshot)
        rep.add(f"Catalogue: {cat['added']} courses added from the snapshot ({cat['kept_existing']} already present, "
                f"kept as they were); {cat['runs_added']} runs added.", log)
        spec = seed_service.load_spec()
        if conn.execute("SELECT 1 FROM seed_batches WHERE name = ? AND status = 'applied'", (spec["batch"],)).fetchone():
            rep.add(f"College seed '{spec['batch']}' is already in the copied database; reused.", log)
            seed_password_known = False
        else:
            seed_service.apply(conn, spec, password_hash=pw_hash, backup_file=None)
            rep.add(f"College seed '{spec['batch']}' added: 10 faculty, 100 students, 10 subjects.", log)
            seed_password_known = True
    finally:
        conn.close()

    cfg = Config(DATABASE_PATH=out, UPLOAD_DIR=up, SECRET_KEY=secrets.token_hex(32), SECRET_KEY_IS_EPHEMERAL=False,
                 ALLOW_MODEL_DOWNLOAD=False, TESTING=True, EMBEDDER=embedder)
    from backend.app import create_app
    app = create_app(cfg)
    if not seed_password_known:
        _set_seed_passwords(out, spec, pw_hash)
    _Flow(app, out, spec, password, rep, log, admin_id, files_dir).run()

    conn = connect(out)
    try:
        counts = summary(conn)
        with transaction(conn):
            conn.execute("DELETE FROM seed_batches WHERE name = ?", (BATCH,))
            batch_id = conn.execute(
                "INSERT INTO seed_batches (name, description, status, summary_json) VALUES (?, ?, 'applied', ?)",
                (BATCH, "Demo database marker: built by database/demo/demo_builder.py (past grades, decisions, answers, "
                        "ratings and labels).", json.dumps({"counts": counts, "steps": rep.steps}))).lastrowid
            log_event(conn, "demo_database_built", user_id=admin_id, entity_type="seed_batch", entity_id=batch_id,
                      details={"batch": BATCH, **{k: v for k, v in counts.items() if isinstance(v, int)}})
    finally:
        conn.close()
    rep.counts = counts
    return {"counts": counts}


def _require_vtu(conn) -> None:
    if conn.execute("SELECT 1 FROM grade_scales WHERE name = ? AND status = 'confirmed'", (VTU_SCALE,)).fetchone() is None \
            or conn.execute("SELECT 1 FROM minor_degree_rule_sets WHERE name = ? AND active = 1", (VTU_RULES,)).fetchone() is None:
        raise DemoError("The VTU grade scale and Minor Degree rules (migration 026) are missing or not active. "
                        "Update the code to the version with migration 026 and run the build again.")


def _ensure_admin(conn, pw_hash: str) -> int:
    row = conn.execute("SELECT id FROM users WHERE username = ?", (ADMIN_USERNAME,)).fetchone()
    with transaction(conn):
        if row:
            conn.execute("UPDATE users SET password_hash = ?, role = 'admin', is_active = 1 WHERE id = ?", (pw_hash, row["id"]))
            return row["id"]
        uid = conn.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'admin', ?)",
                           (ADMIN_USERNAME, pw_hash, "Demo Administrator")).lastrowid
        log_event(conn, "user_created", entity_type="user", entity_id=uid, details={"role": "admin", "by": "demo builder"})
        return uid


def _set_seed_passwords(out: Path, spec: dict, pw_hash: str) -> None:
    """On a copy of the real database the seeded people keep their own password; in the demo copy they get the demo
    password so that the demo can sign in as them. Only the copy changes."""
    faculty, students = seed_service.people(spec, random.Random(2026))
    names = [p["username"] for p in faculty + students]
    conn = connect(out)
    try:
        with transaction(conn):
            for i in range(0, len(names), 500):
                chunk = names[i:i + 500]
                conn.execute(f"UPDATE users SET password_hash = ? WHERE username IN ({','.join('?' * len(chunk))})",
                             (pw_hash, *chunk))
    finally:
        conn.close()


def summary(conn) -> dict:
    def n(sql, *p):
        return conn.execute(sql, p).fetchone()[0]
    by_status = dict(conn.execute("SELECT status, COUNT(*) FROM recommendations_v2 GROUP BY status").fetchall())
    return {
        "users": dict(conn.execute("SELECT role, COUNT(*) FROM users GROUP BY role").fetchall()),
        "catalogue_courses": n("SELECT COUNT(*) FROM nptel_courses"),
        "catalogue_modules": n("SELECT COUNT(*) FROM nptel_modules"),
        "catalogue_runs": n("SELECT COUNT(*) FROM nptel_runs"),
        "courses": n("SELECT COUNT(*) FROM courses"),
        "graded_enrolments": n("SELECT COUNT(*) FROM enrolments WHERE grade IS NOT NULL"),
        "syllabus_versions": dict(conn.execute("SELECT status, COUNT(*) FROM syllabus_versions GROUP BY status").fetchall()),
        "topic_marks": n("SELECT COUNT(*) FROM topic_evidence"),
        "alignment_runs": n("SELECT COUNT(*) FROM alignment_runs"),
        "alignment_labels": n("SELECT COUNT(*) FROM alignment_labels"),
        "course_matches": dict(conn.execute("SELECT status, COUNT(*) FROM course_matches GROUP BY status").fetchall()),
        "recommendations_v2": by_status,
        "classic_recommendation_runs": n("SELECT COUNT(*) FROM recommendation_runs"),
        "faculty_feedback": n("SELECT COUNT(*) FROM recommendation_feedback"),
        "explanation_ratings": n("SELECT COUNT(*) FROM explanation_ratings"),
        "learning_paths": dict(conn.execute(
            "SELECT status, COUNT(*) FROM learning_paths WHERE id IN (SELECT MAX(id) FROM learning_paths GROUP BY student_id) "
            "GROUP BY status").fetchall()),
        "prerequisite_edges": n("SELECT COUNT(*) FROM prerequisite_edges"),
        "teaching_needs": n("SELECT COUNT(*) FROM faculty_needs"),
        "activity_log": n("SELECT COUNT(*) FROM activity_log"),
    }


class _Flow:
    """Every step a college would take, in order, through the API."""

    def __init__(self, app, out: Path, spec: dict, password: str, rep: Report, log, admin_id: int, files_dir: Path):
        self.app, self.out, self.spec, self.pw, self.rep, self.log = app, out, spec, password, rep, log
        self.files = files_dir
        (files_dir / "syllabi").mkdir(parents=True, exist_ok=True)
        self.rng = random.Random(RNG_SEED)
        self.admin = Api(app, ADMIN_USERNAME, password)
        self.conn = connect(out)
        self.faculty_people, self.student_people = seed_service.people(spec, random.Random(2026))
        self._fac: dict[str, Api] = {}

    def q(self, sql, *p):
        return self.conn.execute(sql, p).fetchall()

    def one(self, sql, *p):
        return self.conn.execute(sql, p).fetchone()

    def faculty(self, username: str) -> Api:
        if username not in self._fac:
            self._fac[username] = Api(self.app, username, self.pw)
        return self._fac[username]

    def student(self, roll_no: str) -> Api:
        return Api(self.app, roll_no.lower(), self.pw)

    def run(self) -> None:
        try:
            self.subjects = self._subjects()
            self.past_semesters()
            self.syllabi()
            self.prerequisites()
            for s in self.subjects:
                self.faculty_subject_work(s)
            self.classic_recommendations()
            self.evaluation()
        finally:
            self.conn.close()

    # ------------------------------------------------------------ subjects and owners
    def _subjects(self) -> list[dict]:
        out = []
        for s in self.spec["subjects"]:
            c = self.one("SELECT id, code, title FROM courses WHERE code = ?", s["code"])
            if c is None:
                raise DemoError(f"Subject {s['code']} of the college seed is missing.")
            owner = self.one("""SELECT u.username FROM faculty_courses fc JOIN faculty f ON f.id = fc.faculty_id
                                JOIN users u ON u.id = f.user_id WHERE fc.course_id = ? ORDER BY u.username LIMIT 1""", c["id"])
            n = self.one("SELECT id, title, description, url FROM nptel_courses WHERE external_id = ?", s["nptel_id"])
            v = self.one("SELECT id FROM syllabus_versions WHERE course_id = ? AND status = 'approved' "
                         "ORDER BY approved_at, id LIMIT 1", c["id"])
            if owner is None or n is None or v is None:
                raise DemoError(f"Subject {s['code']}: teacher, NPTEL course {s['nptel_id']} or approved syllabus missing.")
            out.append({"id": c["id"], "code": c["code"], "title": c["title"], "owner": owner["username"],
                        "nptel_id": n["id"], "nptel_ext": s["nptel_id"], "nptel_description": n["description"],
                        "nptel_url": n["url"], "version_id": v["id"]})
        return out

    # ------------------------------------------------------------ admin: past semesters and grades (CSV import)
    def past_semesters(self) -> None:
        a = self.admin
        existing = {p["code"] for p in a.get("/api/periods")["items"]}
        for p in PERIODS:
            if p["code"] not in existing:
                a.post("/api/periods", {k: p[k] for k in ("code", "label", "start_date", "end_date")})
        courses = past_courses()
        dept = self.spec["department"]["code"]
        course_csv = to_csv([{**c, "department_code": dept, "credits": f"{c['credits']:g}"} for c in courses],
                            ["department_code", "code", "title", "credits", "semester", "course_type"])
        (self.files / "import_past_courses.csv").write_bytes(course_csv)
        res = a.upload("/api/admin/import/courses?mode=commit", course_csv, "import_past_courses.csv")
        self._import_ok(res, "past courses")

        scale = self.one("SELECT id FROM grade_scales WHERE name = ?", VTU_SCALE)["id"]
        for st in self.q("SELECT id, grade_scale_id FROM students WHERE roll_no LIKE ?", self.spec["usn_prefix"] + "%"):
            if st["grade_scale_id"] != scale:
                a.patch(f"/api/students/{st['id']}", {"grade_scale_id": scale})
        rows = grade_rows(self.student_people, courses, random.Random(RNG_SEED + 1))
        grades_csv = to_csv(rows, ["roll_no", "course_code", "period_code", "attempt_no", "grade"])
        (self.files / "import_past_grades.csv").write_bytes(grades_csv)
        res = a.upload("/api/admin/import/enrolments?mode=commit", grades_csv, "import_past_grades.csv")
        self._import_ok(res, "past grades")
        self.rep.add(f"Admin imported {len(courses)} VTU courses (semesters 3-6) and {len(rows)} graded results "
                     f"(VTU 10-point scale) by CSV.", self.log)

    def _import_ok(self, res, what: str) -> None:
        errs = (res or {}).get("errors") or []
        if errs or not (res or {}).get("committed", True):
            raise DemoError(f"Import of {what} failed: {json.dumps(res)[:500]}")

    # ------------------------------------------------------------ faculty: syllabus PDFs (upload, review, revise)
    def syllabi(self) -> None:
        by_code = {s["code"]: s for s in self.subjects}
        for s in self.subjects:
            units: dict[int, tuple[str, list[str]]] = {}
            for t in self.q("SELECT unit_no, unit_title, text FROM topics WHERE version_id = ? ORDER BY order_no", s["version_id"]):
                units.setdefault(t["unit_no"] or 0, (t["unit_title"], []))[1].append(t["text"])
            pdf = syllabus_pdf(s["code"], s["title"], list(units.values()), source_url=s["nptel_url"])
            (self.files / "syllabi" / f"{s['code']} syllabus.pdf").write_bytes(pdf)
            s["pdf"] = pdf
        # 1. Deep Learning: the teacher uploads the PDF; it stays a draft for review (shows rule 3).
        dl = by_code["MCSE332"]
        self.faculty(dl["owner"]).upload("/api/syllabus/upload", dl["pdf"], "MCSE332 syllabus.pdf",
                                         {"course_id": str(dl["id"]), "version_label": "2027 PDF draft",
                                          "regulation": "College elective 2026"})
        # 2. Cloud Computing: a scanned copy without a text layer; extraction fails and says so.
        cc = by_code["MCSE333"]
        (self.files / "syllabi" / "MCSE333 scanned copy (no text).pdf").write_bytes(scanned_pdf())
        self.faculty(cc["owner"]).upload("/api/syllabus/upload", scanned_pdf(), "MCSE333 scanned copy.pdf",
                                         {"course_id": str(cc["id"]), "version_label": "Scanned copy"})
        # 3. Introduction to ML: a revision with real topics moved in from the NPTEL Deep Learning outline, approved,
        #    so "Compare versions" has two approved versions to compare.
        ml = by_code["MCSE331"]
        f = self.faculty(ml["owner"])
        vid = f.post(f"/api/syllabus/{ml['version_id']}/revise", {"version_label": "2027 revision"})["id"]
        item = f.get(f"/api/syllabus/{vid}")["item"]
        topics = [{k: t.get(k) for k in ("unit_no", "unit_title", "text")} | {"outcome_codes": []} for t in item["topics"]]
        last_unit = max(t["unit_no"] or 0 for t in topics)
        dropped = [t for t in topics if t["unit_no"] == last_unit][:1]
        topics = [t for t in topics if t not in dropped]
        dl_week = self.q("SELECT m.title, m.topics_text FROM nptel_modules m WHERE m.course_id = ? "
                         "ORDER BY m.week_no LIMIT 1 OFFSET 3", dl["nptel_id"])
        if dl_week:
            added = [seed_service._lecture(x) for x in (dl_week[0]["topics_text"] or dl_week[0]["title"]).split(";")][:2]
            topics += [{"unit_no": last_unit + 1, "unit_title": f"Bridge to deep learning ({dl_week[0]['title']})",
                        "text": x, "outcome_codes": []} for x in added if x]
        outcomes = [{"code": "CO1", "description": "Explain the main supervised learning methods and when to use them."},
                    {"code": "CO2", "description": "Evaluate a model with suitable metrics and validation."}]
        f.put(f"/api/syllabus/{vid}/content", {"topics": topics, "outcomes": outcomes})
        f.post(f"/api/syllabus/{vid}/approve")
        self.rep.add("Faculty uploaded a syllabus PDF (MCSE332, left as a draft to review), a scanned PDF (MCSE333, "
                     "extraction failed) and approved a revised MCSE331 syllabus (for Compare versions).", self.log)

    # ------------------------------------------------------------ prerequisites (faculty judgement, unverified)
    def prerequisites(self) -> None:
        course = {r["code"]: r["id"] for r in self.q("SELECT id, code FROM courses")}
        ext = {s["nptel_ext"]: s["nptel_id"] for s in self.subjects}
        edges = [("course", course.get("BCS602"), "course", course.get("MCSE332"), "MCSE332"),
                 ("course", course.get("BCS602"), "course", course.get("MCSE334"), "MCSE334"),
                 ("course", course.get("BCS304"), "course", course.get("MCSE311"), "MCSE311"),
                 ("course", course.get("BCS601"), "course", course.get("MCSE333"), "MCSE333"),
                 ("nptel_course", ext.get("106106184"), "nptel_course", ext.get("106103001"), "MCSE323")]
        owner = {s["code"]: s["owner"] for s in self.subjects}
        existing = {(e["src_type"], e["src_id"], e["dst_type"], e["dst_id"]) for e in self.q("SELECT * FROM prerequisite_edges")}
        added = 0
        for st, si, dt, di, code in edges:
            if si and di and (st, si, dt, di) not in existing:
                self.faculty(owner[code]).post("/api/prerequisites", {
                    "src_type": st, "src_id": si, "dst_type": dt, "dst_id": di,
                    "note": "Demo data: entered as the teacher's judgement, not from an official source; unverified."})
                added += 1
        self.rep.add(f"Faculty entered {added} prerequisite edges (marked as their own judgement, unverified).", self.log)

    # ------------------------------------------------------------ per subject: profile, matching, run & publish
    def faculty_subject_work(self, s: dict) -> None:
        f = self.faculty(s["owner"])
        if s["nptel_description"]:
            f.patch(f"/api/courses/{s['id']}/profile", {"description": s["nptel_description"][:2000]})
        res = f.post(f"/api/courses/{s['id']}/auto-match")
        matches = res["matches"]
        suggested = [m for m in matches if m["status"] == "suggested"]
        own = next((m for m in suggested if m["nptel_course_id"] == s["nptel_id"]), None)
        if own is not None:
            f.patch(f"/api/course-matches/{own['id']}", {"status": "kept"})
        else:   # the subject's own NPTEL course always belongs in its list
            f.post(f"/api/courses/{s['id']}/matches", {"nptel_course_id": s["nptel_id"]})
        others = [m for m in suggested if m["nptel_course_id"] != s["nptel_id"]]
        if others:
            f.patch(f"/api/course-matches/{others[0]['id']}", {"status": "kept"})
        if len(others) > 3:
            f.patch(f"/api/course-matches/{others[-1]['id']}", {"status": "removed"})

        # NPTEL matching of the approved syllabus (topic level), then labels for evaluation
        f.post("/api/alignment/run", {"version_id": s["version_id"]})
        self._labels(f, s)
        self._needs(f, s)

        # Run & publish (per subject), then the students answer
        f.post(f"/api/v2/courses/{s['id']}/run", {})
        recs = f.get(f"/api/v2/recommendations?course_id={s['id']}")["items"]
        proposed = [r for r in recs if r["status"] == "proposed"]
        if s["code"] in NOT_PUBLISHED_SUBJECTS or not proposed:
            self.rep.add(f"{s['code']}: matched and run; {len(proposed)} recommendations left proposed "
                         f"(not yet published).", self.log)
            return
        declined = self.rng.choice(proposed)
        f.post(f"/api/v2/recommendations/{declined['id']}/decline",
               {"reason": "Student is already registered for this NPTEL course in another subject."})
        f.post(f"/api/v2/courses/{s['id']}/publish", {"all": True})
        answers = self._student_answers(s, [r for r in proposed if r["id"] != declined["id"]])
        second_round = 0
        if answers["change_requested"]:
            f.post(f"/api/v2/courses/{s['id']}/run", {"student_ids": answers["change_requested"]})
            f.post(f"/api/v2/courses/{s['id']}/publish", {"all": True})
            # most students who asked for a change accept the new course they get
            for r in f.get(f"/api/v2/recommendations?course_id={s['id']}&status=published")["items"]:
                if r["student_id"] in answers["change_requested"] and self.rng.random() < 0.7:
                    self.student(r["roll_no"]).post(f"/api/v2/student/me/recommendations/{r['id']}/accept")
                    second_round += 1
        self.rep.add(f"{s['code']} ({s['owner']}): auto match, NPTEL matching, run & publish; "
                     f"{answers['accepted']} accepted, {len(answers['change_requested'])} asked for a change "
                     f"({second_round} then accepted the new course).", self.log)

    def _student_answers(self, s: dict, published: list[dict]) -> dict:
        accepted, changes = 0, []
        for r in published:
            x = self.rng.random()
            if x < 0.45:
                st = self.student(r["roll_no"])
                st.post(f"/api/v2/student/me/recommendations/{r['id']}/accept")
                accepted += 1
                if accepted == 1 and s["code"] == "MCSE331":
                    self._admin_change(r)
            elif x < 0.60:
                st = self.student(r["roll_no"])
                st.post(f"/api/v2/student/me/recommendations/{r['id']}/request-change",
                        {"reason": self.rng.choice(CHANGE_REASONS)})
                changes.append(r["student_id"])
        return {"accepted": accepted, "change_requested": changes}

    def _admin_change(self, r: dict) -> None:
        alt = self.one("""SELECT m.nptel_course_id FROM course_matches m WHERE m.course_id = ? AND m.status <> 'removed'
                          AND m.nptel_course_id <> ? ORDER BY m.status = 'kept' DESC, m.score DESC LIMIT 1""",
                       r["course_id"], r["nptel_course_id"])
        if alt:
            self.admin.post(f"/api/v2/recommendations/{r['id']}/admin-change",
                            {"nptel_course_id": alt[0], "reason": "Student met the HOD: the accepted course's exam "
                                                                  "date clashes with the university practical exams."})

    def _labels(self, f: Api, s: dict) -> None:
        """Faculty labels for evaluating the similarity bands. Rule used for this synthetic set: a topic copied from
        week W of the subject's own NPTEL course is a 'match' for that week and a 'partial' for another week of the same
        course; a week of an unrelated course among the top results is 'no_match'."""
        res = f.get(f"/api/alignment?version_id={s['version_id']}")
        topics = res.get("topics") or res.get("items") or []
        own_mods = {r["id"]: r["week_no"] for r in self.q("SELECT id, week_no FROM nptel_modules WHERE course_id = ?",
                                                          s["nptel_id"])}
        unit_of = {r["id"]: r["unit_no"] for r in self.q("SELECT id, unit_no FROM topics WHERE version_id = ?", s["version_id"])}
        labelled, pairs = 0, []
        for t in topics[::4][:6]:
            for m in (t.get("matches") or {}).get("nptel_module", [])[:3]:
                if m["target_id"] in own_mods:
                    label = "match" if own_mods[m["target_id"]] == unit_of.get(t["topic_id"]) else "partial"
                else:
                    label = "no_match"
                body = {"topic_id": t["topic_id"], "target_type": "nptel_module", "target_id": m["target_id"],
                        "label": label}
                f.put("/api/alignment/labels", body)
                pairs.append(body)
                labelled += 1
        # a second teacher labels the same pairs of the first subjects, so label agreement (kappa) can be shown
        if s["code"] in ("MCSE311", "MCSE312", "MCSE313", "MCSE321"):
            other = self.faculty(next(x["owner"] for x in self.subjects if x["owner"] != s["owner"]))
            for body in pairs:
                # the second teacher is stricter: a week of the same course that is not the source week is 'no_match'
                other.put("/api/alignment/labels", {**body, "label": "no_match" if body["label"] == "partial"
                                                    else body["label"]})
        if labelled == 0:
            raise DemoError(f"{s['code']}: no matching results to label (response keys: {sorted(res)[:10]}).")

    def _needs(self, f: Api, s: dict) -> None:
        summ = f.get(f"/api/competency/courses/{s['id']}")
        topics = sorted((t for t in summ.get("topics") or [] if t.get("gap")), key=lambda t: -t["gap"])
        for i, t in enumerate(topics[:2]):
            f.post("/api/faculty/me/needs", {"topic_id": t["topic_id"], "priority": 3 - i,
                                             "note": "Many students are below the mastery threshold here."})

    # ------------------------------------------------------------ classic per-student recommendations
    def classic_recommendations(self) -> None:
        """'Recommendations for one student' (faculty view): run, judge, explain, rate and plan a path for a group
        of students, so the evaluation report has enough judgements."""
        ml = next(s for s in self.subjects if s["code"] == "MCSE331")
        dl = next(s for s in self.subjects if s["code"] == "MCSE332")
        students = self.q("""SELECT DISTINCT s.id, s.roll_no FROM enrolments e JOIN students s ON s.id = e.student_id
                             WHERE e.course_id = ? ORDER BY s.roll_no LIMIT 12""", ml["id"])
        f, second = self.faculty(ml["owner"]), self.faculty(dl["owner"])
        # Synthetic judging policy: a teacher accepts a recommended course when it is on some subject's list of matched
        # courses (Auto match, not removed); the second teacher also accepts the run's above-average courses.
        kept = {r[0] for r in self.q("SELECT nptel_course_id FROM course_matches WHERE status <> 'removed'")}
        runs = 0
        for i, st in enumerate(students):
            f.post(f"/api/students/{st['id']}/recommendations/run")
            runs += 1
            latest = f.get(f"/api/students/{st['id']}/recommendations")
            items = latest.get("recommended") or []
            avg = sum(r["score"] for r in items) / len(items) if items else 0
            for r in items[:3]:
                good = r["nptel_course_id"] in kept
                f.put(f"/api/recommendations/{r['id']}/feedback",
                      {"decision": "accept" if good else "reject",
                       "reason": None if good else "Not on any subject's list of matched courses."})
                if i < 6:   # a second teacher judges some of the same items (agreement / kappa)
                    ok2 = good or r["score"] >= avg
                    second.put(f"/api/recommendations/{r['id']}/feedback",
                               {"decision": "accept" if ok2 else "reject",
                                "reason": None if ok2 else "Covers too little of this student's gap topics."})
            if items:
                stu = self.student(st["roll_no"])
                rating = self.rng.choices(list(RATING_WEIGHTS), weights=list(RATING_WEIGHTS.values()))[0]
                stu.put(f"/api/recommendations/{items[0]['id']}/explanation-rating",
                        {"rating": rating, "comment": "Clear reasons." if rating >= 4 else None})
                f.put(f"/api/recommendations/{items[0]['id']}/explanation-rating",
                      {"rating": 4 if items[0]["nptel_course_id"] in kept else 3})
            f.post(f"/api/students/{st['id']}/path/build")
        self.rep.add(f"Faculty ran classic recommendations for {runs} students, judged them (two teachers on half), "
                     f"students rated the explanations, and learning paths were built.", self.log)

    # ------------------------------------------------------------ evaluation
    def evaluation(self) -> None:
        self.admin.get("/api/evaluation/alignment")
        self.rep.add("Admin evaluated the similarity bands against the faculty labels.", self.log)
