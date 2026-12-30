"""Shared backend HTTP/domain error classes."""

from __future__ import annotations


class APIError(Exception):
    def __init__(self, status: int, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code

    def to_payload(self) -> dict[str, str]:
        payload: dict[str, str] = {"error": self.message}
        if self.code is not None:
            payload["code"] = self.code
        return payload
