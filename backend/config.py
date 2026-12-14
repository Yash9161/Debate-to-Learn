"""Application configuration.

All paths are relative to the project root and resolved at runtime, so the
project folder can be copied to another Windows PC unchanged. Secrets come
only from the environment / .env file.
"""
from __future__ import annotations

import logging
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

log = logging.getLogger(__name__)


def resolve_path(value: str | os.PathLike) -> Path:
    """Resolve a configured path relative to the project root (absolute paths pass through)."""
    p = Path(value)
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        log.warning("Invalid integer for %s=%r; using default %s", name, raw, default)
        return default


class Config:
    """Settings loaded from the environment. Instantiate after .env is loaded."""

    def __init__(self, **overrides):
        secret = os.environ.get("SECRET_KEY", "").strip()
        self.SECRET_KEY_IS_EPHEMERAL = not secret
        if not secret:
            # No hardcoded fallback: generate a per-process key. Sessions will not
            # survive a restart until SECRET_KEY is set in .env.
            secret = secrets.token_hex(32)
            log.warning("SECRET_KEY is not set in .env; using a temporary random key.")
        self.SECRET_KEY = secret

        self.DATABASE_PATH = resolve_path(os.environ.get("DATABASE_PATH", "database/deeplearnedu.db"))
        self.UPLOAD_DIR = resolve_path(os.environ.get("UPLOAD_DIR", "uploads"))
        self.MODEL_DIR = resolve_path(os.environ.get("MODEL_DIR", "models/all-MiniLM-L6-v2"))
        self.ALLOW_MODEL_DOWNLOAD = _bool("ALLOW_MODEL_DOWNLOAD", True)
        self.MAX_CONTENT_LENGTH = _int("MAX_UPLOAD_MB", 10) * 1024 * 1024
        self.DEBUG = _bool("FLASK_DEBUG", False)
        self.HOST = os.environ.get("HOST", "127.0.0.1")
        self.PORT = _int("PORT", 5000)
        # Optional label shown on every page, for a demo database (e.g. "Demo data: the student and marks are fictional"). Empty = off.
        # Optional free YouTube Data API v3 key: only for a linked video's title, description and thumbnail.
        self.YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
        self.DEMO_NOTICE = os.environ.get("DEMO_NOTICE", "").strip()[:200]

        self.SESSION_COOKIE_HTTPONLY = True
        self.SESSION_COOKIE_SAMESITE = "Lax"
        self.SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)
        self.SESSION_COOKIE_NAME = "dle_session"
        # Refreshed on every request, so this acts as an idle timeout.
        self.PERMANENT_SESSION_LIFETIME = timedelta(minutes=_int("SESSION_LIFETIME_MINUTES", 120))

        self.FRONTEND_DIR = PROJECT_ROOT / "frontend"
        self.TESTING = False

        for key, value in overrides.items():
            setattr(self, key, value)

    def as_flask_dict(self) -> dict:
        return {k: v for k, v in vars(self).items() if k.isupper()}
