"""Lots module route bindings."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.routing import RouteSpec, route

from .service import list_lot_spots, list_lots


def _handle_list_lots(
    service: Any, db: sqlite3.Connection, user: Any, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return list_lots(db)


def _handle_list_lot_spots(
    service: Any, db: sqlite3.Connection, user: Any, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return list_lot_spots(db, match[1], service.query)


ROUTES: tuple[RouteSpec, ...] = (
    route("GET", r"/api/lots", _handle_list_lots, auth_required=False),
    route("GET", r"/api/lots/(\d+)/spots", _handle_list_lot_spots, auth_required=False),
)
