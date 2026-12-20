"""Flask application factory."""
from __future__ import annotations

import logging
import posixpath
from pathlib import Path

from flask import Flask, abort, g, redirect, send_from_directory

from backend.config import Config
from backend.database.db import close_db
from backend.routes.admin import bp as admin_bp
from backend.routes.alignment import bp as alignment_bp
from backend.routes.auth import ROLE_HOME, bp as auth_bp
from backend.routes.competency import bp as competency_bp
from backend.routes.dashboard import bp as dashboard_bp
from backend.routes.curriculum import bp as curriculum_bp
from backend.routes.evaluation import bp as evaluation_bp
from backend.routes.catalog import bp as catalog_bp
from backend.routes.explain import bp as explain_bp
from backend.routes.health import bp as health_bp
from backend.routes.kg import bp as kg_bp
from backend.routes.media import bp as media_bp
from backend.routes.course_match import bp as course_match_bp
from backend.routes.kb import bp as kb_bp
from backend.routes.nptel import bp as nptel_bp
from backend.routes.notifications import bp as notifications_bp
from backend.routes.people import bp as people_bp
from backend.routes.public import bp as public_bp
from backend.routes.prerequisites import bp as prerequisites_bp
from backend.routes.reference import bp as reference_bp
from backend.routes.self_service import bp as self_service_bp
from backend.routes.syllabus import bp as syllabus_bp
from backend.routes.v2_run import bp as v2_run_bp
from backend.utils.errors import register_error_handlers
from backend.utils.security import init_security

log = logging.getLogger(__name__)

ROLE_PAGE_DIRS = {"student", "faculty", "admin"}


# Old page -> the page that replaced it (bookmarks keep working).
RETIRED_PAGES = {"faculty/recommendations.html": "/faculty/run.html",
                 # admin pages folded away when the admin side was simplified (Yash, 2026-12-15); the APIs remain
                 "admin/course-matches.html": "/admin/courses.html#matching", "admin/nptel.html": "/admin/courses.html#matching",
                 "admin/catalog.html": "/admin/courses.html#matching", "admin/advanced.html": "/admin/index.html",
                 "admin/ai.html": "/admin/index.html", "admin/evaluation.html": "/admin/index.html",
                 "faculty/evaluation.html": "/faculty/index.html"}


def create_app(config: Config | None = None) -> Flask:
    config = config or Config()
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(config.as_flask_dict())

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app.teardown_appcontext(close_db)
    register_error_handlers(app)
    init_security(app)
    app.register_blueprint(health_bp)
    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(reference_bp)
    app.register_blueprint(people_bp)
    app.register_blueprint(self_service_bp)
    app.register_blueprint(syllabus_bp)
    app.register_blueprint(nptel_bp)
    app.register_blueprint(alignment_bp)
    app.register_blueprint(competency_bp)
    app.register_blueprint(prerequisites_bp)
    app.register_blueprint(kg_bp)
    app.register_blueprint(explain_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(curriculum_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(media_bp)
    app.register_blueprint(course_match_bp)
    app.register_blueprint(kb_bp)
    app.register_blueprint(v2_run_bp)
    app.register_blueprint(notifications_bp)

    frontend_dir = Path(app.config["FRONTEND_DIR"])

    @app.get("/")
    def index():
        return send_from_directory(frontend_dir, "index.html")

    @app.get("/<path:filename>")
    def frontend_files(filename: str):
        # Normalize before the role check: Windows paths are case-insensitive and
        # "./admin" or "x/../admin" must not bypass it.
        normalized = posixpath.normpath(filename).lower()
        if normalized.startswith(("api/", "..")) or normalized == "api":
            abort(404)
        if normalized in RETIRED_PAGES:                 # removed pages: old bookmarks land somewhere useful
            return redirect(RETIRED_PAGES[normalized])
        top = normalized.split("/", 1)[0]
        if top in ROLE_PAGE_DIRS:
            # Role pages are served only to that role (the API enforces this again for data).
            user = g.get("user")
            if user is None:
                return redirect("/login.html")
            if user["role"] != top:
                return redirect(ROLE_HOME[user["role"]])
        # send_from_directory rejects paths that escape frontend_dir.
        return send_from_directory(frontend_dir, filename)

    return app
