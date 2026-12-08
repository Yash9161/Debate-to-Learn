"""Declarative field validation shared by the JSON API and CSV import.

Values may arrive as JSON types or as strings (CSV, HTML forms); both are accepted
and converted. Every error names the field.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from backend.services.errors import ServiceError

CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._\-]*$"
_INT_RE = re.compile(r"^[+-]?\d+$")


@dataclass(frozen=True)
class Field:
    kind: str                      # str | int | float | date | bool | choice | fk
    required: bool = False
    max_length: int = 200
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple = ()
    fk_table: str | None = None    # for kind == 'fk'
    pattern: str | None = None
    label: str | None = None
    default: Any = None
    strip: bool = True             # False for passwords


class FieldError(ServiceError):
    def __init__(self, name: str, message: str):
        super().__init__("invalid_field", message, 400, name)


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def clean_value(name: str, spec: Field, value: Any) -> Any:
    label = spec.label or name
    if _empty(value):
        if spec.required:
            raise FieldError(name, f"{label} is required.")
        return None

    if spec.kind == "str":
        if not isinstance(value, str):
            raise FieldError(name, f"{label} must be text.")
        if spec.strip:
            value = value.strip()
        if len(value) > spec.max_length:
            raise FieldError(name, f"{label} must be at most {spec.max_length} characters.")
        if spec.pattern and not re.match(spec.pattern, value):
            raise FieldError(name, f"{label} may contain only letters, digits, dot, underscore and hyphen.")
        return value

    if spec.kind in ("int", "fk"):
        if isinstance(value, bool):
            raise FieldError(name, f"{label} must be a whole number.")
        if isinstance(value, str):
            if not _INT_RE.match(value.strip()):
                raise FieldError(name, f"{label} must be a whole number.")
            value = int(value.strip())
        elif isinstance(value, float) and value.is_integer():
            value = int(value)
        if not isinstance(value, int):
            raise FieldError(name, f"{label} must be a whole number.")
        _check_range(name, label, spec, value)
        return value

    if spec.kind == "float":
        if isinstance(value, bool):
            raise FieldError(name, f"{label} must be a number.")
        try:
            value = float(value.strip()) if isinstance(value, str) else float(value)
        except (TypeError, ValueError):
            raise FieldError(name, f"{label} must be a number.") from None
        if math.isnan(value) or math.isinf(value):
            raise FieldError(name, f"{label} must be a number.")
        _check_range(name, label, spec, value)
        return value

    if spec.kind == "date":
        if not isinstance(value, str) or len(value.strip()) != 10:
            raise FieldError(name, f"{label} must be a date in YYYY-MM-DD format.")
        try:
            return date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            raise FieldError(name, f"{label} must be a valid date in YYYY-MM-DD format.") from None

    if spec.kind == "bool":
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, int) and value in (0, 1):
            return value
        if isinstance(value, str) and value.strip().lower() in {"1", "true", "yes", "0", "false", "no"}:
            return 1 if value.strip().lower() in {"1", "true", "yes"} else 0
        raise FieldError(name, f"{label} must be true or false.")

    if spec.kind == "choice":
        if not isinstance(value, str) or value.strip() not in spec.choices:
            raise FieldError(name, f"{label} must be one of: {', '.join(spec.choices)}.")
        return value.strip()

    raise ValueError(f"Unknown field kind {spec.kind}")  # programming error


def _check_range(name: str, label: str, spec: Field, value: float) -> None:
    if spec.minimum is not None and value < spec.minimum:
        raise FieldError(name, f"{label} must be at least {spec.minimum:g}.")
    if spec.maximum is not None and value > spec.maximum:
        raise FieldError(name, f"{label} must be at most {spec.maximum:g}.")


def clean(specs: dict[str, Field], data: dict[str, Any], *, partial: bool = False) -> dict[str, Any]:
    """Validate a dict against specs. Unknown keys are rejected. With partial=True
    only supplied keys are validated (PATCH)."""
    if not isinstance(data, dict):
        raise ServiceError("invalid_request", "Request body must be a JSON object.")
    unknown = sorted(set(data) - set(specs))
    if unknown:
        raise ServiceError("invalid_request", f"Unknown field(s): {', '.join(unknown)}.", 400, unknown[0])
    out: dict[str, Any] = {}
    for name, spec in specs.items():
        if name in data:
            out[name] = clean_value(name, spec, data[name])
        elif not partial:
            if spec.required:
                raise FieldError(name, f"{spec.label or name} is required.")
            if spec.default is not None:
                out[name] = spec.default
    return out
