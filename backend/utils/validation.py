"""Server-side request validation helpers."""
from __future__ import annotations

from typing import Any

from flask import request

from backend.services.errors import ServiceError


class ValidationError(ServiceError):
    def __init__(self, message: str, field: str | None = None):
        super().__init__("invalid_request", message, 400, field)


def json_body() -> dict[str, Any]:
    if not request.is_json:
        raise ValidationError("Request body must be JSON (Content-Type: application/json).")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def require_str(data: dict, field: str, *, max_length: int, strip: bool = True, allow_empty: bool = False) -> str:
    value = data.get(field)
    if not isinstance(value, str):
        raise ValidationError(f"'{field}' is required and must be text.", field)
    if strip:
        value = value.strip()
    if not allow_empty and value == "":
        raise ValidationError(f"'{field}' must not be empty.", field)
    if len(value) > max_length:
        raise ValidationError(f"'{field}' must be at most {max_length} characters.", field)
    return value


def query_int(name: str, *, default: int, minimum: int, maximum: int) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError(f"'{name}' must be an integer.", name) from None
    if not minimum <= value <= maximum:
        raise ValidationError(f"'{name}' must be between {minimum} and {maximum}.", name)
    return value
