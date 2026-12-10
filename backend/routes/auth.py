"""/api/auth: sign in, sign out, current user, change password."""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from backend.database.db import get_db
from backend.services import auth_service
from backend.services.auth_service import AuthError
from backend.utils.errors import error_response
from backend.utils.security import csrf_token, end_session, login_required, public, start_session
from backend.utils.validation import ValidationError, json_body, require_str

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

ROLE_HOME = {"student": "/student/index.html", "faculty": "/faculty/index.html", "admin": "/admin/index.html"}


def _user_json(row) -> dict:
    return {
        "id": row["id"], "username": row["username"], "full_name": row["full_name"],
        "role": row["role"], "last_login_at": row["last_login_at"],
        "must_change_password": bool(row["must_change_password"]),
        "home": ROLE_HOME[row["role"]],
    }


@bp.get("/me")
@public
def me():
    """Current user (if any) and the CSRF token needed for state-changing requests."""
    user = g.get("user")
    return jsonify({
        "authenticated": user is not None,
        "user": _user_json(user) if user is not None else None,
        "csrf_token": csrf_token(),
        "demo_notice": current_app.config.get("DEMO_NOTICE") or None,
    })


@bp.post("/login")
@public
def login():
    try:
        data = json_body()
        username = require_str(data, "username", max_length=auth_service.USERNAME_MAX_LENGTH)
        password = require_str(data, "password", max_length=auth_service.PASSWORD_MAX_LENGTH, strip=False)
    except ValidationError:
        return error_response(400, "invalid_request", "Username and password are required.")
    try:
        result = auth_service.login(get_db(), username, password, request.remote_addr)
    except AuthError as exc:
        return error_response(exc.status, exc.code, exc.message)
    start_session(result.user, result.session_nonce)
    return jsonify({"user": _user_json(result.user), "csrf_token": csrf_token()})


@bp.post("/logout")
@login_required
def logout():
    auth_service.logout(get_db(), g.user["id"])
    end_session()
    return jsonify({"ok": True, "csrf_token": csrf_token()})


@bp.post("/change-password")
@login_required
def change_password():
    try:
        data = json_body()
        current = require_str(data, "current_password", max_length=auth_service.PASSWORD_MAX_LENGTH, strip=False)
        new = require_str(data, "new_password", max_length=auth_service.PASSWORD_MAX_LENGTH, strip=False)
    except ValidationError as exc:
        return error_response(400, "invalid_request", exc.message)
    try:
        nonce = auth_service.change_password(get_db(), g.user["id"], current, new)
    except AuthError as exc:
        return error_response(exc.status, exc.code, exc.message)
    start_session(g.user, nonce)  # keep this session; all others are signed out
    return jsonify({"ok": True, "csrf_token": csrf_token()})
