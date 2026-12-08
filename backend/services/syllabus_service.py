"""Syllabus versions: create (PDF or manual), review/edit drafts, approve, revise, delete.

Rules:
  * Extraction output is a draft; only approved versions feed AI steps (rule 3).
  * Approved versions are immutable (rule 10; also enforced by DB triggers).
  * Faculty may edit syllabi only for courses they are assigned to; admins for any course.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from backend.database.db import transaction
from backend.models import rows, settings
from backend.models import syllabus as model
from backend.services import pdf_service
from backend.services.audit_service import log_event
from backend.services.crud import check_foreign_keys
from backend.services.errors import ServiceError, not_found
from backend.services.fields import Field, FieldError, clean
from backend.services.syllabus_extract import parse_syllabus_text

VERSION_FIELDS = {
    "course_id": Field("fk", required=True, fk_table="courses", label="Course"),
    "version_label": Field("str", required=True, max_length=60, label="Version label"),
    "regulation": Field("str", max_length=60, label="Regulation"),
    "effective_period_id": Field("fk", fk_table="academic_periods", label="Effective period"),
}
EDITABLE_STATUSES = ("draft", "extraction_failed")
CO_CODE_RE = re.compile(r"^CO\d{1,2}$")
MAX_TOPICS = 300
MAX_OUTCOMES = 30


# ---------------------------------------------------------------- permissions
def can_edit_course(conn: sqlite3.Connection, user: sqlite3.Row, course_id: int) -> bool:
    if user["role"] == "admin":
        return True
    return user["role"] == "faculty" and course_id in model.faculty_course_ids(conn, user["id"])


def _require_edit(conn, user, course_id: int) -> None:
    if not can_edit_course(conn, user, course_id):
        raise ServiceError("forbidden", "Only faculty assigned to this course (or an admin) can change its syllabus.", 403)


def _get(conn, version_id: int) -> sqlite3.Row:
    v = model.get_version(conn, version_id)
    if v is None:
        raise not_found("Syllabus version")
    return v


def _require_draft(v: sqlite3.Row) -> None:
    if v["status"] not in EDITABLE_STATUSES:
        raise ServiceError("locked", "This version is approved and cannot be changed. Create a new version instead.", 409)


# ---------------------------------------------------------------- views
def version_json(conn, v: sqlite3.Row, user: sqlite3.Row, *, detail: bool = False) -> dict:
    out = {k: v[k] for k in v.keys() if k not in ("source_file", "extraction_notes")}
    out["warnings"] = json.loads(v["extraction_notes"]) if v["extraction_notes"] else []
    out["has_file"] = bool(v["source_file"]) if "source_file" in v.keys() else None
    out["can_edit"] = v["status"] in EDITABLE_STATUSES and can_edit_course(conn, user, v["course_id"])
    out["can_revise"] = v["status"] == "approved" and can_edit_course(conn, user, v["course_id"])
    if detail:
        links = model.topic_outcome_codes(conn, v["id"])
        out["topics"] = [{**dict(t), "outcome_codes": links.get(t["id"], [])} for t in model.topics(conn, v["id"])]
        out["outcomes"] = [dict(o) for o in model.outcomes(conn, v["id"])]
        out["extracted_text"] = model.get_extracted_text(conn, v["id"])
    return out


def list_for_user(conn, user: sqlite3.Row, course_id: int | None, mine: bool) -> list[dict]:
    course_ids = model.faculty_course_ids(conn, user["id"]) if mine and user["role"] == "faculty" else None
    return [version_json(conn, v, user) for v in model.list_versions(conn, course_id=course_id, course_ids=course_ids)]


# ---------------------------------------------------------------- create
def _clean_version_fields(conn, data: dict) -> dict:
    values = clean(VERSION_FIELDS, data)
    check_foreign_keys(conn, VERSION_FIELDS, values)
    if model.label_exists(conn, values["course_id"], values["version_label"]):
        raise FieldError("version_label", "This course already has a version with that label.")
    return values


def create_manual(conn, data: dict, *, user: sqlite3.Row) -> int:
    values = _clean_version_fields(conn, data)
    _require_edit(conn, user, values["course_id"])
    with transaction(conn):
        vid = rows.insert(conn, "syllabus_versions", {**values, "status": "draft", "source": "manual",
                                                      "created_by": user["id"]})
        log_event(conn, "syllabus_created", user_id=user["id"], entity_type="syllabus_version", entity_id=vid,
                  details={"course_id": values["course_id"], "source": "manual"})
    return vid


def create_from_pdf(conn, form: dict, filename: str | None, data: bytes, *, user: sqlite3.Row,
                    upload_root: Path) -> int:
    """Validate and store the PDF, extract text, and create a draft (or an extraction_failed version)."""
    values = _clean_version_fields(conn, form)
    _require_edit(conn, user, values["course_id"])
    pdf_service.validate_pdf_upload(filename, data)

    status, error, text, pages, parsed = "draft", None, None, None, None
    try:
        text, pages = pdf_service.extract_text(data, max_pages=int(settings.get(conn, "syllabus.max_pdf_pages")),
                                               min_chars=int(settings.get(conn, "syllabus.min_text_chars")))
        parsed = parse_syllabus_text(text)
        if not any(u["topics"] for u in parsed["units"]):
            status = "extraction_failed"
            error = ("Text was read, but no unit/module headings with topics were recognised. "
                     "Use the extracted text shown below to enter topics manually.")
    except pdf_service.ExtractionError as exc:
        status, error = "extraction_failed", str(exc)

    stored = pdf_service.store_pdf(upload_root, filename, data)
    try:
        with transaction(conn):
            vid = rows.insert(conn, "syllabus_versions", {
                **values, "status": status, "source": "pdf", "source_file": stored.relative_path,
                "original_filename": stored.original_filename, "file_sha256": stored.sha256,
                "file_size": stored.size, "page_count": pages, "extracted_text": text,
                "extraction_error": error,
                "extraction_notes": json.dumps(parsed["warnings"]) if parsed else None,
                "created_by": user["id"]})
            if parsed and status == "draft":
                _write_content(conn, vid,
                               [{"unit_no": u["unit_no"], "unit_title": u["unit_title"], "text": t, "outcome_codes": []}
                                for u in parsed["units"] for t in u["topics"]],
                               parsed["outcomes"])
            log_event(conn, "syllabus_uploaded", user_id=user["id"], entity_type="syllabus_version", entity_id=vid,
                      details={"course_id": values["course_id"], "status": status, "pages": pages,
                               "file": stored.original_filename, "sha256": stored.sha256})
    except BaseException:
        pdf_service.delete_stored(upload_root, stored.relative_path)
        raise
    return vid


# ---------------------------------------------------------------- edit drafts
def _clean_content(data: Any) -> tuple[list[dict], list[dict]]:
    if not isinstance(data, dict):
        raise ServiceError("invalid_request", "Request body must be a JSON object.")
    raw_topics, raw_outcomes = data.get("topics", []), data.get("outcomes", [])
    if not isinstance(raw_topics, list) or not isinstance(raw_outcomes, list):
        raise ServiceError("invalid_request", "'topics' and 'outcomes' must be lists.")
    if len(raw_topics) > MAX_TOPICS or len(raw_outcomes) > MAX_OUTCOMES:
        raise ServiceError("invalid_request", f"At most {MAX_TOPICS} topics and {MAX_OUTCOMES} outcomes.")

    outcomes, codes = [], set()
    for i, o in enumerate(raw_outcomes, start=1):
        if not isinstance(o, dict):
            raise FieldError("outcomes", f"Outcome {i} is invalid.")
        code = re.sub(r"[\s.\-]", "", str(o.get("code") or "")).upper()
        if not CO_CODE_RE.match(code):
            raise FieldError("outcomes", f"Outcome {i}: code must look like CO1, CO2 ...")
        if code in codes:
            raise FieldError("outcomes", f"Outcome code {code} is used twice.")
        desc = o.get("description")
        if not isinstance(desc, str) or not desc.strip():
            raise FieldError("outcomes", f"Outcome {code}: description is required.")
        if len(desc) > 1000:
            raise FieldError("outcomes", f"Outcome {code}: description is too long (max 1000).")
        codes.add(code)
        outcomes.append({"code": code, "description": desc.strip()})

    topics = []
    for i, t in enumerate(raw_topics, start=1):
        if not isinstance(t, dict):
            raise FieldError("topics", f"Topic {i} is invalid.")
        text = t.get("text")
        if not isinstance(text, str) or not text.strip():
            raise FieldError("topics", f"Topic {i}: text is required.")
        if len(text) > 500:
            raise FieldError("topics", f"Topic {i}: text is too long (max 500 characters).")
        unit_no = t.get("unit_no")
        if unit_no in ("", None):
            unit_no = None
        else:
            try:
                unit_no = int(unit_no)
            except (TypeError, ValueError):
                raise FieldError("topics", f"Topic {i}: unit must be a whole number.") from None
            if not 1 <= unit_no <= 50:
                raise FieldError("topics", f"Topic {i}: unit must be between 1 and 50.")
        unit_title = t.get("unit_title")
        unit_title = unit_title.strip()[:200] if isinstance(unit_title, str) and unit_title.strip() else None
        tcodes = t.get("outcome_codes") or []
        if not isinstance(tcodes, list):
            raise FieldError("topics", f"Topic {i}: outcome_codes must be a list.")
        tcodes = [re.sub(r"[\s.\-]", "", str(c)).upper() for c in tcodes]
        unknown = [c for c in tcodes if c not in codes]
        if unknown:
            raise FieldError("topics", f"Topic {i}: unknown outcome code(s) {', '.join(unknown)}.")
        topics.append({"unit_no": unit_no, "unit_title": unit_title, "text": re.sub(r"\s+", " ", text).strip(),
                       "outcome_codes": sorted(set(tcodes))})
    return topics, outcomes


def _write_content(conn, version_id: int, topics: list[dict], outcomes: list[dict]) -> None:
    model.clear_content(conn, version_id)
    outcome_ids = {o["code"]: model.insert_outcome(conn, version_id, o["code"], o["description"]) for o in outcomes}
    for order, t in enumerate(topics, start=1):
        tid = model.insert_topic(conn, version_id, unit_no=t["unit_no"], unit_title=t["unit_title"],
                                 order_no=order, text=t["text"])
        for code in t.get("outcome_codes", []):
            if code in outcome_ids:
                model.link_topic_outcome(conn, tid, outcome_ids[code])


def save_content(conn, version_id: int, data: Any, *, user: sqlite3.Row) -> None:
    v = _get(conn, version_id)
    _require_edit(conn, user, v["course_id"])
    _require_draft(v)
    topics, outcomes = _clean_content(data)
    with transaction(conn):
        _write_content(conn, version_id, topics, outcomes)
        if v["status"] == "extraction_failed":  # manual content replaces the failed extraction
            conn.execute("UPDATE syllabus_versions SET status = 'draft' WHERE id = ?", (version_id,))
        log_event(conn, "syllabus_content_saved", user_id=user["id"], entity_type="syllabus_version",
                  entity_id=version_id, details={"topics": len(topics), "outcomes": len(outcomes)})


def update_details(conn, version_id: int, data: dict, *, user: sqlite3.Row) -> None:
    v = _get(conn, version_id)
    _require_edit(conn, user, v["course_id"])
    _require_draft(v)
    fields = {k: VERSION_FIELDS[k] for k in ("version_label", "regulation", "effective_period_id")}
    values = clean(fields, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    if "version_label" in values and not values["version_label"]:
        raise FieldError("version_label", "Version label is required.")
    check_foreign_keys(conn, fields, values)
    if values.get("version_label") and values["version_label"] != v["version_label"] \
            and model.label_exists(conn, v["course_id"], values["version_label"]):
        raise FieldError("version_label", "This course already has a version with that label.")
    with transaction(conn):
        rows.update(conn, "syllabus_versions", version_id, values)
        log_event(conn, "syllabus_details_updated", user_id=user["id"], entity_type="syllabus_version",
                  entity_id=version_id, details=values)


def approve(conn, version_id: int, *, user: sqlite3.Row) -> None:
    v = _get(conn, version_id)
    _require_edit(conn, user, v["course_id"])
    if v["status"] != "draft":
        raise ServiceError("invalid_state", "Only a draft with reviewed topics can be approved.", 409)
    if not model.topics(conn, version_id):
        raise ServiceError("invalid_state", "Add at least one topic before approving.", 409)
    with transaction(conn):
        conn.execute("UPDATE syllabus_versions SET status = 'approved', approved_by = ?, "
                     "approved_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (user["id"], version_id))
        log_event(conn, "syllabus_approved", user_id=user["id"], entity_type="syllabus_version", entity_id=version_id,
                  details={"course_id": v["course_id"], "version_label": v["version_label"]})


def revise(conn, version_id: int, data: dict, *, user: sqlite3.Row) -> int:
    """Start a new draft from an approved version (the approved one stays unchanged)."""
    v = _get(conn, version_id)
    _require_edit(conn, user, v["course_id"])
    if v["status"] != "approved":
        raise ServiceError("invalid_state", "Only an approved version can be revised.", 409)
    values = clean({"version_label": VERSION_FIELDS["version_label"]}, data)
    if model.label_exists(conn, v["course_id"], values["version_label"]):
        raise FieldError("version_label", "This course already has a version with that label.")
    links = model.topic_outcome_codes(conn, version_id)
    topics = [{"unit_no": t["unit_no"], "unit_title": t["unit_title"], "text": t["text"],
               "outcome_codes": links.get(t["id"], [])} for t in model.topics(conn, version_id)]
    outcomes = [{"code": o["code"], "description": o["description"]} for o in model.outcomes(conn, version_id)]
    with transaction(conn):
        vid = rows.insert(conn, "syllabus_versions", {
            "course_id": v["course_id"], "version_label": values["version_label"], "regulation": v["regulation"],
            "effective_period_id": v["effective_period_id"], "status": "draft", "source": "manual",
            "parent_version_id": version_id, "created_by": user["id"]})
        _write_content(conn, vid, topics, outcomes)
        log_event(conn, "syllabus_revised", user_id=user["id"], entity_type="syllabus_version", entity_id=vid,
                  details={"from_version_id": version_id})
    return vid


def delete_draft(conn, version_id: int, *, user: sqlite3.Row, upload_root: Path) -> None:
    v = _get(conn, version_id)
    _require_edit(conn, user, v["course_id"])
    _require_draft(v)
    if conn.execute("SELECT 1 FROM syllabus_versions WHERE parent_version_id = ?", (version_id,)).fetchone():
        raise ServiceError("in_use", "Another version was created from this one; it cannot be deleted.", 409)
    with transaction(conn):
        rows.delete(conn, "syllabus_versions", version_id)
        log_event(conn, "syllabus_draft_deleted", user_id=user["id"], entity_type="syllabus_version",
                  entity_id=version_id, details={"course_id": v["course_id"], "version_label": v["version_label"]})
    if v["source_file"] and not model.other_versions_using_file(conn, v["source_file"], version_id):
        pdf_service.delete_stored(upload_root, v["source_file"])


def file_path(conn, version_id: int, upload_root: Path) -> tuple[Path, str]:
    v = _get(conn, version_id)
    if not v["source_file"]:
        raise not_found("Uploaded file")
    path = pdf_service.resolve_stored(upload_root, v["source_file"])
    if not path.exists():
        raise not_found("Uploaded file")
    return path, v["original_filename"] or "syllabus.pdf"
