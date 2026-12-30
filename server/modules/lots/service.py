"""Parking lots and spot availability domain service."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Mapping, Sequence
from typing import Any

from server.common.constants import MAX_INT32, VALID_DURATION_STRINGS
from server.common.errors import APIError
from server.common.validation import iso_timestamp

from . import repository

LOT_PUBLIC_KEYS: tuple[str, ...] = (
    "id",
    "name",
    "distance",
    "lat",
    "lng",
    "category",
    "zoneType",
)


def list_lots(db: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    now = time.time()
    lots: list[dict[str, Any]] = []
    for row in repository.fetch_all_lots(db):
        lot: dict[str, Any] = {key: row[key] for key in LOT_PUBLIC_KEYS}
        total = repository.count_spots(db, row["id"])
        occupied = repository.count_occupied_spots(db, row["id"], now)
        lot.update(
            total=total,
            hourlyRate=row["hourly_rate"],
            available=total - occupied,
        )
        lots.append(lot)
    return 200, {"lots": lots}


def list_lot_spots(
    db: sqlite3.Connection,
    lot_id_raw: str,
    query: Mapping[str, Sequence[str]],
) -> tuple[int, dict[str, Any]]:
    if len(lot_id_raw) > 10 or int(lot_id_raw) > MAX_INT32:
        raise APIError(404, "Lot not found")
    lot_id = int(lot_id_raw)
    if not repository.lot_exists(db, lot_id):
        raise APIError(404, "Lot not found")
    if set(query) != {"start", "duration"} or any(
        len(v) != 1 for v in query.values()
    ):
        raise APIError(400, "Provide start and duration exactly once")
    start = iso_timestamp(query["start"][0], "start")
    duration_text = query["duration"][0]
    if duration_text not in VALID_DURATION_STRINGS:
        raise APIError(400, "duration must be an integer between 1 and 4")
    end = start + int(duration_text) * 3600
    rows = repository.fetch_spots_with_availability(db, lot_id, start, end)
    return 200, {
        "spots": [
            {
                "id": r["id"],
                "type": r["type"],
                "available": bool(r["available"]),
            }
            for r in rows
        ]
    }
