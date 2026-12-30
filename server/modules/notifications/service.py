"""Notifications domain service."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from server.common.validation import iso
from server.modules.reservations import booking_status, list_by_user_recent_updates


def list_notifications(
    db: sqlite3.Connection, user: sqlite3.Row
) -> tuple[int, dict[str, Any]]:
    rows = list_by_user_recent_updates(db, user["id"])
    notifications: list[dict[str, Any]] = []
    now = time.time()
    for row in rows:
        status = booking_status(row, now)
        notifications.append(
            {
                "id": "reservation-" + row["id"],
                "title": "Reservation " + status,
                "message": f"{row['lotName']} · {row['spot_id']} · {iso(row['start_time'])} · {status}",
                "read": False,
                "createdAt": iso(row["created_at"]),
            }
        )
    return 200, {"notifications": notifications}
