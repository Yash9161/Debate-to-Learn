"""Service-layer errors, turned into JSON responses by utils/errors.py."""
from __future__ import annotations


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, field: str | None = None, extra=None):
        super().__init__(message)
        self.code, self.message, self.status, self.field, self.extra = code, message, status, field, extra


def not_found(what: str) -> ServiceError:
    return ServiceError("not_found", f"{what} not found.", 404)
