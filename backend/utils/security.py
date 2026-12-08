"""Session user loading, CSRF protection, role decorators and security headers.

Authorization is enforced here on the server; the UI hiding controls is only a
convenience.
"""
from __future__ import annotations

import hmac
import logging
import secrets
import sqlite3
from functools import wraps
from typing import Callable

from flask import Flask, g, request, session

from backend.database.db import DatabaseNotInitialized, get_db, transaction
from backend.models import users
from backend.services.audit_service import log_event
from backend.utils.errors import error_response

log = logging.getLogger(__name__)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "X-CSRF-Token"


# ---------------------------------------------------------------- session helpers
def csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def start_session(user: sqlite3.Row, nonce: str) -> None:
    """Replace any existing session (prevents fixation) and issue a fresh CSRF token."""
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    session["nonce"] = nonce
    session["csrf_token"] = secrets.token_urlsafe(32)


def end_session() -> None:
    session.clear()


def _load_current_user() -> None:
    g.user = None
    user_id = session.get("user_id")
    if user_id is None:
        return
    try:
        row = users.get_by_id(get_db(), user_id)
    except DatabaseNotInitialized:
        return
    # Invalid if the user was removed/deactivated, the role changed, or sessions were revoked.
    if (row is None or not row["is_active"] or row["role"] != session.get("role")
            or not row["session_nonce"] or not hmac.compare_digest(row["session_nonce"], session.get("nonce", ""))):
        session.clear()
        return
    g.user = row


PASSWORD_CHANGE_ALLOWED = {"/api/auth/me", "/api/auth/logout", "/api/auth/change-password", "/api/health"}


def _password_change_gate():
    """A user whose password was set by an admin must change it before using the API."""
    user = g.get("user")
    if (user is not None and user["must_change_password"] and request.path.startswith("/api/")
            and request.path not in PASSWORD_CHANGE_ALLOWED):
        return error_response(403, "password_change_required", "Please change your password to continue.")
    return None


def _check_csrf():
    if request.method not in UNSAFE_METHODS or not request.path.startswith("/api/"):
        return None
    expected = session.get("csrf_token")
    sent = request.headers.get(CSRF_HEADER, "")
    if not expected or not sent or not hmac.compare_digest(expected, sent):
        return error_response(403, "csrf_failed",
                              "Security token missing or invalid. Reload the page and try again.")
    return None


def _security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
    )
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def init_security(app: Flask) -> None:
    app.config.setdefault("SESSION_COOKIE_NAME", "dle_session")
    app.before_request(_load_current_user)
    app.before_request(_check_csrf)
    app.before_request(_password_change_gate)
    app.after_request(_security_headers)


# ---------------------------------------------------------------- decorators
def _deny(status: int, code: str, message: str):
    return error_response(status, code, message)


def login_required(view: Callable) -> Callable:
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.get("user") is None:
            return _deny(401, "authentication_required", "Please sign in.")
        return view(*args, **kwargs)
    wrapper._auth_required = True  # used by the route-coverage test
    return wrapper


def role_required(*roles: str) -> Callable:
    unknown = set(roles) - {"student", "faculty", "admin"}
    if not roles or unknown:
        raise ValueError(f"role_required needs valid roles, got {roles}")

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = g.get("user")
            if user is None:
                return _deny(401, "authentication_required", "Please sign in.")
            if user["role"] not in roles:
                try:
                    conn = get_db()
                    with transaction(conn):
                        log_event(conn, "authorization_denied", user_id=user["id"],
                                  details={"path": request.path, "method": request.method,
                                           "required_roles": list(roles)})
                except sqlite3.Error:
                    log.exception("Could not record authorization_denied")
                return _deny(403, "forbidden", "You do not have permission to do this.")
            return view(*args, **kwargs)
        wrapper._auth_required = True
        wrapper._roles = roles
        return wrapper
    return decorator


def public(view: Callable) -> Callable:
    """Marks an /api view as intentionally reachable without signing in."""
    view._public = True
    return view
