"""Strict input, enum, timestamp, and finite JSON validation helpers."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from .errors import APIError


def text(
    data: Mapping[str, Any],
    key: str,
    maximum: int = 200,
    minimum: int = 1,
    strip: bool = True,
) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise APIError(400, f"{key} must be a string")
    if strip:
        value = value.strip()
    if not minimum <= len(value) <= maximum or any(ord(c) < 32 for c in value):
        raise APIError(
            400,
            f"{key} must contain {minimum}-{maximum} characters without control characters",
        )
    return value


def one_of(
    value: str,
    allowed: Sequence[str],
    name: str,
    message: str | None = None,
) -> str:
    if value not in allowed:
        default_msg = f"{name} must be one of: {', '.join(allowed)}"
        raise APIError(400, message or default_msg)
    return value


def email_value(data: Mapping[str, Any]) -> str:
    value = text(data, "email", 254).lower()
    if not re.fullmatch(r"[^\s@]+@uaeu\.ac\.ae", value):
        raise APIError(400, "email must end with @uaeu.ac.ae")
    return value


def integer(value: Any, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise APIError(400, f"{name} must be an integer between {low} and {high}")
    return value


def iso_timestamp(value: Any, name: str = "startTime") -> float:
    if (
        not isinstance(value, str)
        or len(value) > 64
        or not re.match(r"^\d{4}-\d{2}-\d{2}T", value)
    ):
        raise APIError(400, f"{name} must be an ISO timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(
            value[:-1] + "+00:00" if value.endswith("Z") else value
        )
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError()
        stamp = parsed.timestamp()
        # Keep all timestamps safely representable in UTC, including after extensions.
        if not 0 <= stamp <= 253402210800:
            raise ValueError()
        return stamp
    except (ValueError, OverflowError):
        raise APIError(400, f"{name} must be an ISO timestamp with timezone") from None


def iso(stamp: float) -> str:
    return (
        datetime.fromtimestamp(stamp, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def strict_json(raw: bytes) -> dict[str, Any]:
    def finite(value: Any) -> None:
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Non-finite number")
        if isinstance(value, dict):
            for child in value.values():
                finite(child)
        elif isinstance(value, list):
            for child in value:
                finite(child)

    try:
        data = json.loads(raw.decode("utf-8"))
        finite(data)
    except (ValueError, UnicodeError, RecursionError):
        raise APIError(400, "Malformed JSON body") from None
    if not isinstance(data, dict):
        raise APIError(400, "JSON body must be an object")
    return data
