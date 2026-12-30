"""Authentication, registration, and session lifecycle domain service."""

from __future__ import annotations

import hmac
import secrets
import sqlite3
import time
import uuid
from typing import Any

from server.common.constants import (
    LOGIN_LIMIT_EMAIL,
    LOGIN_LIMIT_IP,
    LOGIN_WINDOW,
    VALID_GENDERS,
    VALID_USER_TYPES,
)
from server.common.errors import APIError
from server.common.security import (
    password_hash,
    password_matches,
    public_user,
    token_hash,
)
from server.common.validation import email_value, one_of, text

from . import repository


def issue_session(service: Any, db: sqlite3.Connection, user_id: str) -> None:
    token = secrets.token_urlsafe(32)
    now = time.time()
    repository.prune_expired_sessions(db, now)
    old = service.incoming_token()
    if old:
        repository.delete_session_by_hash(db, token_hash(old))
    repository.insert_session(
        db, token_hash(token), user_id, now + service.app.session_ttl
    )
    service.session_cookie(token)


def authenticate_user(service: Any, db: sqlite3.Connection) -> sqlite3.Row:
    token = service.incoming_token()
    row = repository.find_active_session_user(db, token_hash(token), time.time())
    if not token or row is None:
        service.session_cookie("", clear=True)
        raise APIError(401, "Authentication required")
    service.check_approval(db, row["id"])
    return row


def register_user(
    service: Any, db: sqlite3.Connection, data: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    if service.app.production:
        raise APIError(403, "Public registration is disabled")
    fields: dict[str, Any] = {
        key: text(data, key, 200 if key == "fullName" else 50)
        for key in (
            "fullName",
            "studentId",
            "phone",
            "vehiclePlate",
            "userType",
            "gender",
        )
    }
    fields["email"] = email_value(data)
    password = text(data, "password", 1024, 8, strip=False)
    one_of(
        fields["userType"],
        VALID_USER_TYPES,
        "userType",
        "userType must be student or staff",
    )
    one_of(
        fields["gender"],
        VALID_GENDERS,
        "gender",
        "gender must be male or female",
    )
    fields["id"] = uuid.uuid4().hex
    hashed = password_hash(password)
    try:
        repository.insert_user(db, fields, hashed)
    except sqlite3.IntegrityError:
        raise APIError(409, "An account with this email already exists") from None
    service.create_session(db, fields["id"])
    return 201, {"user": public_user(fields)}


def login_user(
    service: Any, db: sqlite3.Connection, data: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    email = email_value(data)
    password = text(data, "password", 1024, strip=False)
    now = time.time()
    ip = (
        service.remote_addr
    )  # Canonical peer/client IP validated at the service boundary.
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    repository.prune_login_attempts(db, now - LOGIN_WINDOW)
    ip_count = repository.count_login_attempts_by_ip(db, ip)
    email_count = repository.count_login_attempts_by_email(db, email)
    if ip_count >= LOGIN_LIMIT_IP or email_count >= LOGIN_LIMIT_EMAIL:
        raise APIError(429, "Too many login attempts; try again in 15 minutes")
    attempt_id = uuid.uuid4().hex
    repository.insert_login_attempt(db, attempt_id, ip, email, now)
    db.commit()  # Failed attempts must survive the error response/rollback.
    row = repository.find_user_by_email(db, email)
    matched = password_matches(
        password, row["password_hash"] if row else service.app.dummy_password
    )
    if row is None or not matched:
        raise APIError(401, "Invalid email or password")
    # Keep scrypt outside the write lock, but serialize the credential/approval
    # recheck and session creation with administrative resets and revocations.
    db.execute("BEGIN IMMEDIATE")
    current = repository.find_user_by_id_and_email(db, row["id"], email)
    if current is None or not hmac.compare_digest(
        current["password_hash"], row["password_hash"]
    ):
        raise APIError(401, "Invalid email or password")
    service.check_approval(db, current["id"])
    repository.delete_login_attempt(db, attempt_id)
    service.create_session(db, current["id"])
    return 200, {"user": public_user(current)}


def logout_user(service: Any, db: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    repository.delete_session_by_hash(db, token_hash(service.incoming_token()))
    service.session_cookie("", clear=True)
    return 200, {"ok": True}
