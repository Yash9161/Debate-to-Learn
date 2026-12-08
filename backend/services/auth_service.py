"""Authentication use cases: login, logout, password change, account creation."""
from __future__ import annotations

import secrets
import sqlite3
from dataclasses import dataclass
from functools import lru_cache

from werkzeug.security import check_password_hash, generate_password_hash

from backend.database.db import transaction
from backend.models import login_attempts, settings, users
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError

ROLES = ("student", "faculty", "admin")
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
USERNAME_MAX_LENGTH = 64


class AuthError(ServiceError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(code, message, status)


@dataclass
class LoginResult:
    user: sqlite3.Row
    session_nonce: str


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    # Used for unknown usernames so the response time does not reveal which usernames exist.
    return generate_password_hash(secrets.token_hex(16))


def validate_new_password(password: str, username: str) -> None:
    if not isinstance(password, str) or not password.strip():
        raise AuthError("weak_password", "Password is required.")
    if len(password) < PASSWORD_MIN_LENGTH:
        raise AuthError("weak_password", f"Password must be at least {PASSWORD_MIN_LENGTH} characters.")
    if len(password) > PASSWORD_MAX_LENGTH:
        raise AuthError("weak_password", f"Password must be at most {PASSWORD_MAX_LENGTH} characters.")
    if username and username.lower() in password.lower():
        raise AuthError("weak_password", "Password must not contain the username.")


def login(conn: sqlite3.Connection, username: str, password: str, ip: str | None) -> LoginResult:
    """Verify credentials with rate limiting. Raises AuthError with a generic message on failure."""
    username = (username or "").strip()
    if not username or not password or len(username) > USERNAME_MAX_LENGTH or len(password) > PASSWORD_MAX_LENGTH:
        raise AuthError("invalid_credentials", "Invalid username or password.", 401)

    window = int(settings.get(conn, "auth.login_window_minutes"))
    max_user = int(settings.get(conn, "auth.login_max_failures"))
    max_ip = int(settings.get(conn, "auth.ip_max_failures"))

    # Failure records must be committed, so errors are raised only after the transaction ends.
    failure: AuthError | None = None
    with transaction(conn):
        if (login_attempts.recent_failures_for_user(conn, username, window) >= max_user
                or login_attempts.recent_failures_for_ip(conn, ip, window) >= max_ip):
            log_event(conn, "login_blocked", details={"username": username}, ip=ip)
            failure = AuthError("too_many_attempts",
                                f"Too many failed sign-in attempts. Try again in {window} minutes.", 429)
        else:
            row = users.get_auth_row(conn, username)
            stored_hash = row["password_hash"] if row is not None and row["password_hash"] else None
            password_ok = check_password_hash(stored_hash or _dummy_hash(), password)
            if row is None or stored_hash is None or not password_ok or not row["is_active"]:
                login_attempts.record(conn, username, ip, success=False)
                reason = ("unknown_user" if row is None else "no_password" if stored_hash is None
                          else "inactive" if password_ok else "bad_password")
                log_event(conn, "login_failed", user_id=row["id"] if row is not None else None,
                          details={"username": username, "reason": reason}, ip=ip)
                failure = AuthError("invalid_credentials", "Invalid username or password.", 401)
    if failure is not None:
        raise failure

    with transaction(conn):
        login_attempts.record(conn, username, ip, success=True)
        nonce = row["session_nonce"]
        if not nonce:
            nonce = secrets.token_urlsafe(24)
            users.set_session_nonce(conn, row["id"], nonce)
        users.touch_last_login(conn, row["id"])
        log_event(conn, "login_success", user_id=row["id"], ip=ip)
    return LoginResult(user=users.get_by_id(conn, row["id"]), session_nonce=nonce)


def revoke_sessions(conn: sqlite3.Connection, user_id: int) -> str:
    """Rotate the user's session nonce, invalidating every existing session cookie."""
    nonce = secrets.token_urlsafe(24)
    users.set_session_nonce(conn, user_id, nonce)
    return nonce


def logout(conn: sqlite3.Connection, user_id: int) -> None:
    with transaction(conn):
        revoke_sessions(conn, user_id)
        log_event(conn, "logout", user_id=user_id)


def change_password(conn: sqlite3.Connection, user_id: int, current_password: str, new_password: str) -> str:
    """Returns the new session nonce (other sessions are signed out)."""
    user = users.get_by_id(conn, user_id)
    if user is None:
        raise AuthError("not_found", "User not found.", 404)
    stored = users.get_password_hash(conn, user_id)
    if not stored or not isinstance(current_password, str) or not check_password_hash(stored, current_password):
        with transaction(conn):
            log_event(conn, "password_change_failed", user_id=user_id, details={"reason": "wrong_current_password"})
        raise AuthError("wrong_password", "Current password is incorrect.", 400)
    validate_new_password(new_password, user["username"])
    if check_password_hash(stored, new_password):
        raise AuthError("weak_password", "New password must differ from the current password.")
    with transaction(conn):
        users.set_password_hash(conn, user_id, generate_password_hash(new_password), must_change=False)
        nonce = revoke_sessions(conn, user_id)
        log_event(conn, "password_changed", user_id=user_id)
    return nonce


def generate_temporary_password() -> str:
    return secrets.token_urlsafe(9)  # 12 characters, ~72 bits


def validate_username(username: str) -> str:
    username = (username or "").strip()
    if not 3 <= len(username) <= USERNAME_MAX_LENGTH or not all(c.isalnum() or c in "._-" for c in username):
        raise AuthError("invalid_username",
                        "Username must be 3-64 characters: letters, digits, dot, underscore or hyphen.")
    return username


def create_user(conn: sqlite3.Connection, *, username: str, password: str | None, role: str, full_name: str,
                email: str | None = None, created_by: int | None = None,
                must_change_password: bool = False) -> int:
    """Create an account. password=None creates an account that cannot sign in
    until an admin sets a password."""
    username = validate_username(username)
    full_name = (full_name or "").strip()
    if role not in ROLES:
        raise AuthError("invalid_role", f"Role must be one of: {', '.join(ROLES)}.")
    if not full_name:
        raise AuthError("invalid_name", "Full name is required.")
    if len(full_name) > 200:
        raise AuthError("invalid_name", "Full name must be at most 200 characters.")
    if password is not None:
        validate_new_password(password, username)
    with transaction(conn):
        if users.exists(conn, username):
            raise AuthError("username_taken", f"The username '{username}' is already in use.", 409)
        user_id = users.insert(conn, username=username,
                               password_hash=generate_password_hash(password) if password is not None else None,
                               role=role, full_name=full_name, email=email,
                               must_change_password=must_change_password and password is not None)
        log_event(conn, "user_created", user_id=created_by, entity_type="user", entity_id=user_id,
                  details={"username": username, "role": role})
    return user_id


def admin_set_password(conn: sqlite3.Connection, user_id: int, password: str | None, *, admin_id: int) -> str | None:
    """Set (or generate) a password for another user. The user must change it at next sign-in,
    and all of their sessions end. Returns the generated password, if one was generated."""
    user = users.get_by_id(conn, user_id)
    if user is None:
        raise AuthError("not_found", "User not found.", 404)
    if user_id == admin_id:
        raise AuthError("use_change_password", "Use 'Change password' to change your own password.")
    generated = None
    if password is None:
        password = generated = generate_temporary_password()
    validate_new_password(password, user["username"])
    with transaction(conn):
        users.set_password_hash(conn, user_id, generate_password_hash(password), must_change=True)
        revoke_sessions(conn, user_id)
        log_event(conn, "password_reset_by_admin", user_id=admin_id, entity_type="user", entity_id=user_id,
                  details={"username": user["username"], "generated": generated is not None})
    return generated
