"""Notifications domain module."""

from .routes import ROUTES
from .service import list_notifications

__all__ = ["ROUTES", "list_notifications"]
