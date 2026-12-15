"""Faculty course profiles and Auto match against external courses (NPTEL / MIT OpenCourseWare).

Who may do what (enforced here, not only in the UI):
  * admin: every course
  * faculty: only courses they are assigned to (faculty_courses), the same rule as editing a syllabus
  * students: nothing here

Auto match reads every input given for the course and stores its best external courses as suggestions:
  * text: the course title and description against each external title and description (first pass, all courses)
  * outline: the course's APPROVED syllabus topics against each shortlisted course's weekly outline (rule 3: draft
    topics are never used)
  * picture: the course picture against the external course's analysed video frames and its title, with the image
    model, only when both a picture and the installed model exist
Missing parts are left out and the remaining weights renormalised. Scores are cosine-based evidence for a person to
keep or remove, never proof of equivalence and never a probability (rule 4).
"""
from __future__ import annotations

import io
import json
import sqlite3
import uuid
from pathlib import Path

import numpy as np

from backend.ai import course_match as cm
from backend.ai.embedder import EmbeddingUnavailable
from backend.ai.multimodal import clip_scale
from backend.database.db import transaction
from backend.models import academic, settings
from backend.models import syllabus as syllabus_model
from backend.services import embedding_service, media_service, multimodal_service, nptel_service, syllabus_service
from backend.services.alignment_service import _unavailable, module_text
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found

IMAGE_DIR = "course-images"
DESCRIPTION_MAX = 4000
STATUSES = ("kept", "removed")


# ---------------------------------------------------------------- access
def _course(conn, course_id: int) -> sqlite3.Row:
    c = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if c is None:
        raise not_found("Course")
    return c


def require_course(conn, user, course_id: int) -> sqlite3.Row:
    """404 for an unknown course, 403 unless admin or faculty assigned to it."""
    c = _course(conn, course_id)
    if not syllabus_service.can_edit_course(conn, user, course_id):
        raise ServiceError("forbidden", "Only faculty assigned to this course (or an admin) can see or change its "
                           "matches.", 403)
    return c


def _approved_topics(conn, course_id: int) -> tuple[sqlite3.Row | None, list[sqlite3.Row]]:
    v = conn.execute("SELECT * FROM syllabus_versions WHERE course_id = ? AND status = 'approved' "
                     "ORDER BY approved_at DESC, id DESC LIMIT 1", (course_id,)).fetchone()
    return v, (syllabus_model.topics(conn, v["id"]) if v else [])


# ---------------------------------------------------------------- profile
def profile(conn, course_id: int) -> dict:
    c = _course(conn, course_id)
    v, topics = _approved_topics(conn, course_id)
    return {"id": c["id"], "code": c["code"], "title": c["title"], "credits": c["credits"],
            "description": c["description"], "has_image": bool(c["image_path"]),
            "syllabus": {"version_id": v["id"], "label": v["version_label"], "topics": len(topics)} if v else None,
            "matches": list_matches(conn, course_id)}


def update_description(conn, course_id: int, data: dict, *, user) -> None:
    require_course(conn, user, course_id)
    if set(data) - {"description"}:
        raise ServiceError("validation", f"Unknown field: {sorted(set(data) - {'description'})[0]}.", 400)
    desc = data.get("description")
    if desc is not None and not isinstance(desc, str):
        raise ServiceError("validation", "Description must be text.", 400, "description")
    desc = " ".join((desc or "").split()) or None
    if desc and len(desc) > DESCRIPTION_MAX:
        raise ServiceError("validation", f"Description must be at most {DESCRIPTION_MAX} characters.", 400, "description")
    with transaction(conn):
        conn.execute("UPDATE courses SET description = ? WHERE id = ?", (desc, course_id))
        log_event(conn, "course_description_updated", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"length": len(desc or "")})


def _image_root(upload_root: Path) -> Path:
    return Path(upload_root) / IMAGE_DIR


def image_path(conn, course_id: int, upload_root: Path) -> Path:
    c = _course(conn, course_id)
    if not c["image_path"]:
        raise not_found("Course picture")
    root = _image_root(upload_root).resolve()
    p = (Path(upload_root) / c["image_path"]).resolve()
    if root not in p.parents or not p.exists():
        raise not_found("Course picture")
    return p


def set_image(conn, course_id: int, filename: str | None, data: bytes, *, user, upload_root: Path) -> None:
    c = require_course(conn, user, course_id)
    max_mb = int(settings.get(conn, "course_match.max_image_mb"))
    ext = media_service.validate_upload("image", filename, data, max_mb=max_mb)
    folder = _image_root(upload_root)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (folder / name).write_bytes(data)
    with transaction(conn):
        conn.execute("UPDATE courses SET image_path = ? WHERE id = ?", (f"{IMAGE_DIR}/{name}", course_id))
        log_event(conn, "course_image_set", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"bytes": len(data), "type": ext})
    _remove_file(upload_root, c["image_path"])


def delete_image(conn, course_id: int, *, user, upload_root: Path) -> None:
    c = require_course(conn, user, course_id)
    if not c["image_path"]:
        raise not_found("Course picture")
    with transaction(conn):
        conn.execute("UPDATE courses SET image_path = NULL WHERE id = ?", (course_id,))
        log_event(conn, "course_image_deleted", user_id=user["id"], entity_type="course", entity_id=course_id)
    _remove_file(upload_root, c["image_path"])


def _remove_file(upload_root: Path, rel: str | None) -> None:
    if not rel:
        return
    root = _image_root(upload_root).resolve()
    p = (Path(upload_root) / rel).resolve()
    if root in p.parents:
        p.unlink(missing_ok=True)


# ---------------------------------------------------------------- faculty adds a course
def create_own_course(conn, data: dict, *, user) -> int:
    """A faculty member adds a course they teach: it is created in their department and assigned to them."""
    fid = academic.faculty_id_for_user(conn, user["id"])
    if fid is None:
        raise not_found("Faculty profile (ask an admin to create it)")
    fac = academic.get_faculty(conn, fid)
    if fac["department_id"] is None:
        raise ServiceError("no_department", "Your faculty profile has no department; ask an admin to set it.", 409)
    allowed = {"code", "title", "credits", "description", "period_id"}
    if set(data) - allowed:
        raise ServiceError("validation", f"Unknown field: {sorted(set(data) - allowed)[0]}.", 400)

    def text(field, max_len, required=True):
        v = data.get(field)
        if v is not None and not isinstance(v, str):
            raise ServiceError("validation", f"{field.capitalize()} must be text.", 400, field)
        v = " ".join((v or "").split())
        if required and not v:
            raise ServiceError("validation", f"{field.capitalize()} is required.", 400, field)
        if len(v) > max_len:
            raise ServiceError("validation", f"{field.capitalize()} must be at most {max_len} characters.", 400, field)
        return v or None

    code, title = text("code", 20), text("title", 200)
    desc = text("description", DESCRIPTION_MAX, required=False)
    credits = data.get("credits", 3)
    if isinstance(credits, bool) or not isinstance(credits, (int, float)) or not 0 <= credits <= 30:
        raise ServiceError("validation", "Credits must be a number from 0 to 30.", 400, "credits")
    period = data.get("period_id")
    if isinstance(period, bool) or not isinstance(period, int) or \
            conn.execute("SELECT 1 FROM academic_periods WHERE id = ?", (period,)).fetchone() is None:
        raise ServiceError("validation", "Choose the academic period you teach it in.", 400, "period_id")
    if conn.execute("SELECT 1 FROM courses WHERE code = ?", (code,)).fetchone():
        raise ServiceError("conflict", f"A course with code {code} already exists.", 409, "code")
    with transaction(conn):
        cid = conn.execute("INSERT INTO courses (department_id, code, title, credits, course_type, description) "
                           "VALUES (?, ?, ?, ?, 'elective', ?)", (fac["department_id"], code, title, credits, desc)).lastrowid
        conn.execute("INSERT INTO faculty_courses (faculty_id, course_id, period_id) VALUES (?, ?, ?)", (fid, cid, period))
        log_event(conn, "course_created_by_faculty", user_id=user["id"], entity_type="course", entity_id=cid,
                  details={"code": code, "period_id": period})
    return cid


# ---------------------------------------------------------------- matches
def list_matches(conn, course_id: int) -> list[dict]:
    out = []
    for r in conn.execute(
            """SELECT m.*, n.external_id, n.title AS external_title, n.provider, n.institute, n.url,
                      n.duration_weeks, n.is_verified
               FROM course_matches m JOIN nptel_courses n ON n.id = m.nptel_course_id
               WHERE m.course_id = ?
               ORDER BY CASE m.status WHEN 'kept' THEN 0 WHEN 'suggested' THEN 1 ELSE 2 END,
                        m.score IS NULL, m.score DESC, m.id""", (course_id,)):
        d = dict(r)
        d["evidence"] = json.loads(d.pop("evidence_json") or "{}")
        out.append(d)
    return out


def _weights(conn) -> dict[str, float]:
    return {k: float(settings.get(conn, f"course_match.weight_{k}")) for k in ("outline", "text", "image")}


def _course_text(c) -> str:
    desc = (c["description"] or "").strip()
    return f"{c['title']}. {desc[:600]}" if desc else c["title"]


def _image_vector(vision, path: Path) -> np.ndarray:
    from PIL import Image
    with Image.open(io.BytesIO(path.read_bytes())) as im:
        return vision.encode_images([im.convert("RGB")])[0]


def auto_match(conn, course_id: int, *, user, embedder, vision=None, upload_root: Path) -> dict:
    c = require_course(conn, user, course_id)
    externals = conn.execute(
        "SELECT id, title, description, provider FROM nptel_courses WHERE hidden = 0 ORDER BY id").fetchall()
    if not externals:
        raise ServiceError("no_external_courses", "No NPTEL or MIT courses are stored yet. Collect or import the "
                           "course catalogue first.", 409)
    _, topics = _approved_topics(conn, course_id)
    notes = []
    if not topics:
        notes.append("No approved syllabus: matched on the course title and description only. Approve a syllabus "
                     "for a week-by-week match.")
    if not (c["description"] or "").strip():
        notes.append("No description: add one so the match is not based on the title alone.")
    try:
        qv = embedding_service.embed(conn, embedder, [_course_text(c)])[0]
        pool = embedding_service.embed(conn, embedder, [_course_text(e) for e in externals])
        tv = embedding_service.embed(conn, embedder, [t["text"] for t in topics]) if topics else np.zeros((0, len(qv)))
    except EmbeddingUnavailable as exc:
        raise _unavailable(exc) from None

    probe = qv + (tv.mean(axis=0) if len(tv) else 0)
    probe = probe / (np.linalg.norm(probe) or 1.0)
    short = cm.shortlist(probe, pool, int(settings.get(conn, "course_match.shortlist")))
    text_sims = pool @ qv

    # weekly outlines of the shortlisted courses
    ids = [externals[i]["id"] for i in short]
    mods: dict[int, list[sqlite3.Row]] = {i: [] for i in ids}
    if ids:
        for m in conn.execute(f"SELECT * FROM nptel_modules WHERE course_id IN ({','.join('?' * len(ids))}) "
                              "ORDER BY COALESCE(week_no, 999), id", ids):
            mods[m["course_id"]].append(m)

    # picture, only with a stored picture and an installed image model
    img_vec, mmc = None, multimodal_service.config(conn)
    if c["image_path"]:
        ready, why = multimodal_service.model_ready(vision)
        if ready:
            try:
                img_vec = _image_vector(vision, image_path(conn, course_id, upload_root))
            except Exception as exc:  # an unreadable picture must not break the match
                notes.append(f"The course picture could not be read ({type(exc).__name__}); it was not used.")
        else:
            notes.append(f"Picture not used: the image model is not available ({why}).")
    else:
        notes.append("No course picture: the picture comparison was skipped.")

    weights = _weights(conn)
    scored = []
    for i in short:
        e = externals[i]
        outline, best = None, []
        if len(tv) and mods[e["id"]]:
            mv = embedding_service.embed(conn, embedder, [module_text(m) for m in mods[e["id"]]])
            outline, best = cm.outline_coverage(tv, mv)
            sims = (tv @ mv.T).max(axis=1)
            order = np.argsort(-sims)[:5]
            weeks = [{"topic": topics[int(t)]["text"], "week": mods[e["id"]][best[int(t)]]["title"],
                      "week_no": mods[e["id"]][best[int(t)]]["week_no"], "cosine": round(float(sims[int(t)]), 4)}
                     for t in order]
        else:
            weeks = []
        image = None
        if img_vec is not None:
            frames = [np.frombuffer(f["vector"], dtype=np.float32) for f in conn.execute(
                "SELECT f.vector FROM media_frames f JOIN course_media m ON m.id = f.media_id "
                "WHERE m.course_id = ? AND f.model_name = ?", (e["id"], getattr(vision, "name", "")))]
            title_vec = vision.encode_texts([f"a picture about {e['title']}"])[0]
            raw = max([float(img_vec @ title_vec)] + [float(img_vec @ f) for f in frames if f.shape == img_vec.shape])
            image = clip_scale(raw, float(mmc["clip_floor"]), float(mmc["clip_ceiling"]))
        text = float(text_sims[i])
        score = cm.combine({"outline": outline, "text": text, "image": image}, weights)
        scored.append({"nptel_course_id": e["id"], "score": score, "text_score": text, "outline_score": outline,
                       "image_score": image, "evidence": {"weeks": weeks, "weeks_compared": len(mods[e["id"]])}})
    scored.sort(key=lambda s: -(s["score"] if s["score"] is not None else -9))

    top_n = int(settings.get(conn, "course_match.top_n"))
    existing = {r["nptel_course_id"]: r for r in conn.execute(
        "SELECT * FROM course_matches WHERE course_id = ?", (course_id,))}
    suggested = []
    with transaction(conn):
        # earlier automatic suggestions nobody acted on are replaced by this run
        conn.execute("DELETE FROM course_matches WHERE course_id = ? AND source = 'auto' AND status = 'suggested'",
                     (course_id,))
        for s in scored:
            old = existing.get(s["nptel_course_id"])
            values = (round(s["score"], 6) if s["score"] is not None else None, s["text_score"], s["outline_score"],
                      s["image_score"], json.dumps(s["evidence"]), getattr(embedder, "name", None), user["id"])
            if old is not None and old["status"] in ("kept", "removed"):
                # refresh the numbers, keep the person's decision; removed courses are never suggested again
                conn.execute("UPDATE course_matches SET score = ?, text_score = ?, outline_score = ?, image_score = ?, "
                             "evidence_json = ?, model_name = ?, matched_by = ?, "
                             "matched_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", values + (old["id"],))
                continue
            if len(suggested) >= top_n:
                continue
            conn.execute("INSERT INTO course_matches (course_id, nptel_course_id, score, text_score, outline_score, "
                         "image_score, evidence_json, model_name, matched_by, source) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'auto')", (course_id, s["nptel_course_id"]) + values)
            suggested.append(s["nptel_course_id"])
        log_event(conn, "course_auto_match", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"suggested": len(suggested), "compared": len(externals), "shortlisted": len(short),
                           "topics": len(topics), "picture_used": img_vec is not None})
    return {"suggested": len(suggested), "compared": len(externals), "shortlisted": len(short),
            "topics_used": len(topics), "picture_used": img_vec is not None, "weights": weights, "notes": notes,
            "matches": list_matches(conn, course_id)}


def decide(conn, match_id: int, data: dict, *, user) -> dict:
    m = conn.execute("SELECT * FROM course_matches WHERE id = ?", (match_id,)).fetchone()
    if m is None:
        raise not_found("Match")
    require_course(conn, user, m["course_id"])
    status = data.get("status") if isinstance(data, dict) else None
    if status not in STATUSES:
        raise ServiceError("validation", "Status must be kept or removed.", 400, "status")
    with transaction(conn):
        conn.execute("UPDATE course_matches SET status = ?, decided_by = ?, "
                     "decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (status, user["id"], match_id))
        log_event(conn, f"course_match_{status}", user_id=user["id"], entity_type="course", entity_id=m["course_id"],
                  details={"match_id": match_id, "nptel_course_id": m["nptel_course_id"]})
    return next(x for x in list_matches(conn, m["course_id"]) if x["id"] == match_id)


def _new_external(conn, data, *, user) -> int:
    """Manual entry of an online course that is not in the list yet (title required). It is stored as a hand-entered,
    not-yet-verified course; an existing course with the same NPTEL ID is reused instead of duplicated."""
    if not isinstance(data, dict):
        raise ServiceError("validation", "Give the online course's details.", 400, "new_course")
    ext_id = data.get("external_id")
    if isinstance(ext_id, str) and ext_id.strip():
        row = conn.execute("SELECT id FROM nptel_courses WHERE external_id = ?", (ext_id.strip(),)).fetchone()
        if row:
            return row["id"]
    desc = data.get("description")
    if desc is not None and (not isinstance(desc, str) or len(desc) > 4000):
        raise ServiceError("validation", "Description must be text of at most 4000 characters.", 400, "description")
    fields = {k: v for k, v in data.items() if k in nptel_service.COURSE_FIELDS}
    with transaction(conn):
        nid = nptel_service.create_course(conn, fields, user_id=user["id"], source="manual")
        if desc and desc.strip():
            conn.execute("UPDATE nptel_courses SET description = ? WHERE id = ?", (desc.strip(), nid))
    return nid


def add_manual(conn, course_id: int, data: dict, *, user) -> int:
    require_course(conn, user, course_id)
    data = data if isinstance(data, dict) else {}
    if "new_course" in data:
        with transaction(conn):
            data = {"nptel_course_id": _new_external(conn, data["new_course"], user=user)}
            return _keep(conn, course_id, data, user=user)
    return _keep(conn, course_id, data, user=user)


def _keep(conn, course_id: int, data: dict, *, user) -> int:
    ext = data.get("nptel_course_id") if isinstance(data, dict) else None
    if isinstance(ext, bool) or not isinstance(ext, int) or \
            conn.execute("SELECT 1 FROM nptel_courses WHERE id = ?", (ext,)).fetchone() is None:
        raise ServiceError("validation", "Choose an external course from the catalogue.", 400, "nptel_course_id")
    row = conn.execute("SELECT id FROM course_matches WHERE course_id = ? AND nptel_course_id = ?",
                       (course_id, ext)).fetchone()
    with transaction(conn):
        if row:
            conn.execute("UPDATE course_matches SET status = 'kept', decided_by = ?, "
                         "decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (user["id"], row["id"]))
            mid = row["id"]
        else:
            mid = conn.execute("INSERT INTO course_matches (course_id, nptel_course_id, source, status, matched_by, "
                               "decided_by, decided_at) VALUES (?, ?, 'manual', 'kept', ?, ?, "
                               "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))", (course_id, ext, user["id"], user["id"])).lastrowid
        log_event(conn, "course_match_added", user_id=user["id"], entity_type="course", entity_id=course_id,
                  details={"match_id": mid, "nptel_course_id": ext})
    return mid
