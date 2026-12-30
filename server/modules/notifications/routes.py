"""Notifications module route bindings."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.routing import RouteSpec, route

from .service import list_notifications


def _handle_list_notifications(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return list_notifications(db, user)


ROUTES: tuple[RouteSpec, ...] = (
    route("GET", r"/api/notifications", _handle_list_notifications, auth_required=True),
)
