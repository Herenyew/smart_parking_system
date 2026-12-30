"""Data access repository for parking lots and spot availability."""

from __future__ import annotations

import sqlite3


def fetch_all_lots(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute("SELECT * FROM lots ORDER BY id").fetchall()


def count_spots(db: sqlite3.Connection, lot_id: int) -> int:
    return int(
        db.execute("SELECT COUNT(*) FROM spots WHERE lot_id=?", (lot_id,)).fetchone()[0]
    )


def count_occupied_spots(db: sqlite3.Connection, lot_id: int, now: float) -> int:
    return int(
        db.execute(
            """SELECT COUNT(DISTINCT spot_id) FROM reservations
            WHERE lot_id = ? AND state = 'booked' AND start_time <= ? AND end_time > ?""",
            (lot_id, now, now),
        ).fetchone()[0]
    )


def lot_exists(db: sqlite3.Connection, lot_id: int) -> bool:
    return db.execute("SELECT 1 FROM lots WHERE id = ?", (lot_id,)).fetchone() is not None


def fetch_spots_with_availability(
    db: sqlite3.Connection, lot_id: int, start: float, end: float
) -> list[sqlite3.Row]:
    # One snapshot query keeps every spot in the response consistent.
    return db.execute(
        """SELECT s.id, s.type, NOT EXISTS (
        SELECT 1 FROM reservations r WHERE r.lot_id = s.lot_id AND r.spot_id = s.id
        AND r.state = 'booked' AND r.start_time < ? AND r.end_time > ?
    ) AS available FROM spots s WHERE s.lot_id = ? ORDER BY s.id""",
        (end, start, lot_id),
    ).fetchall()
