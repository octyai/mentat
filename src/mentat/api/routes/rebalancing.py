from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

import mentat.api.singletons as _singletons
from mentat.api.singletons import (
    _POLYMARKET_CACHE,
    _get_portfolio_tracker,
    _get_rebalancing_reactor,
)

router = APIRouter(tags=["rebalancing"])


# ---------------------------------------------------------------------------
# Cross-venue portfolio optimization
# ---------------------------------------------------------------------------


class CrossVenueOptimizeRequest(BaseModel):
    """Request to optimize a cross-venue portfolio."""

    venue_caches: dict[str, list[str]] = Field(
        ...,
        description="Mapping of venue_name → list of leader addresses (must be in cache)",
    )
    max_correlation: float = Field(0.7, description="Max pairwise correlation")
    min_quality: float = Field(50.0, description="Min quality score")
    max_family_pct: float = Field(0.50, description="Max family concentration")
    max_venue_pct: float = Field(0.60, description="Max venue concentration")
    budget_usd: float = Field(100_000.0, description="Total budget in USD")
    min_leaders: int = Field(5, description="Min leaders for SLSQP")
    min_trades_per_leader: int = Field(20, description="Min trades to qualify")


@router.post("/api/portfolio/cross-venue/optimize")
def cross_venue_portfolio_optimize(req: CrossVenueOptimizeRequest) -> dict[str, Any]:
    """Optimize a multi-leader portfolio across venues."""
    from mentat.polymarket.cross_venue_portfolio import (
        CrossVenueConstraints,
        build_cross_venue_cache,
        filter_cross_venue_leaders,
        optimize_cross_venue_portfolio,
    )

    # Build venue caches from existing polymarket cache
    # For now, all venues use the same _POLYMARKET_CACHE structure
    venue_caches: dict[str, dict[str, dict[str, Any]]] = {}
    missing = []
    for venue, addresses in req.venue_caches.items():
        venue_caches[venue] = {}
        for addr in addresses:
            if addr in _POLYMARKET_CACHE:
                venue_caches[venue][addr] = _POLYMARKET_CACHE[addr]
            else:
                missing.append(f"{venue}:{addr}")

    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis cached for: {', '.join(missing[:10])}",
        )

    constraints = CrossVenueConstraints(
        max_correlation=req.max_correlation,
        min_quality=req.min_quality,
        max_family_pct=req.max_family_pct,
        max_venue_pct=req.max_venue_pct,
        budget_usd=req.budget_usd,
        min_leaders=req.min_leaders,
        min_trades_per_leader=req.min_trades_per_leader,
    )

    entries = build_cross_venue_cache(venue_caches)
    included, excluded = filter_cross_venue_leaders(entries, constraints)
    allocation = optimize_cross_venue_portfolio(included, constraints)

    result = allocation.to_dict()
    result["_optimized_at"] = datetime.now(timezone.utc).isoformat()
    result["_venues"] = list(req.venue_caches.keys())
    result["excluded"] = [e.to_dict() for e in excluded]
    _singletons._CROSS_VENUE_PORTFOLIO = result
    return result


@router.get("/api/portfolio/cross-venue/current")
def cross_venue_portfolio_current() -> dict[str, Any]:
    """Get the most recently optimized cross-venue portfolio."""
    if _singletons._CROSS_VENUE_PORTFOLIO is None:
        raise HTTPException(
            status_code=404,
            detail="No cross-venue portfolio optimized yet.",
        )
    return _singletons._CROSS_VENUE_PORTFOLIO


# ---------------------------------------------------------------------------
# Rebalancing reactor
# ---------------------------------------------------------------------------


@router.get("/api/rebalancing/status")
def rebalancing_status() -> dict[str, Any]:
    """Get rebalancing reactor status."""
    reactor = _get_rebalancing_reactor()
    return reactor.get_status()


@router.get("/api/rebalancing/history")
def rebalancing_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    trigger_type: str | None = Query(None),
) -> list[dict[str, Any]]:
    """Get recent rebalance history.

    Supports pagination via ``limit``/``offset`` and optional filtering by
    ``trigger_type`` (e.g. ``regime_change``, ``drift_alert``).
    """
    reactor = _get_rebalancing_reactor()
    return reactor.get_history(limit=limit, offset=offset, trigger_type=trigger_type)


class RebalanceConfigUpdate(BaseModel):
    """Update rebalancing reactor configuration."""
    cooldown_seconds: float | None = None
    enabled: bool | None = None
    auto_execute: bool | None = None
    min_weight_shift: float | None = None


@router.post("/api/rebalancing/configure")
def rebalancing_configure(req: RebalanceConfigUpdate) -> dict[str, Any]:
    """Update rebalancing reactor configuration."""
    reactor = _get_rebalancing_reactor()
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    return reactor.configure(**updates)


@router.post("/api/rebalancing/start")
def rebalancing_start() -> dict[str, Any]:
    """Start the rebalancing reactor background thread."""
    reactor = _get_rebalancing_reactor()
    reactor.start()
    return reactor.get_status()


@router.post("/api/rebalancing/stop")
def rebalancing_stop() -> dict[str, Any]:
    """Stop the rebalancing reactor background thread."""
    reactor = _get_rebalancing_reactor()
    reactor.stop()
    return reactor.get_status()


# ---------------------------------------------------------------------------
# Portfolio performance tracker
# ---------------------------------------------------------------------------


@router.get("/api/portfolio/history")
def portfolio_history(
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """Get historical portfolio snapshots."""
    tracker = _get_portfolio_tracker()
    return tracker.get_history(limit=limit)


@router.get("/api/portfolio/performance")
def portfolio_performance() -> dict[str, Any]:
    """Get aggregated portfolio performance metrics."""
    tracker = _get_portfolio_tracker()
    return tracker.get_performance().to_dict()
