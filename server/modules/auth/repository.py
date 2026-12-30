"""Data access repository for users, sessions, and login rate-limit attempts."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from server.common.constants import USER_FIELDS


def insert_user(
    db: sqlite3.Connection, fields: Mapping[str, Any], hashed_password: str
) -> None:
    db.execute(
        "INSERT INTO users ("
        + ",".join(USER_FIELDS)
        + ",password_hash) VALUES (?,?,?,?,?,?,?,?,?)",
        (*[fields[k] for k in USER_FIELDS], hashed_password),
    )


def find_user_by_email(db: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def find_user_by_id_and_email(
    db: sqlite3.Connection, user_id: str, email: str
) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM users WHERE id = ? AND email = ?", (user_id, email)
    ).fetchone()


def prune_login_attempts(db: sqlite3.Connection, cutoff: float) -> None:
    db.execute("DELETE FROM login_attempts WHERE attempted_at <= ?", (cutoff,))


def count_login_attempts_by_ip(db: sqlite3.Connection, ip: str) -> int:
    return int(
        db.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE ip = ?", (ip,)
        ).fetchone()[0]
    )


def count_login_attempts_by_email(db: sqlite3.Connection, email: str) -> int:
    return int(
        db.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE email = ?", (email,)
        ).fetchone()[0]
    )


def insert_login_attempt(
    db: sqlite3.Connection, attempt_id: str, ip: str, email: str, now: float
) -> None:
    db.execute(
        "INSERT INTO login_attempts VALUES (?, ?, ?, ?)",
        (attempt_id, ip, email, now),
    )


def delete_login_attempt(db: sqlite3.Connection, attempt_id: str) -> None:
    db.execute("DELETE FROM login_attempts WHERE id = ?", (attempt_id,))


def prune_expired_sessions(db: sqlite3.Connection, now: float) -> None:
    db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))


def delete_session_by_hash(db: sqlite3.Connection, hashed_token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (hashed_token,))


def insert_session(
    db: sqlite3.Connection, hashed_token: str, user_id: str, expires_at: float
) -> None:
    db.execute(
        "INSERT INTO sessions VALUES (?, ?, ?)",
        (hashed_token, user_id, expires_at),
    )


def find_active_session_user(
    db: sqlite3.Connection, hashed_token: str, now: float
) -> sqlite3.Row | None:
    return db.execute(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ? AND s.expires_at > ?""",
        (hashed_token, now),
    ).fetchone()
