"""Data access repository for user profile updates."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping


def update_user_fields(
    db: sqlite3.Connection, user_id: str, changes: Mapping[str, str]
) -> None:
    db.execute(
        "UPDATE users SET "
        + ", ".join(key + " = ?" for key in changes)
        + " WHERE id = ?",
        (*changes.values(), user_id),
    )


def find_user_by_id(db: sqlite3.Connection, user_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return row
