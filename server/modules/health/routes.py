"""Health module route bindings."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.routing import RouteSpec, route

from .service import get_health, get_ready


def _handle_health(
    service: Any, db: sqlite3.Connection, user: Any, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return get_health(service.app)


def _handle_ready(
    service: Any, db: sqlite3.Connection, user: Any, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return get_ready(db, production=service.app.production)


ROUTES: tuple[RouteSpec, ...] = (
    route("GET", r"/api/health", _handle_health, auth_required=False),
    route("GET", r"/api/ready", _handle_ready, auth_required=False),
)
