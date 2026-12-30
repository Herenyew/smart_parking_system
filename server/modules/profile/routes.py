"""Profile module route bindings."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.routing import RouteSpec, route

from .service import get_profile, update_profile


def _handle_get_profile(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return get_profile(user)


def _handle_update_profile(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return update_profile(db, user, data)


ROUTES: tuple[RouteSpec, ...] = (
    route("GET", r"/api/profile", _handle_get_profile, auth_required=True),
    route("PATCH", r"/api/profile", _handle_update_profile, auth_required=True),
)
