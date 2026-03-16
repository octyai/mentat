"""Indexer registry: discover and instantiate research data indexers.

Mirrors the VenueRegistry pattern from mentat.venues.registry.
"""

from __future__ import annotations

import logging
from typing import Any

from mentat.research.common.indexer import Indexer

logger = logging.getLogger(__name__)

INDEXER_REGISTRY: dict[str, type[Indexer]] = {}


def register_indexer(name: str, indexer_cls: type[Indexer]) -> None:
    INDEXER_REGISTRY[name] = indexer_cls
    logger.info("research indexer registered: %s", name)


def get_indexer(name: str, **kwargs: Any) -> Indexer:
    cls = INDEXER_REGISTRY.get(name)
    if cls is None:
        raise KeyError(f"Unknown indexer: {name!r}. Available: {list(INDEXER_REGISTRY.keys())}")
    return cls(**kwargs)


def list_indexers() -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for name, cls in sorted(INDEXER_REGISTRY.items()):
        try:
            instance = cls()
            result.append({"name": instance.name, "description": instance.description})
        except Exception:
            result.append({"name": name, "description": "failed to instantiate"})
    return result


def _register_builtins() -> None:
    from mentat.research.indexers.kalshi.markets import KalshiMarketsIndexer
    from mentat.research.indexers.kalshi.trades import KalshiTradesIndexer
    from mentat.research.indexers.polymarket.markets import PolymarketMarketsIndexer

    register_indexer("kalshi_markets", KalshiMarketsIndexer)
    register_indexer("kalshi_trades", KalshiTradesIndexer)
    register_indexer("polymarket_markets", PolymarketMarketsIndexer)

    # Blockchain indexers require web3 — register only if available
    try:
        from mentat.research.indexers.polymarket.trades import PolymarketTradesIndexer
        register_indexer("polymarket_trades", PolymarketTradesIndexer)
    except ImportError:
        logger.debug("polymarket_trades indexer not available (web3 not installed)")

    try:
        from mentat.research.indexers.polymarket.fpmm import FPMMTradesIndexer
        register_indexer("polymarket_fpmm_trades", FPMMTradesIndexer)
    except ImportError:
        logger.debug("polymarket_fpmm_trades indexer not available (web3 not installed)")


_register_builtins()
