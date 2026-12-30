"""Reservations module route bindings."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.routing import RouteSpec, route

from .service import create_reservation, list_reservations, modify_reservation


def _handle_list(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return list_reservations(db, user)


def _handle_create(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return create_reservation(service, db, user, data)


def _handle_extend(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return modify_reservation(service, db, user, match[1], "extend", data)


def _handle_transition(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return modify_reservation(service, db, user, match[1], match[2], data)


ROUTES: tuple[RouteSpec, ...] = (
    route("GET", r"/api/reservations", _handle_list, auth_required=True),
    route(
        "POST",
        r"/api/reservations",
        _handle_create,
        auth_required=True,
        idempotent=True,
    ),
    route(
        "POST",
        r"/api/reservations/([^/]+)/extend",
        _handle_extend,
        auth_required=True,
        idempotent=True,
    ),
    route(
        "POST",
        r"/api/reservations/([^/]+)/(cancel|end)",
        _handle_transition,
        auth_required=True,
    ),
)
