"""Central error handling: JSON for /api, no stack traces to users."""
from __future__ import annotations

import logging
import sqlite3

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from backend.services.errors import ServiceError

log = logging.getLogger(__name__)


def error_response(status: int, code: str, message: str, field: str | None = None, extra: dict | None = None):
    body = {"error": message, "code": code}
    if field:
        body["field"] = field
    if extra:
        body.update(extra)
    return jsonify(body), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ServiceError)
    def handle_service(exc: ServiceError):
        return error_response(exc.status, exc.code, exc.message, exc.field, exc.extra)

    @app.errorhandler(sqlite3.IntegrityError)
    def handle_integrity(exc: sqlite3.IntegrityError):
        # Services translate expected conflicts; anything reaching here is a rule the DB enforced.
        log.warning("Integrity error on %s %s: %s", request.method, request.path, exc)
        message = str(exc)
        if "FOREIGN KEY" in message or "UNIQUE" in message or "CHECK" in message or "NOT NULL" in message:
            message = "The change conflicts with existing data."
        return error_response(409, "conflict", message)

    @app.errorhandler(HTTPException)
    def handle_http(exc: HTTPException):
        if request.path.startswith("/api/"):
            code = (exc.name or "error").lower().replace(" ", "_")
            return error_response(exc.code or 500, code, exc.description or exc.name)
        return exc

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception):
        # Full details go to the server log only.
        log.exception("Unhandled error on %s %s", request.method, request.path)
        return error_response(500, "internal_error", "An unexpected error occurred. It has been logged.")
