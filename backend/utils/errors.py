"""Central error handling: JSON for /api, no stack traces to users."""
from __future__ import annotations

import logging

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


def error_response(status: int, code: str, message: str):
    return jsonify({"error": message, "code": code}), status


def register_error_handlers(app: Flask) -> None:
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
