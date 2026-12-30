"""User profile domain service."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.constants import PROFILE_UPDATABLE_FIELDS
from server.common.errors import APIError
from server.common.security import public_user
from server.common.validation import text

from . import repository


def get_profile(user: sqlite3.Row) -> tuple[int, dict[str, Any]]:
    return 200, {"user": public_user(user)}


def update_profile(
    db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    if not data or set(data) - PROFILE_UPDATABLE_FIELDS:
        raise APIError(
            400, "Only fullName, phone and vehiclePlate may be updated"
        )
    changes = {
        key: text(data, key, 200 if key == "fullName" else 50) for key in data
    }
    repository.update_user_fields(db, user["id"], changes)
    updated = repository.find_user_by_id(db, user["id"])
    return 200, {"user": public_user(updated)}
