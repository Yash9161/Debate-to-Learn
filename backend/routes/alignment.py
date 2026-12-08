"""/api/alignment, /api/config/thresholds, /api/evaluation/alignment, /api/system/model*."""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify

from backend.ai.embedder import EmbeddingUnavailable, get_embedder
from backend.database.db import get_db
from backend.services import alignment_service
from backend.utils.security import role_required
from backend.utils.validation import ValidationError, json_body, query_int

bp = Blueprint("alignment", __name__, url_prefix="/api")


@bp.get("/alignment/versions")
@role_required("faculty", "admin")
def versions():
    return jsonify({"items": alignment_service.approved_versions(get_db())})


@bp.get("/alignment")
@role_required("faculty", "admin")
def results():
    vid = query_int("version_id", default=0, minimum=0, maximum=10**9)
    if not vid:
        raise ValidationError("'version_id' is required.", "version_id")
    return jsonify(alignment_service.results(get_db(), vid, g.user["id"]))


@bp.post("/alignment/run")
@role_required("faculty", "admin")
def run():
    body = json_body()
    vid = body.get("version_id")
    if not isinstance(vid, int) and not (isinstance(vid, str) and vid.isdigit()):
        raise ValidationError("'version_id' must be a number.", "version_id")
    conn = get_db()
    run_id = alignment_service.run_alignment(conn, get_embedder(current_app), int(vid), user_id=g.user["id"])
    return jsonify({"run_id": run_id, **alignment_service.results(conn, int(vid), g.user["id"])}), 201


@bp.put("/alignment/labels")
@role_required("faculty")
def set_label():
    alignment_service.set_label(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"ok": True})


@bp.delete("/alignment/labels")
@role_required("faculty")
def delete_label():
    alignment_service.delete_label(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"ok": True})


@bp.get("/config/thresholds")
@role_required("faculty", "admin")
def thresholds():
    return jsonify({"items": alignment_service.list_thresholds(get_db())})


@bp.post("/config/thresholds")
@role_required("admin")
def thresholds_set():
    tid = alignment_service.set_thresholds(get_db(), json_body(), user_id=g.user["id"])
    return jsonify({"id": tid, "items": alignment_service.list_thresholds(get_db())}), 201


@bp.get("/evaluation/alignment")
@role_required("faculty", "admin")
def evaluation():
    tid = query_int("threshold_id", default=0, minimum=0, maximum=10**9) or None
    return jsonify(alignment_service.evaluate(get_db(), get_embedder(current_app), user_id=g.user["id"],
                                              threshold_id=tid))


@bp.get("/system/model-status")
@role_required("admin")
def model_status():
    return jsonify(get_embedder(current_app).status())


@bp.post("/system/model/load")
@role_required("admin")
def model_load():
    emb = get_embedder(current_app)
    try:
        if hasattr(emb, "load"):
            emb.load()
    except EmbeddingUnavailable:
        pass  # status carries the reason
    status = emb.status()
    return jsonify(status), (200 if status["state"] == "ready" else 503)
