"""GET /api/public/catalogue: aggregate counts of the course catalogue for the landing page (no sign-in needed).

Only totals are returned: no course titles, no people, nothing that identifies a user. Hidden courses are not counted.
"""
from __future__ import annotations

from flask import Blueprint, jsonify

from backend.database.db import get_db
from backend.services import catalog_service
from backend.utils.security import public

bp = Blueprint("public", __name__, url_prefix="/api/public")


@bp.get("/catalogue")
@public
def catalogue():
    return jsonify(catalog_service.public_summary(get_db()))
