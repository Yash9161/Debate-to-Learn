"""/api/v2: Run, Publish, Rerun and Decline per-subject recommendations, and list them with filters; students accept
or ask for a change; only an admin changes an accepted course.

Access: admin for every course; faculty only for courses they are assigned to; students only their own published
recommendations (all checked in the service).
"""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request, send_file

from backend.ai.embedder import get_embedder
from backend.ai.media_models import get_vision_model
from backend.database.db import get_db
from backend.models import academic
from backend.services import access, cohort_service, path_service
from backend.services import v2_recommendation_service as svc
from backend.services.errors import ServiceError, not_found
from backend.utils.security import role_required
from backend.utils.validation import json_body, query_int

bp = Blueprint("v2_run", __name__, url_prefix="/api/v2")


@bp.post("/courses/<int:course_id>/run")
@role_required("faculty", "admin")
def run(course_id: int):
    out = svc.run(get_db(), course_id, json_body(), user=g.user, embedder=get_embedder(current_app),
                  vision=get_vision_model(current_app))
    return jsonify(out), 201


@bp.post("/courses/<int:course_id>/publish")
@role_required("faculty", "admin")
def publish(course_id: int):
    return jsonify(svc.publish(get_db(), course_id, json_body(), user=g.user))


@bp.post("/recommendations/<int:rec_id>/decline")
@role_required("faculty", "admin")
def decline(rec_id: int):
    return jsonify({"item": svc.decline(get_db(), rec_id, json_body(), user=g.user)})


@bp.get("/recommendations")
@role_required("faculty", "admin")
def listing():
    a = request.args
    return jsonify(svc.list_recommendations(
        get_db(), user=g.user, course_id=query_int("course_id", default=0, minimum=1, maximum=10**9) or None,
        faculty=a.get("faculty"), student=a.get("student"), usn=a.get("usn"), status=a.get("status") or None,
        history=a.get("history") in ("1", "true"), requests=a.get("requests") in ("1", "true")))


@bp.get("/recommendations/<int:rec_id>/events")
@role_required("faculty", "admin")
def events(rec_id: int):
    return jsonify({"items": svc.events(get_db(), rec_id, user=g.user)})


@bp.get("/recommendations/<int:rec_id>/detail")
@role_required("student", "faculty", "admin")
def detail(rec_id: int):
    return jsonify(svc.detail(get_db(), rec_id, user=g.user))


@bp.get("/recommendations/<int:rec_id>/image")
@role_required("student", "faculty", "admin")
def detail_image(rec_id: int):
    return send_file(svc.detail_image(get_db(), rec_id, user=g.user, upload_root=current_app.config["UPLOAD_DIR"]), max_age=0)


@bp.post("/recommendations/<int:rec_id>/admin-change")
@role_required("admin")
def admin_change(rec_id: int):
    return jsonify({"item": svc.admin_change(get_db(), rec_id, json_body(), user=g.user)}), 201


# ---------------------------------------------------------------- the student's own recommendations
@bp.get("/student/me/recommendations")
@role_required("student")
def student_list():
    return jsonify(svc.student_list(get_db(), user=g.user))


@bp.post("/student/me/recommendations/<int:rec_id>/accept")
@role_required("student")
def student_accept(rec_id: int):
    return jsonify({"item": svc.accept(get_db(), rec_id, user=g.user)})


@bp.post("/student/me/recommendations/<int:rec_id>/request-change")
@role_required("student")
def student_request_change(rec_id: int):
    return jsonify({"item": svc.request_change(get_db(), rec_id, json_body(), user=g.user)})


# ---------------------------------------------------------------- why this course
@bp.get("/recommendations/<int:rec_id>/why")
@role_required("student", "faculty", "admin")
def why(rec_id: int):
    return jsonify(svc.why(get_db(), rec_id, user=g.user))


# ---------------------------------------------------------------- learning path (worked out live from v2 courses)
@bp.get("/student/me/path")
@role_required("student")
def my_path():
    conn = get_db()
    sid = academic.student_id_for_user(conn, g.user["id"])
    if sid is None:
        raise not_found("Student profile (ask an admin to create it)")
    return jsonify(path_service.for_student(conn, sid))


@bp.get("/students/<int:student_id>/path")
@role_required("faculty", "admin")
def student_path(student_id: int):
    conn = get_db()
    access.require_student(conn, g.user, student_id)
    return jsonify(path_service.for_student(conn, student_id))


# ---------------------------------------------------------------- one student by USN, or a whole class
@bp.get("/students/lookup")
@role_required("faculty", "admin")
def student_lookup():
    return jsonify(cohort_service.lookup(get_db(), user=g.user, usn=request.args.get("usn")))


@bp.get("/cohort/options")
@role_required("faculty", "admin")
def cohort_options():
    return jsonify(cohort_service.options(get_db(), user=g.user))


@bp.get("/cohort/students")
@role_required("faculty", "admin")
def cohort_students():
    a = request.args
    return jsonify(cohort_service.students(get_db(), user=g.user, year=a.get("year"), semester=a.get("semester"),
                                           branch=a.get("branch")))


@bp.post("/cohort/run")
@role_required("faculty", "admin")
def cohort_run():
    out = cohort_service.run(get_db(), json_body(), user=g.user, embedder=get_embedder(current_app),
                             vision=get_vision_model(current_app))
    return jsonify(out), 201


@bp.get("/cohort/results")
@role_required("faculty", "admin")
def cohort_results():
    raw = request.args.get("student_ids", "")
    try:
        ids = [int(x) for x in raw.split(",") if x.strip()][:1000]
    except ValueError:
        raise ServiceError("validation", "student_ids must be a comma-separated list of ids.", 400, "student_ids") from None
    course_id = query_int("course_id", default=0, minimum=0, maximum=10**9) or None
    return jsonify(cohort_service.results(get_db(), user=g.user, student_ids=ids, course_id=course_id))


@bp.post("/cohort/publish")
@role_required("faculty", "admin")
def cohort_publish():
    return jsonify(cohort_service.publish(get_db(), json_body(), user=g.user))
