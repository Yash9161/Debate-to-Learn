"""/api/media: introduction-video evidence for NPTEL / free courses (multimodal AI).

Reading (status, a course's media, frame previews): faculty and admin.
Changing (upload, YouTube details, find on NPTEL, analyse, delete): admin, like the rest of the course catalogue.
Students never call these routes; they see the result inside their recommendations.
"""
from __future__ import annotations

import importlib.util

from flask import Blueprint, current_app, g, jsonify, request, send_file

from backend.ai.embedder import get_embedder
from backend.ai.media_models import get_speech_model, get_vision_model
from backend.ai.multimodal import MODALITY_LABELS, VISUAL_LABELS
from backend.database.db import get_db
from backend.models import settings
from backend.services import media_service
from backend.services.errors import ServiceError
from backend.utils.http_fetch import USER_AGENT, PoliteFetcher, urllib_opener
from backend.utils.security import role_required
from backend.utils.validation import json_body, require_str

bp = Blueprint("media", __name__, url_prefix="/api/media")


def _fetcher(conn) -> PoliteFetcher:
    factory = current_app.config.get("MEDIA_FETCHER_FACTORY")
    if factory is not None:
        return factory()
    return PoliteFetcher(delay=max(1.0, float(settings.get(conn, "catalog.request_delay_seconds"))))


def _youtube_opener():
    opener = current_app.config.get("YOUTUBE_OPENER")
    return opener or (lambda url: urllib_opener(url, USER_AGENT, 20.0))


def _upload_root():
    return current_app.config["UPLOAD_DIR"]


@bp.get("/status")
@role_required("faculty", "admin")
def status():
    conn = get_db()
    return jsonify({
        "models": {"speech": get_speech_model(current_app).status(), "vision": get_vision_model(current_app).status(),
                   "text": get_embedder(current_app).status()},
        "video_reader": {"installed": importlib.util.find_spec("av") is not None, "package": "av (PyAV)"},
        "youtube_api_configured": bool(current_app.config.get("YOUTUBE_API_KEY")),
        "settings": {k: settings.get(conn, f"multimodal.{k}") for k in (
            "weight", "speech_share", "clip_floor", "clip_ceiling", "analyse_seconds", "frame_every_seconds",
            "trend_min_points", "trend_max_boost", "max_upload_mb")},
        "modalities": MODALITY_LABELS, "visual_labels": VISUAL_LABELS,
        **media_service.overview(conn)})


@bp.get("/courses/<int:course_id>")
@role_required("faculty", "admin")
def course_media(course_id: int):
    return jsonify({"items": media_service.list_for_course(get_db(), course_id)})


@bp.post("/courses/<int:course_id>/upload")
@role_required("admin")
def upload(course_id: int):
    conn = get_db()
    max_mb = int(settings.get(conn, "multimodal.max_upload_mb"))
    request.max_content_length = max_mb * 1024 * 1024 + 64 * 1024   # this route only; the app default stays small
    f = request.files.get("file")
    kind = (request.form.get("kind") or "").strip()
    if kind not in media_service.KINDS:
        raise ServiceError("validation", "Choose what the file is: video, audio, image or transcript.", 400, "kind")
    mid = media_service.create_upload(conn, course_id, kind, f.filename if f else None, f.read() if f else b"",
                                      user=g.user, upload_root=_upload_root())
    return jsonify({"id": mid, "item": media_service.item(conn, mid)}), 201


@bp.post("/courses/<int:course_id>/youtube")
@role_required("admin")
def youtube(course_id: int):
    conn = get_db()
    value = require_str(json_body(), "url", max_length=300)
    mid = media_service.add_youtube(conn, course_id, value, user=g.user,
                                    api_key=current_app.config.get("YOUTUBE_API_KEY") or "",
                                    opener=_youtube_opener(), upload_root=_upload_root())
    return jsonify({"id": mid, "item": media_service.item(conn, mid)}), 201


@bp.post("/courses/<int:course_id>/find-on-nptel")
@role_required("admin")
def find_on_nptel(course_id: int):
    conn = get_db()
    mid = media_service.find_on_nptel(conn, course_id, user=g.user, fetcher=_fetcher(conn),
                                      api_key=current_app.config.get("YOUTUBE_API_KEY") or "",
                                      opener=_youtube_opener(), upload_root=_upload_root())
    return jsonify({"id": mid, "item": media_service.item(conn, mid)}), 201


@bp.post("/<int:media_id>/analyse")
@role_required("admin")
def analyse(media_id: int):
    conn = get_db()
    out = media_service.analyse(conn, media_id, user=g.user, speech=get_speech_model(current_app),
                                vision=get_vision_model(current_app), text_embedder=get_embedder(current_app),
                                upload_root=_upload_root(), fetcher=_fetcher(conn))
    return jsonify({"item": out})


@bp.delete("/<int:media_id>")
@role_required("admin")
def delete(media_id: int):
    media_service.delete(get_db(), media_id, user=g.user, upload_root=_upload_root())
    return jsonify({"ok": True})


@bp.get("/frames/<int:frame_id>")
@role_required("faculty", "admin")
def frame(frame_id: int):
    path = media_service.frame_file(get_db(), frame_id, _upload_root())
    return send_file(path, mimetype="image/jpeg", max_age=3600)
