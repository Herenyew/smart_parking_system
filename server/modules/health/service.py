"""Health, readiness, and runtime configuration domain service."""

from __future__ import annotations

import sqlite3
from typing import Any

from server.common.db import check_ready
from server.common.errors import APIError


def get_config(app: Any) -> tuple[int, dict[str, Any]]:
    return 200, {
        "environment": "production" if app.production else "development",
        "inventoryMode": app.inventory_mode,
        "registrationEnabled": not app.production,
        "paymentsEnabled": False,
    }


def get_health(app: Any) -> tuple[int, dict[str, Any]]:
    return 200, {
        "ok": True,
        "inventory": getattr(
            app,
            "inventory_mode",
            "operator" if app.production else "simulated",
        ),
    }


def get_ready(db: sqlite3.Connection, *, production: bool) -> tuple[int, dict[str, Any]]:
    try:
        check_ready(db, production=production)
    except (ValueError, sqlite3.DatabaseError):
        raise APIError(503, "Database temporarily unavailable") from None
    return 200, {"ok": True}
