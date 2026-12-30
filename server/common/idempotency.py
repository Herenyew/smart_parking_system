"""Atomic Idempotency-Key request hashing, persistence, and replay."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from collections.abc import Callable
from typing import Any

from .errors import APIError

IDEMPOTENCY_KEY_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{8,128}")


def execute_idempotent(
    service: Any,
    db: sqlite3.Connection,
    user: sqlite3.Row,
    data: dict[str, Any],
    operation: Callable[[], tuple[int, dict[str, Any]]],
) -> tuple[int, dict[str, Any]]:
    key = service.headers.get("Idempotency-Key")
    if key is None:
        if service.app.production:
            raise APIError(400, "Idempotency-Key is required")
        return operation()
    if not IDEMPOTENCY_KEY_PATTERN.fullmatch(key):
        raise APIError(
            400,
            "Idempotency-Key must contain 8-128 ASCII letters, digits, _, ., : or -",
        )
    canonical = json.dumps(
        [service.command, service.path_only, data],
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    db.execute("BEGIN IMMEDIATE")
    row = db.execute(
        "SELECT * FROM idempotency_keys WHERE user_id=? AND key=?",
        (user["id"], key),
    ).fetchone()
    if row:
        if row["request_hash"] != digest:
            raise APIError(
                409, "Idempotency-Key was already used for a different request"
            )
        return int(row["status_code"]), json.loads(row["response_json"])
    db.execute("SAVEPOINT idempotent_operation")
    try:
        status, payload = operation()
    except APIError as exc:
        if exc.status >= 500:
            raise
        db.execute("ROLLBACK TO idempotent_operation")
        status, payload = exc.status, exc.to_payload()
    db.execute("RELEASE idempotent_operation")
    db.execute(
        "INSERT INTO idempotency_keys VALUES (?,?,?,?,?,?)",
        (
            user["id"],
            key,
            digest,
            json.dumps(payload, allow_nan=False),
            status,
            time.time(),
        ),
    )
    return status, payload
