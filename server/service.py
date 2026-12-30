"""Transport-independent API coordinator dispatching via declarative module routes."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Any

from server.common.constants import COOKIE_NAME, LOGIN_WINDOW, MAX_BODY, USER_FIELDS
from server.common.db import connect, guard_inventory, transaction
from server.common.errors import APIError
from server.common.idempotency import execute_idempotent
from server.common.routing import RouteSpec
from server.common.security import (
    build_session_cookie,
    check_approval,
    check_rate_limit,
    client_ip,
    extract_session_token,
    password_hash,
    password_matches,
)
from server.common.validation import strict_json
from server.modules import auth, health, lots, notifications, profile, reservations
from server.modules.auth import authenticate_user, issue_session
from server.modules.health import get_config, get_health

__all__ = [
    "ALL_ROUTES",
    "APIError",
    "APIService",
    "COOKIE_NAME",
    "LOGIN_WINDOW",
    "MAX_BODY",
    "USER_FIELDS",
    "password_hash",
    "password_matches",
    "strict_json",
]

ALL_ROUTES: tuple[RouteSpec, ...] = (
    *health.ROUTES,
    *auth.ROUTES,
    *lots.ROUTES,
    *reservations.ROUTES,
    *profile.ROUTES,
    *notifications.ROUTES,
)


class APIService:
    """Business API shared by WSGI and the development-only HTTP transport."""

    def __init__(
        self,
        app: Any,
        method: str,
        path: str,
        query: dict[str, list[str]],
        headers: Any,
        remote_addr: Any,
    ) -> None:
        self.app = app
        self.command = method
        self.path_only = path
        self.query = query
        self.headers = headers
        self.remote_addr = client_ip(
            remote_addr, headers, getattr(app, "trusted_proxy_cidrs", ())
        )
        self.out_cookie: str | None = None

    def execute(self, data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if (self.command, self.path_only) == ("GET", "/api/config"):
            return get_config(self.app)
        # Liveness does not depend on SQLite being available.
        if self.command == "GET" and self.path_only in ("/api/health", "/health"):
            return get_health(self.app)
        self.rate_limit()
        with closing(connect(self.app.db_path)) as db:
            with transaction(db):
                if self.command in ("POST", "PATCH"):
                    self.guard_inventory(db)
                return self.dispatch(db, data)

    def guard_inventory(self, db: sqlite3.Connection) -> None:
        guard_inventory(db, production=self.app.production)

    def rate_limit(self) -> None:
        check_rate_limit(
            connect,
            self.app.db_path,
            method=self.command,
            path_only=self.path_only,
            remote_addr=self.remote_addr,
        )

    def idempotent(
        self,
        db: sqlite3.Connection,
        user: sqlite3.Row,
        data: dict[str, Any],
        operation: Any,
    ) -> tuple[int, dict[str, Any]]:
        return execute_idempotent(self, db, user, data, operation)

    def session_cookie(self, token: str, clear: bool = False) -> None:
        self.out_cookie = build_session_cookie(
            token,
            session_ttl=self.app.session_ttl,
            secure_cookie=self.app.secure_cookie,
            clear=clear,
        )

    def incoming_token(self) -> str:
        return extract_session_token(self.headers)

    def create_session(self, db: sqlite3.Connection, user_id: str) -> None:
        issue_session(self, db, user_id)

    def require_user(self, db: sqlite3.Connection) -> sqlite3.Row:
        return authenticate_user(self, db)

    def check_approval(self, db: sqlite3.Connection, user_id: str) -> None:
        check_approval(db, user_id, production=self.app.production)

    def dispatch(
        self, db: sqlite3.Connection, data: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        method, path = self.command, self.path_only
        matched = [
            (spec, m)
            for spec in ALL_ROUTES
            if (m := spec.pattern.fullmatch(path)) is not None
        ]
        if not matched:
            raise APIError(404, "Route not found")

        is_private = any(spec.auth_required for spec, _ in matched)
        target = next(
            ((spec, m) for spec, m in matched if spec.method == method), None
        )

        if not is_private:
            if target is None:
                raise APIError(404, "Route not found")
            spec, m = target
            return spec.handler(self, db, None, data, m)

        user = self.require_user(db)
        if target is None:
            raise APIError(405, "Method not allowed")
        spec, m = target
        if spec.idempotent:
            return self.idempotent(
                db, user, data, lambda: spec.handler(self, db, user, data, m)
            )
        return spec.handler(self, db, user, data, m)
