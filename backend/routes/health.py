"""GET /api/health: database and configuration state (read-only, no auth)."""
from __future__ import annotations

import logging
import sqlite3

from flask import Blueprint, current_app, jsonify

from backend.database.db import DatabaseNotInitialized, get_db, pragma_report
from backend.database.migrate import status as migration_status
from backend.models import system as system_model
from backend.utils.security import public

bp = Blueprint("health", __name__, url_prefix="/api")
log = logging.getLogger(__name__)


@bp.get("/health")
@public
def health():
    body = {
        "status": "ok",
        "database": {"initialized": False},
        "secret_key_configured": not current_app.config.get("SECRET_KEY_IS_EPHEMERAL", True),
    }
    try:
        conn = get_db()
        mig = migration_status(conn)
        body["database"] = {
            "initialized": mig["current"] is not None,
            "schema_version": mig["current"],
            "pending_migrations": mig["pending"],
            **pragma_report(conn),
        }
        if mig["current"] is not None and not mig["pending"]:
            body["database"]["sample_data_present"] = system_model.sample_data_present(conn)
    except DatabaseNotInitialized:
        body["database"]["message"] = "Database not initialized. Run: python database/init_db.py"
    except sqlite3.Error:
        log.exception("Health check database error")
        body["database"]["message"] = "Database error (details in server log)."

    db = body["database"]
    if not db.get("initialized") or db.get("pending_migrations"):
        body["status"] = "unavailable"
        if db.get("pending_migrations"):
            db["message"] = "Pending migrations. Run: python database/init_db.py"
        return jsonify(body), 503
    return jsonify(body), 200
