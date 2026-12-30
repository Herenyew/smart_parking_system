"""Lots domain module."""

from .routes import ROUTES
from .service import list_lot_spots, list_lots

__all__ = ["ROUTES", "list_lot_spots", "list_lots"]
