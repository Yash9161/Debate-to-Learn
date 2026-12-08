"""CSV / Excel (.xlsx) import of courses, faculty, students, enrolments and NPTEL data.

How it works: every row is applied through the same service functions as the
API, each inside its own savepoint, all inside one transaction.
  * preview -> the whole transaction is rolled back; the caller sees exactly the
    errors a commit would hit (including duplicates and data-rule violations).
  * commit  -> committed only if every row succeeded; otherwise nothing is written.

Academic kinds only create records (an existing key is an error). NPTEL kinds
create OR update (matched by NPTEL course ID) because refreshing availability
and verification is their purpose; each row reports created/updated/unchanged.
"""
from __future__ import annotations

import csv
import io
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable

from backend.database.db import transaction
from backend.models import rows, settings
from backend.services import academic_service, competency_service, crud, nptel_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError

MAX_ERRORS_RETURNED = 200


@dataclass(frozen=True)
class Kind:
    name: str
    required: tuple[str, ...]
    optional: tuple[str, ...]
    apply: Callable[[sqlite3.Connection, dict, int, bool], dict]   # (conn, row, admin_id, generate) -> result
    field_to_column: dict[str, str]


class _RowError(Exception):
    def __init__(self, column: str | None, message: str):
        self.column, self.message = column, message


class _Rollback(Exception):
    pass


# ---------------------------------------------------------------- code -> id resolution
def _lookup(conn, table: str, column: str, value: str | None, label: str, csv_column: str,
            required: bool = True) -> int | None:
    if value is None or value.strip() == "":
        if required:
            raise _RowError(csv_column, f"{label} is required.")
        return None
    found = rows.find_id(conn, table, column, value.strip())
    if found is None:
        raise _RowError(csv_column, f"{label} '{value.strip()}' does not exist.")
    return found


def _apply_course(conn, r: dict, admin_id: int, _gen: bool) -> dict:
    payload = {
        "department_id": _lookup(conn, "departments", "code", r.get("department_code"), "Department",
                                 "department_code"),
        "code": r.get("code"), "title": r.get("title"), "credits": r.get("credits"),
        "semester": r.get("semester"), "course_type": r.get("course_type") or None,
    }
    crud.create(conn, crud.COURSE, {k: v for k, v in payload.items() if v is not None}, user_id=admin_id)
    return {}


def _apply_faculty(conn, r: dict, admin_id: int, generate: bool) -> dict:
    payload = {
        "username": r.get("username"), "full_name": r.get("full_name"), "email": r.get("email"),
        "department_id": _lookup(conn, "departments", "code", r.get("department_code"), "Department",
                                 "department_code", required=False),
        "employee_code": r.get("employee_code"), "designation": r.get("designation"),
        "expertise": r.get("expertise"), "generate_password": generate,
    }
    res = academic_service.create_faculty(conn, payload, admin_id=admin_id)
    return {"username": r.get("username", "").strip(), "temporary_password": res["temporary_password"]}


def _apply_student(conn, r: dict, admin_id: int, generate: bool) -> dict:
    dept = _lookup(conn, "departments", "code", r.get("department_code"), "Department", "department_code")
    prog_code = (r.get("program_code") or "").strip()
    if not prog_code:
        raise _RowError("program_code", "Program is required.")
    prog = conn.execute("SELECT id FROM programs WHERE department_id = ? AND code = ?", (dept, prog_code)).fetchone()
    if prog is None:
        raise _RowError("program_code", f"Program '{prog_code}' does not exist in that department.")
    scale_name = (r.get("grade_scale") or "").strip()
    scale_id = None
    if scale_name:
        scale_id = rows.find_id(conn, "grade_scales", "name", scale_name)
        if scale_id is None:
            raise _RowError("grade_scale", f"Grade scale '{scale_name}' does not exist.")
    payload = {
        "username": r.get("username"), "full_name": r.get("full_name"), "email": r.get("email"),
        "program_id": prog[0], "roll_no": r.get("roll_no"), "admission_year": r.get("admission_year"),
        "current_semester": r.get("current_semester"), "grade_scale_id": scale_id, "generate_password": generate,
    }
    res = academic_service.create_student(conn, payload, admin_id=admin_id)
    return {"username": res["username"], "temporary_password": res["temporary_password"]}


def _apply_enrolment(conn, r: dict, admin_id: int, _gen: bool) -> dict:
    payload = {
        "student_id": _lookup(conn, "students", "roll_no", r.get("roll_no"), "Roll number", "roll_no"),
        "course_id": _lookup(conn, "courses", "code", r.get("course_code"), "Course", "course_code"),
        "period_id": _lookup(conn, "academic_periods", "code", r.get("period_code"), "Period", "period_code"),
        "attempt_no": r.get("attempt_no") or None, "grade": r.get("grade") or None,
        "withdrawn": r.get("withdrawn") or None,
    }
    academic_service.create_enrolment(conn, {k: v for k, v in payload.items() if v is not None}, admin_id=admin_id)
    return {}


KINDS: dict[str, Kind] = {
    "courses": Kind("courses", ("department_code", "code", "title", "credits"), ("semester", "course_type"),
                    _apply_course, {"department_id": "department_code"}),
    "faculty": Kind("faculty", ("username", "full_name"),
                    ("email", "department_code", "employee_code", "designation", "expertise"),
                    _apply_faculty, {"department_id": "department_code"}),
    "students": Kind("students", ("roll_no", "full_name", "department_code", "program_code"),
                     ("username", "email", "admission_year", "current_semester", "grade_scale"),
                     _apply_student, {"program_id": "program_code", "grade_scale_id": "grade_scale"}),
    "enrolments": Kind("enrolments", ("roll_no", "course_code", "period_code"), ("attempt_no", "grade", "withdrawn"),
                       _apply_enrolment, {"student_id": "roll_no", "course_id": "course_code",
                                          "period_id": "period_code"}),
    "nptel_courses": Kind("nptel_courses", ("nptel_course_id", "title"),
                          ("discipline", "institute", "instructor", "duration_weeks", "level", "prerequisites_text",
                           "url", "run_period", "start_date", "end_date", "exam_date", "verified",
                           "last_verified_date", "is_sample"),
                          lambda conn, r, admin, _g: nptel_service.import_course_row(conn, r, admin),
                          {"external_id": "nptel_course_id"}),
    "nptel_modules": Kind("nptel_modules", ("nptel_course_id", "module_title"), ("week_no", "module_topics"),
                          lambda conn, r, admin, _g: nptel_service.import_module_row(conn, r, admin),
                          {"title": "module_title", "topics_text": "module_topics"}),
    "topic_evidence": Kind("topic_evidence",
                           ("roll_no", "course_code", "version_label", "assessment_name", "score", "max_score"),
                           ("topic_id", "co_code", "assessed_on"),
                           lambda conn, r, user, _g: competency_service.import_evidence_row(conn, r, user),
                           {"student_id": "roll_no", "outcome_code": "co_code", "version_id": "version_label"}),
}
MAX_COLUMNS = 40


# ---------------------------------------------------------------- parsing
def _normalize_header(h) -> str:
    return str(h or "").strip().lower().replace(" ", "_")


def _csv_rows(data: bytes):
    if b"\x00" in data:
        raise ServiceError("invalid_file", "This does not look like a CSV text file.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ServiceError("invalid_file",
                           "The file must be UTF-8 encoded. In Excel use 'Save As > CSV UTF-8', or upload the .xlsx.") from None
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        for record in reader:
            yield reader.line_num, record
    except csv.Error as exc:
        raise ServiceError("invalid_file", f"The CSV is malformed near line {reader.line_num}: {exc}.") from None


def _xlsx_cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _xlsx_rows(data: bytes):
    """First worksheet only; formulas give their last calculated value."""
    if not data.startswith(b"PK\x03\x04"):
        raise ServiceError("invalid_file", "This is not a valid .xlsx file. Old .xls files are not supported; "
                           "save as .xlsx or CSV UTF-8.")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many types for damaged files
        raise ServiceError("invalid_file", "The Excel file could not be read; it may be damaged or password-protected.") from None
    try:
        ws = wb.worksheets[0]
        for i, row in enumerate(ws.iter_rows(values_only=True, max_col=MAX_COLUMNS), start=1):
            yield i, [_xlsx_cell(v) for v in row]
    finally:
        wb.close()


def parse_file(data: bytes, filename: str, kind: Kind, max_rows: int) -> list[tuple[int, dict]]:
    if not data or not data.strip():
        raise ServiceError("invalid_file", "The file is empty.")
    source = _xlsx_rows(data) if filename.lower().endswith(".xlsx") else _csv_rows(data)
    header = None
    out = []
    for line, record in source:
        if header is None:
            if not any(str(c).strip() for c in record):
                continue  # leading blank rows (common in spreadsheets)
            header = [_normalize_header(h) for h in record]
            while header and not header[-1]:
                header.pop()
            dupes = sorted({c for c in header if header.count(c) > 1 and c})
            if dupes:
                raise ServiceError("invalid_file", f"Duplicate column(s): {', '.join(dupes)}.")
            missing = [c for c in kind.required if c not in header]
            unknown = [c for c in header if c and c not in kind.required + kind.optional]
            if missing or unknown:
                parts = []
                if missing:
                    parts.append("missing required column(s): " + ", ".join(missing))
                if unknown:
                    parts.append("unknown column(s): " + ", ".join(unknown))
                raise ServiceError("invalid_file", "Header problem - " + "; ".join(parts) + ". "
                                   f"Expected columns: {', '.join(kind.required + kind.optional)}.",
                                   extra={"expected_columns": list(kind.required + kind.optional)})
            continue
        if not any(str(c).strip() for c in record):
            continue
        if any(str(c).strip() for c in record[len(header):]):
            out.append((line, {"__error__": f"Row has values beyond the {len(header)} named columns."}))
            continue
        row = {c: (record[i].strip() if i < len(record) else "") for i, c in enumerate(header) if c}
        out.append((line, row))
        if len(out) > max_rows:
            raise ServiceError("invalid_file", f"Too many rows: at most {max_rows} per file.")
    if header is None:
        raise ServiceError("invalid_file", "The file has no header row.")
    if not out:
        raise ServiceError("invalid_file", "The file has a header but no data rows.")
    return out


def parse_csv(data: bytes, kind: Kind, max_rows: int) -> list[tuple[int, dict]]:
    return parse_file(data, "data.csv", kind, max_rows)


def template(kind_name: str, fmt: str) -> tuple[bytes, str, str]:
    """Header-only template. Returns (bytes, mimetype, filename)."""
    kind = KINDS.get(kind_name)
    if kind is None:
        raise ServiceError("not_found", f"Unknown import type '{kind_name}'.", 404)
    cols = list(kind.required + kind.optional)
    if fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = kind_name
        ws.append(cols)
        buf = io.BytesIO()
        wb.save(buf)
        return (buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                f"{kind_name}_template.xlsx")
    if fmt == "csv":
        return ("\ufeff" + ",".join(cols) + "\r\n").encode("utf-8"), "text/csv", f"{kind_name}_template.csv"
    raise ServiceError("invalid_request", "format must be csv or xlsx.", 400, "format")


# ---------------------------------------------------------------- run
def run_import(conn: sqlite3.Connection, kind_name: str, data: bytes, *, commit: bool, admin_id: int,
               generate_passwords: bool = False, filename: str = "data.csv") -> dict:
    kind = KINDS.get(kind_name)
    if kind is None:
        raise ServiceError("not_found", f"Unknown import type '{kind_name}'.", 404)
    parsed = parse_file(data, filename, kind, int(settings.get(conn, "import.max_rows")))

    errors: list[dict] = []
    results: list[dict] = []
    created = 0
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    generate = generate_passwords and commit and kind.name in ("faculty", "students")
    try:
        with transaction(conn):
            for line, row in parsed:
                if "__error__" in row:
                    errors.append({"row": line, "column": None, "message": row["__error__"]})
                    continue
                try:
                    with transaction(conn):  # savepoint per row
                        result = kind.apply(conn, row, admin_id, generate)
                        results.append(result)
                        counts[result.get("action", "created")] += 1
                        created += 1
                except _RowError as exc:
                    errors.append({"row": line, "column": exc.column, "message": exc.message})
                except ServiceError as exc:
                    column = kind.field_to_column.get(exc.field, exc.field) if exc.field else None
                    errors.append({"row": line, "column": column, "message": exc.message})
                except sqlite3.IntegrityError as exc:
                    errors.append({"row": line, "column": None, "message": f"Data rule violated: {exc}"})
            if not commit or errors:
                raise _Rollback()
            log_event(conn, "import_committed", user_id=admin_id, entity_type="import",
                      details={"kind": kind.name, "rows": created, **counts, "generated_passwords": generate})
    except _Rollback:
        pass

    summary = {
        "kind": kind.name,
        "mode": "commit" if commit else "preview",
        "total_rows": len(parsed),
        "valid_rows": len(parsed) - len({e["row"] for e in errors}),
        "error_count": len(errors),
        "errors": errors[:MAX_ERRORS_RETURNED],
        "errors_truncated": len(errors) > MAX_ERRORS_RETURNED,
        "columns": {"required": list(kind.required), "optional": list(kind.optional)},
        "counts": counts if not errors else None,
    }
    if commit:
        if errors:
            with transaction(conn):
                log_event(conn, "import_rejected", user_id=admin_id, entity_type="import",
                          details={"kind": kind.name, "rows": len(parsed), "errors": len(errors)})
            raise ServiceError("import_rejected",
                               f"Nothing was imported: {len(errors)} problem(s) found. Fix them and try again.",
                               400, extra=summary)
        summary["created"] = counts["created"]
        summary["updated"] = counts["updated"]
        summary["unchanged"] = counts["unchanged"]
        if generate:
            summary["temporary_passwords"] = [r for r in results if r.get("temporary_password")]
    return summary
