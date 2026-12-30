"""Validated settings, including an opt-in immediate-proxy IP trust boundary."""

import ipaddress
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_DATABASE = str(Path(__file__).resolve().parent / "data" / "parking.db")


def valid_origin(origin):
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


def local_hostname(host):
    host = host.lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
        address = getattr(address, "ipv4_mapped", None) or address
        return address.is_loopback or address.is_unspecified
    except ValueError:
        return False


def boolean(value):
    if isinstance(value, bool):
        return value
    if str(value).lower() in ("1", "true", "yes"):
        return True
    if str(value).lower() in ("0", "false", "no", ""):
        return False
    raise ValueError("COOKIE_SECURE must be a boolean")


def proxy_networks(value):
    if not isinstance(value, str):
        raise ValueError("TRUSTED_PROXY_CIDRS must be a comma-separated string")
    if not value.strip():
        return ()
    allowed = tuple(
        ipaddress.ip_network(cidr)
        for cidr in (
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "127.0.0.0/8",
            "fc00::/7",
            "::1/128",
        )
    )
    networks = []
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
    trusted_hosts: tuple
    trusted_proxy_cidrs: tuple = ()

    @classmethod
    def load(cls, overrides=None):
        values = dict(os.environ)
        values.update(overrides or {})
        env = values.get("APP_ENV", "development")
        if env not in ("development", "production"):
            raise ValueError("APP_ENV must be development or production")
        production = env == "production"
        origin = values.get("APP_ORIGIN", "")
        if origin and not valid_origin(origin):
            raise ValueError(
                "APP_ORIGIN must be an exact HTTP(S) origin without a path"
            )
        secure = boolean(values.get("COOKIE_SECURE", False))
        try:
            ttl = int(values.get("SESSION_TTL_SECONDS", 604800))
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
        hosts = [("[" + host + "]") if ":" in host else host] if host else []
        if not production:
            hosts.extend(["localhost", "127.0.0.1", "[::1]"])
        proxies = proxy_networks(values.get("TRUSTED_PROXY_CIDRS", ""))
        return cls(database, origin, secure, ttl, production, tuple(hosts), proxies)
