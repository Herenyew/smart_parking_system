"""Declarative transport-independent route specification for domain modules."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RouteSpec:
    method: str
    pattern: re.Pattern[str]
    handler: Callable[..., tuple[int, dict[str, Any]]]
    auth_required: bool = True
    idempotent: bool = False


def route(
    method: str,
    path_regex: str,
    handler: Callable[..., tuple[int, dict[str, Any]]],
    *,
    auth_required: bool = True,
    idempotent: bool = False,
) -> RouteSpec:
    return RouteSpec(
        method=method,
        pattern=re.compile(path_regex),
        handler=handler,
        auth_required=auth_required,
        idempotent=idempotent,
    )
