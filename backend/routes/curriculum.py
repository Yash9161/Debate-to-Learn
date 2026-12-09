"""Curriculum version comparison (read-only)."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from backend.database.db import get_db
from backend.services import curriculum_compare_service
from backend.services.fields import Field, clean
from backend.utils.security import role_required

bp = Blueprint("curriculum", __name__, url_prefix="/api")


@bp.get("/curriculum/compare")
@role_required("faculty", "admin")
def compare():
    v = clean({"a": Field("int", required=True, minimum=1, label="Version A"),
               "b": Field("int", required=True, minimum=1, label="Version B")},
              {k: request.args.get(k) for k in ("a", "b")})
    return jsonify(curriculum_compare_service.compare(get_db(), v["a"], v["b"]))
