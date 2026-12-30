"""Validated settings, including an opt-in immediate-proxy IP trust boundary."""

from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from server.common.constants import DEFAULT_SESSION_TTL

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

DEFAULT_DATABASE: str = str(
    Path(__file__).resolve().parent.parent / "data" / "parking.db"
)

ALLOWED_PROXY_CIDRS: tuple[str, ...] = (
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "127.0.0.0/8",
    "fc00::/7",
    "::1/128",
)


def valid_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        hostname = parsed.hostname or ""
        try:
            ipaddress.ip_address(hostname)
            valid_host = True
        except ValueError:
            labels = hostname.rstrip(".").split(".")
            valid_host = len(hostname) <= 253 and all(
                re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                for label in labels
            )
        return bool(
            valid_host
            and origin == parsed.scheme + "://" + parsed.netloc
            and parsed.scheme in ("http", "https")
            and parsed.hostname
            and parsed.username is None
            and parsed.password is None
            and not parsed.path
            and not parsed.query
            and not parsed.fragment
            and parsed.port != 0
            and not any(c.isspace() for c in origin)
            and parsed.netloc == parsed.netloc.encode("ascii").decode("ascii")
            and not parsed.netloc.endswith(":")
            and "\\" not in origin
        )
    except (ValueError, UnicodeError, AttributeError):
        return False


def local_hostname(host: str | None) -> bool:
    if not host:
        return True
    normalized = host.lower().rstrip(".")
    if normalized == "localhost" or normalized.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(normalized)
        address = getattr(address, "ipv4_mapped", None) or address
        return address.is_loopback or address.is_unspecified
    except ValueError:
        return False


def boolean(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    lowered = str(value).lower()
    if lowered in ("1", "true", "yes"):
        return True
    if lowered in ("0", "false", "no", ""):
        return False
    raise ValueError("COOKIE_SECURE must be a boolean")


def proxy_networks(value: Any) -> tuple[IPNetwork, ...]:
    if not isinstance(value, str):
        raise ValueError("TRUSTED_PROXY_CIDRS must be a comma-separated string")
    if not value.strip():
        return ()
    allowed = tuple(ipaddress.ip_network(cidr) for cidr in ALLOWED_PROXY_CIDRS)
    networks: list[IPNetwork] = []
    for item in value.split(","):
        try:
            if "%" in item:
                raise ValueError()
            network = ipaddress.ip_network(item.strip(), strict=False)
        except ValueError:
            raise ValueError(
                "TRUSTED_PROXY_CIDRS contains an invalid IP network"
            ) from None
        minimum = 8 if network.version == 4 else 32
        if network.prefixlen < minimum or not any(
            network.version == private.version and network.subnet_of(private)
            for private in allowed
        ):
            raise ValueError(
                "TRUSTED_PROXY_CIDRS requires private/loopback networks with at least /8 IPv4 or /32 IPv6"
            )
        networks.append(network)
    return tuple(networks)


@dataclass(frozen=True)
class Settings:
    db_path: str
    app_origin: str
    secure_cookie: bool
    session_ttl: int
    production: bool
    trusted_hosts: tuple[str, ...]
    trusted_proxy_cidrs: tuple[IPNetwork, ...] = ()

    @classmethod
    def load(cls, overrides: Mapping[str, Any] | None = None) -> Settings:
        values: dict[str, Any] = dict(os.environ)
        values.update(overrides or {})
        env = values.get("APP_ENV", "development")
        if env not in ("development", "production"):
            raise ValueError("APP_ENV must be development or production")
        production = env == "production"
        origin = values.get("APP_ORIGIN") or values.get("RENDER_EXTERNAL_URL", "")
        if origin and not valid_origin(origin):
            raise ValueError(
                "APP_ORIGIN must be an exact HTTP(S) origin without a path"
            )
        secure = boolean(values.get("COOKIE_SECURE", False))
        try:
            ttl = int(values.get("SESSION_TTL_SECONDS", DEFAULT_SESSION_TTL))
        except (ValueError, TypeError):
            raise ValueError("SESSION_TTL_SECONDS must be a positive integer") from None
        if ttl <= 0:
            raise ValueError("SESSION_TTL_SECONDS must be positive")
        database = str(values.get("DATABASE_PATH", DEFAULT_DATABASE))
        host = urlsplit(origin).hostname if origin else None
        if production:
            if not origin or urlsplit(origin).scheme != "https" or local_hostname(host):
                raise ValueError("Production APP_ORIGIN must be HTTPS and nonlocalhost")
            if not secure:
                raise ValueError("Production requires COOKIE_SECURE=true")
            if not values.get("DATABASE_PATH") or not Path(database).is_absolute():
                raise ValueError(
                    "Production requires an explicit absolute DATABASE_PATH"
                )
        hosts: list[str] = [("[" + host + "]") if ":" in host else host] if host else []
        if not production:
            hosts.extend(["localhost", "127.0.0.1", "[::1]"])
        proxies = proxy_networks(values.get("TRUSTED_PROXY_CIDRS", ""))
        return cls(database, origin, secure, ttl, production, tuple(hosts), proxies)
