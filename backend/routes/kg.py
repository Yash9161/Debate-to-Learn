"""Academic Knowledge Graph API."""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from backend.database.db import get_db
from backend.services import kg_service
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, query_int

bp = Blueprint("kg", __name__, url_prefix="/api")


# ---------------------------------------------------------------- knowledge graph
def _key_arg(name: str) -> str:
    k = (request.args.get(name) or "").strip()
    if not k or ":" not in k or len(k) > 40:
        raise ValidationError(f"'{name}' must look like course:1.", name)
    return k


@bp.get("/kg/summary")
@role_required("faculty", "admin")
def kg_summary():
    return jsonify(kg_service.summary(get_db()))


@bp.get("/kg/node")
@role_required("faculty", "admin")
def kg_node():
    return jsonify(kg_service.node_detail(get_db(), _key_arg("key"), user=g.user))


@bp.get("/kg/graph")
@role_required("faculty", "admin")
def kg_graph():
    depth = query_int("depth", default=1, minimum=1, maximum=2)
    return jsonify(kg_service.subgraph(get_db(), _key_arg("focus"), depth, user=g.user))


@bp.get("/kg/search")
@role_required("faculty", "admin")
def kg_search():
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        raise ValidationError("Type at least 2 characters.", "q")
    return jsonify({"items": kg_service.search(get_db(), q[:100], user=g.user)})
