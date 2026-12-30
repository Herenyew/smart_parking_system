"""Health domain module."""

from .routes import ROUTES
from .service import get_config, get_health, get_ready

__all__ = ["ROUTES", "get_config", "get_health", "get_ready"]
