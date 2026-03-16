# Venue registry: discover and instantiate venue adapters.

from __future__ import annotations

import logging
from typing import Any

from mentat.venues.base import VenueAdapter
from mentat.venues.types import VenueConfig

logger = logging.getLogger(__name__)

# Global registry of venue adapter classes
VENUE_REGISTRY: dict[str, type[VenueAdapter]] = {}


def register_venue(name: str, adapter_cls: type[VenueAdapter]) -> None:
    """Register a venue adapter class."""
    VENUE_REGISTRY[name] = adapter_cls
    logger.info("venue adapter registered: %s", name)


def get_adapter(name: str, config: VenueConfig | None = None) -> VenueAdapter:
    """Get an instantiated adapter by venue name.

    Raises KeyError if venue not found.
    """
    cls = VENUE_REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"Unknown venue: {name!r}. Available: {list(VENUE_REGISTRY.keys())}")
    if config is not None:
        return cls(config)
    return cls()


def list_venues() -> list[dict[str, Any]]:
    """List all registered venues with metadata."""
    result: list[dict[str, Any]] = []
    for name, cls in sorted(VENUE_REGISTRY.items()):
        try:
            adapter = cls()
            info = adapter.to_dict()
        except Exception:
            info = {"venue_name": name, "error": "failed to instantiate"}
        result.append(info)
    return result


# Auto-register built-in adapters
def _register_builtins() -> None:
    from mentat.venues.polymarket import PolymarketAdapter
    from mentat.venues.kalshi import KalshiAdapter
    from mentat.venues.manifold import ManifoldAdapter
    from mentat.venues.metaculus import MetaculusAdapter
    register_venue("polymarket", PolymarketAdapter)
    register_venue("kalshi", KalshiAdapter)
    register_venue("manifold", ManifoldAdapter)
    register_venue("metaculus", MetaculusAdapter)


_register_builtins()
