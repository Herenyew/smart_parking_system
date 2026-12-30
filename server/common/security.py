"""Authentication crypto, session cookies, proxy-aware client IP, and rate limits."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import sqlite3
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from typing import Any

from .constants import (
    COOKIE_NAME,
    LOGIN_WINDOW,
    MAX_BODY,
    RATE_LIMIT_REGISTRATION,
    RATE_LIMIT_SENSITIVE,
    USER_FIELDS,
)
from .errors import APIError

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def client_ip(
    remote_addr: Any,
    headers: Any,
    trusted_proxy_cidrs: Sequence[IPNetwork] = (),
) -> str:
    """Resolve exactly one client IP only across an explicitly trusted peer boundary."""
    try:
        if not isinstance(remote_addr, str) or "%" in remote_addr:
            raise ValueError()
        peer = ipaddress.ip_address(remote_addr)
    except ValueError:
        raise APIError(400, "Invalid connection peer address") from None
    trusted = any(
        peer.version == network.version and peer in network
        for network in trusted_proxy_cidrs
    )
    if trusted:
        if hasattr(headers, "getlist"):
            values = headers.getlist("X-Real-IP")
        elif hasattr(headers, "get_all"):
            values = headers.get_all("X-Real-IP", [])
        else:
            value = headers.get("X-Real-IP")
            values = [] if value is None else [value]
        try:
            if len(values) != 1 or not isinstance(values[0], str) or "%" in values[0]:
                raise ValueError()
            peer = ipaddress.ip_address(values[0])
        except ValueError:
            raise APIError(
                400, "Trusted proxy must supply a single valid X-Real-IP"
            ) from None
    # Prevent equivalent IPv4/IPv4-mapped IPv6 forms from splitting rate counters.
    return str(getattr(peer, "ipv4_mapped", None) or peer)


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=bytes.fromhex(salt), n=16384, r=8, p=1
    ).hex()
    return salt + ":" + digest


def password_matches(password: str, stored: str) -> bool:
    salt, _ = stored.split(":")
    return hmac.compare_digest(password_hash(password, salt), stored)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public_user(row: Mapping[str, Any] | sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in USER_FIELDS}


def build_session_cookie(
    token: str,
    *,
    session_ttl: int,
    secure_cookie: bool,
    clear: bool = False,
) -> str:
    cookie = SimpleCookie()
    cookie[COOKIE_NAME] = token
    morsel = cookie[COOKIE_NAME]
    morsel["path"] = "/"
    morsel["httponly"] = True
    morsel["samesite"] = "Lax"
    morsel["max-age"] = 0 if clear else session_ttl
    if secure_cookie:
        morsel["secure"] = True
    return morsel.OutputString()


def extract_session_token(headers: Any) -> str:
    cookie = SimpleCookie()
    try:
        cookie.load(headers.get("Cookie", ""))
        token = cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else ""
    except CookieError:
        token = ""
    return token if re.fullmatch(r"[A-Za-z0-9_-]{43}", token) else ""


def check_rate_limit(
    connect_fn: Callable[[str | Path], sqlite3.Connection],
    db_path: str | Path,
    *,
    method: str,
    path_only: str,
    remote_addr: str,
) -> None:
    if method not in ("POST", "PATCH"):
        return
    scopes: list[tuple[str, int]] = [("sensitive", RATE_LIMIT_SENSITIVE)]
    if path_only == "/api/auth/register":
        scopes.append(("registration", RATE_LIMIT_REGISTRATION))
    with closing(connect_fn(db_path)) as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        db.execute(
            "DELETE FROM rate_limit_attempts WHERE attempted_at <= ?",
            (now - LOGIN_WINDOW,),
        )
        for scope, limit in scopes:
            count = db.execute(
                "SELECT COUNT(*) FROM rate_limit_attempts WHERE ip=? AND scope=?",
                (remote_addr, scope),
            ).fetchone()[0]
            if count >= limit:
                db.commit()
                raise APIError(429, "Too many requests; try again in 15 minutes")
        db.executemany(
            "INSERT INTO rate_limit_attempts VALUES (?,?,?,?)",
            [(uuid.uuid4().hex, remote_addr, scope, now) for scope, _ in scopes],
        )
        db.commit()


def check_approval(db: sqlite3.Connection, user_id: str, *, production: bool) -> None:
    if db.execute(
        "SELECT 1 FROM app_metadata WHERE key=?",
        ("account_recovery:" + user_id,),
    ).fetchone():
        raise APIError(403, "Account recovery requires operator assistance")
    if (
        production
        and not db.execute(
            "SELECT 1 FROM account_approvals WHERE user_id=? AND approved_at IS NOT NULL",
            (user_id,),
        ).fetchone()
    ):
        raise APIError(403, "Account approval required")
