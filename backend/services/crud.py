"""Generic create/update/delete for simple reference tables, with validation,
foreign-key existence checks, friendly conflict messages and activity logging."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any, Callable

from backend.database.db import transaction
from backend.models import rows
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.services.fields import CODE_PATTERN, Field, FieldError, clean


@dataclass(frozen=True)
class Entity:
    table: str
    label: str
    fields: dict[str, Field]
    unique_message: str
    in_use_message: str
    # Extra cross-field checks: (cleaned_values, existing_row_or_None) -> None
    validator: Callable[[dict[str, Any], sqlite3.Row | None], None] | None = None


def check_foreign_keys(conn: sqlite3.Connection, specs: dict[str, Field], values: dict[str, Any]) -> None:
    for name, value in values.items():
        spec = specs[name]
        if spec.kind == "fk" and value is not None and not rows.exists(conn, spec.fk_table, value):
            raise FieldError(name, f"{spec.label or name} does not exist.")


def create(conn: sqlite3.Connection, entity: Entity, data: dict, *, user_id: int | None) -> int:
    values = clean(entity.fields, data)
    check_foreign_keys(conn, entity.fields, values)
    if entity.validator:
        entity.validator(values, None)
    try:
        with transaction(conn):
            row_id = rows.insert(conn, entity.table, values)
            log_event(conn, f"{entity.table}_created", user_id=user_id, entity_type=entity.table,
                      entity_id=row_id, details=_loggable(values))
    except sqlite3.IntegrityError as exc:
        raise _conflict(entity, exc) from exc
    return row_id


def update(conn: sqlite3.Connection, entity: Entity, row_id: int, data: dict, *, user_id: int | None) -> None:
    existing = rows.get(conn, entity.table, row_id)
    if existing is None:
        raise not_found(entity.label)
    values = clean(entity.fields, data, partial=True)
    if not values:
        raise ServiceError("invalid_request", "No fields to update.")
    check_foreign_keys(conn, entity.fields, values)
    if entity.validator:
        entity.validator({**dict(existing), **values}, existing)
    try:
        with transaction(conn):
            rows.update(conn, entity.table, row_id, values)
            log_event(conn, f"{entity.table}_updated", user_id=user_id, entity_type=entity.table,
                      entity_id=row_id, details=_loggable(values))
    except sqlite3.IntegrityError as exc:
        raise _conflict(entity, exc) from exc


def delete(conn: sqlite3.Connection, entity: Entity, row_id: int, *, user_id: int | None) -> None:
    if not rows.exists(conn, entity.table, row_id):
        raise not_found(entity.label)
    try:
        with transaction(conn):
            rows.delete(conn, entity.table, row_id)
            log_event(conn, f"{entity.table}_deleted", user_id=user_id, entity_type=entity.table, entity_id=row_id)
    except sqlite3.IntegrityError as exc:
        if "FOREIGN KEY" in str(exc):
            raise ServiceError("in_use", entity.in_use_message, 409) from exc
        raise ServiceError("conflict", str(exc), 409) from exc


def _conflict(entity: Entity, exc: sqlite3.IntegrityError) -> ServiceError:
    msg = str(exc)
    if "UNIQUE" in msg:
        return ServiceError("duplicate", entity.unique_message, 409)
    if "FOREIGN KEY" in msg:
        return ServiceError("invalid_reference", "A referenced record does not exist.", 409)
    if "CHECK" in msg:
        return ServiceError("invalid_request", f"{entity.label}: values break a data rule.", 400)
    return ServiceError("conflict", msg, 409)  # trigger messages are already user-facing


def _loggable(values: dict) -> dict:
    return {k: v for k, v in values.items() if v is not None}


# ---------------------------------------------------------------- entity definitions
def _period_dates(values: dict, _existing) -> None:
    s, e = values.get("start_date"), values.get("end_date")
    if s and e and s > e:
        raise FieldError("end_date", "End date must be on or after the start date.")


DEPARTMENT = Entity(
    table="departments", label="Department",
    fields={
        "code": Field("str", required=True, max_length=20, pattern=CODE_PATTERN, label="Code"),
        "name": Field("str", required=True, max_length=200, label="Name"),
    },
    unique_message="A department with this code already exists.",
    in_use_message="This department still has programs, courses or faculty; it cannot be deleted.",
)

PROGRAM = Entity(
    table="programs", label="Program",
    fields={
        "department_id": Field("fk", required=True, fk_table="departments", label="Department"),
        "code": Field("str", required=True, max_length=20, pattern=CODE_PATTERN, label="Code"),
        "name": Field("str", required=True, max_length=200, label="Name"),
        "degree": Field("str", max_length=20, label="Degree", default="B.E."),
        "duration_semesters": Field("int", minimum=1, maximum=12, label="Duration (semesters)", default=8),
    },
    unique_message="This department already has a program with this code.",
    in_use_message="This program has students; it cannot be deleted.",
)

PERIOD = Entity(
    table="academic_periods", label="Academic period",
    fields={
        "code": Field("str", required=True, max_length=40, pattern=CODE_PATTERN, label="Code"),
        "label": Field("str", required=True, max_length=200, label="Label"),
        "start_date": Field("date", label="Start date"),
        "end_date": Field("date", label="End date"),
    },
    unique_message="An academic period with this code already exists.",
    in_use_message="This period is used by enrolments, teaching assignments or syllabi; it cannot be deleted.",
    validator=_period_dates,
)

COURSE = Entity(
    table="courses", label="Course",
    fields={
        "department_id": Field("fk", required=True, fk_table="departments", label="Department"),
        "code": Field("str", required=True, max_length=20, pattern=CODE_PATTERN, label="Course code"),
        "title": Field("str", required=True, max_length=200, label="Title"),
        "credits": Field("float", required=True, minimum=0, maximum=40, label="Credits"),
        "semester": Field("int", minimum=1, maximum=12, label="Semester"),
        "course_type": Field("choice", choices=("core", "elective", "lab", "other"), label="Type", default="core"),
    },
    unique_message="A course with this code already exists.",
    in_use_message="This course has enrolments or syllabus versions; it cannot be deleted.",
)
