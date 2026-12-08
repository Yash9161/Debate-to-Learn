"""Flask application factory."""
from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask, abort, send_from_directory

from backend.config import Config
from backend.database.db import close_db
from backend.routes.health import bp as health_bp
from backend.utils.errors import register_error_handlers

log = logging.getLogger(__name__)


def create_app(config: Config | None = None) -> Flask:
    config = config or Config()
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(config.as_flask_dict())

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app.teardown_appcontext(close_db)
    register_error_handlers(app)
    app.register_blueprint(health_bp)

    frontend_dir = Path(app.config["FRONTEND_DIR"])

    @app.get("/")
    def index():
        return send_from_directory(frontend_dir, "index.html")

    @app.get("/<path:filename>")
    def frontend_files(filename: str):
        if filename.startswith("api/"):
            abort(404)
        # send_from_directory rejects paths that escape frontend_dir.
        return send_from_directory(frontend_dir, filename)

    return app
