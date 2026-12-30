"""Authentication module route bindings."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.routing import RouteSpec, route
from server.common.security import public_user

from .service import login_user, logout_user, register_user


def _handle_register(
    service: Any, db: sqlite3.Connection, user: Any, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return register_user(service, db, data)


def _handle_login(
    service: Any, db: sqlite3.Connection, user: Any, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return login_user(service, db, data)


def _handle_me(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return 200, {"user": public_user(user)}


def _handle_logout(
    service: Any, db: sqlite3.Connection, user: sqlite3.Row, data: dict[str, Any], match: Any
) -> tuple[int, dict[str, Any]]:
    return logout_user(service, db)


ROUTES: tuple[RouteSpec, ...] = (
    route("POST", r"/api/auth/register", _handle_register, auth_required=False),
    route("POST", r"/api/auth/login", _handle_login, auth_required=False),
    route("GET", r"/api/auth/me", _handle_me, auth_required=True),
    route("POST", r"/api/auth/logout", _handle_logout, auth_required=True),
)
