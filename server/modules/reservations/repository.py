"""Data access repository for parking reservations."""

from __future__ import annotations

import sqlite3

BOOKING_SELECT = """SELECT r.*, l.name AS lotName, l.category, l.hourly_rate, l.service_fee
                    FROM reservations r JOIN lots l ON l.id = r.lot_id"""


def has_conflict(
    db: sqlite3.Connection,
    lot_id: int,
    spot_id: str,
    start: float,
    end: float,
    exclude: str = "",
) -> bool:
    return (
        db.execute(
            """SELECT 1 FROM reservations WHERE lot_id = ? AND spot_id = ?
        AND state = 'booked' AND start_time < ? AND end_time > ? AND id != ? LIMIT 1""",
            (lot_id, spot_id, end, start, exclude),
        ).fetchone()
        is not None
    )


def find_lot(db: sqlite3.Connection, lot_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()


def spot_exists(db: sqlite3.Connection, lot_id: int, spot_id: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM spots WHERE lot_id = ? AND id = ?", (lot_id, spot_id)
        ).fetchone()
        is not None
    )


def list_by_user(db: sqlite3.Connection, user_id: str) -> list[sqlite3.Row]:
    return db.execute(
        BOOKING_SELECT + " WHERE r.user_id = ? ORDER BY r.start_time DESC, r.id",
        (user_id,),
    ).fetchall()


def list_by_user_recent_updates(
    db: sqlite3.Connection, user_id: str
) -> list[sqlite3.Row]:
    return db.execute(
        BOOKING_SELECT + " WHERE r.user_id = ? ORDER BY r.updated_at DESC, r.id",
        (user_id,),
    ).fetchall()


def find_by_id(db: sqlite3.Connection, booking_id: str) -> sqlite3.Row | None:
    return db.execute(BOOKING_SELECT + " WHERE r.id = ?", (booking_id,)).fetchone()


def find_by_id_and_user(
    db: sqlite3.Connection, booking_id: str, user_id: str
) -> sqlite3.Row | None:
    return db.execute(
        BOOKING_SELECT + " WHERE r.id = ? AND r.user_id = ?",
        (booking_id, user_id),
    ).fetchone()


def insert_reservation(
    db: sqlite3.Connection,
    *,
    booking_id: str,
    user_id: str,
    lot_id: int,
    spot_id: str,
    start: float,
    end: float,
    duration: int,
    vehicle: str,
    total: int,
    now: float,
) -> None:
    db.execute(
        """INSERT INTO reservations
        (id,user_id,lot_id,spot_id,start_time,end_time,duration,vehicle_type,total,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            booking_id,
            user_id,
            lot_id,
            spot_id,
            start,
            end,
            duration,
            vehicle,
            total,
            now,
            now,
        ),
    )


def mark_cancelled(db: sqlite3.Connection, booking_id: str, now: float) -> None:
    db.execute(
        "UPDATE reservations SET state = 'cancelled', updated_at = ? WHERE id = ?",
        (now, booking_id),
    )


def mark_ended(db: sqlite3.Connection, booking_id: str, now: float) -> None:
    db.execute(
        "UPDATE reservations SET state = 'ended', end_time = ?, updated_at = ? WHERE id = ?",
        (now, now, booking_id),
    )


def extend_reservation(
    db: sqlite3.Connection, booking_id: str, new_end: float, total: int, now: float
) -> None:
    db.execute(
        "UPDATE reservations SET end_time = ?, duration = duration + 1, total = ?, updated_at = ? WHERE id = ?",
        (new_end, total, now, booking_id),
    )
