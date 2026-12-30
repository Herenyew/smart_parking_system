"""Parking reservations booking, conflict detection, and lifecycle domain service."""

from __future__ import annotations

import sqlite3
import time
import uuid
from typing import Any

from server.common.constants import (
    MAX_DURATION_HOURS,
    MAX_INT32,
    MIN_DURATION_HOURS,
    VALID_VEHICLE_TYPES,
)
from server.common.errors import APIError
from server.common.validation import integer, iso, iso_timestamp, one_of, text

from . import repository


def booking_status(row: sqlite3.Row, now: float) -> str:
    if row["state"] == "cancelled":
        return "cancelled"
    if row["state"] == "ended" or row["end_time"] <= now:
        return "completed"
    return "upcoming" if row["start_time"] > now else "active"


def public_booking(row: sqlite3.Row, now: float) -> dict[str, Any]:
    return {
        "id": row["id"],
        "lotId": row["lot_id"],
        "lotName": row["lotName"],
        "spotId": row["spot_id"],
        "startTime": iso(row["start_time"]),
        "endTime": iso(row["end_time"]),
        "duration": row["duration"],
        "vehicleType": row["vehicle_type"],
        "total": row["total"],
        "status": booking_status(row, now),
        "paymentStatus": "not_collected",
    }


def list_reservations(
    db: sqlite3.Connection, user: sqlite3.Row
) -> tuple[int, dict[str, Any]]:
    rows = repository.list_by_user(db, user["id"])
    now = time.time()
    return 200, {"reservations": [public_booking(r, now) for r in rows]}


def create_reservation(
    service: Any,
    db: sqlite3.Connection,
    user: sqlite3.Row,
    data: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    lot_id = integer(data.get("lotId"), "lotId", 1, MAX_INT32)
    spot_id = text(data, "spotId", 20)
    start = iso_timestamp(data.get("startTime"))
    duration = integer(
        data.get("duration"), "duration", MIN_DURATION_HOURS, MAX_DURATION_HOURS
    )
    vehicle = one_of(
        text(data, "vehicleType", 20),
        VALID_VEHICLE_TYPES,
        "vehicleType",
        "vehicleType must be sedan, suv or truck",
    )
    end = start + duration * 3600
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    service.guard_inventory(db)
    now = time.time()
    if start <= now:
        raise APIError(400, "startTime must be in the future")
    lot = repository.find_lot(db, lot_id)
    if lot is None:
        raise APIError(404, "Lot not found")
    if not repository.spot_exists(db, lot_id, spot_id):
        raise APIError(400, "Invalid spot for this lot")
    if repository.has_conflict(db, lot_id, spot_id, start, end):
        raise APIError(409, "Spot is already reserved for that time")
    booking_id = uuid.uuid4().hex
    total = duration * lot["hourly_rate"] + lot["service_fee"]
    repository.insert_reservation(
        db,
        booking_id=booking_id,
        user_id=user["id"],
        lot_id=lot_id,
        spot_id=spot_id,
        start=start,
        end=end,
        duration=duration,
        vehicle=vehicle,
        total=total,
        now=now,
    )
    row = repository.find_by_id(db, booking_id)
    assert row is not None
    return 201, {"reservation": public_booking(row, now)}


def modify_reservation(
    service: Any,
    db: sqlite3.Connection,
    user: sqlite3.Row,
    booking_id: str,
    action: str,
    data: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    if action == "extend" and (
        set(data) != {"hours"}
        or type(data.get("hours")) is not int
        or data["hours"] != 1
    ):
        raise APIError(400, "Extension requires hours: 1")
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    service.guard_inventory(db)
    row = repository.find_by_id_and_user(db, booking_id, user["id"])
    if row is None:
        raise APIError(404, "Reservation not found")
    now = time.time()
    status = booking_status(row, now)
    if action == "cancel":
        if status != "upcoming":
            raise APIError(409, "Only upcoming reservations can be cancelled")
        repository.mark_cancelled(db, booking_id, now)
    elif action == "end":
        if status != "active":
            raise APIError(409, "Only active reservations can be ended")
        repository.mark_ended(db, booking_id, now)
    else:
        if status not in ("upcoming", "active"):
            raise APIError(
                409, "Only upcoming or active reservations can be extended"
            )
        if row["duration"] >= MAX_DURATION_HOURS:
            raise APIError(400, "Total reserved duration cannot exceed 4 hours")
        end = row["end_time"] + 3600
        if repository.has_conflict(
            db, row["lot_id"], row["spot_id"], row["start_time"], end, row["id"]
        ):
            raise APIError(409, "Extension conflicts with another reservation")
        total = (row["duration"] + 1) * row["hourly_rate"] + row["service_fee"]
        repository.extend_reservation(db, booking_id, end, total, now)
    updated = repository.find_by_id(db, booking_id)
    assert updated is not None
    return 200, {"reservation": public_booking(updated, now)}
