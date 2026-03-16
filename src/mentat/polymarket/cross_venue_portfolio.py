# Cross-venue portfolio construction: aggregate leaders across venues.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from mentat.polymarket.portfolio import (
    PortfolioAllocation,
    PortfolioConstraints,
    check_rebalance,
    optimize_portfolio,
    shrinkage_covariance,
)

logger = logging.getLogger(__name__)


@dataclass
class CrossVenueConstraints(PortfolioConstraints):
    """Extended constraints with per-venue concentration limits."""

    max_venue_pct: float = 0.60
    """Maximum total allocation to any single venue."""


@dataclass
class VenueLeaderEntry:
    """A leader from any venue, tagged with venue metadata."""

    address: str
    venue: str
    mean_edge: float
    std_edge: float
    n_trades: int
    quality_score: float
    family: str = "unknown"
    fee_rate: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "venue": self.venue,
            "mean_edge": self.mean_edge,
            "std_edge": self.std_edge,
            "n_trades": self.n_trades,
            "quality_score": self.quality_score,
            "family": self.family,
            "fee_rate": self.fee_rate,
        }


def build_cross_venue_cache(
    venue_caches: dict[str, dict[str, dict[str, Any]]],
) -> list[VenueLeaderEntry]:
    """Merge leader caches from multiple venues into a unified list.

    Args:
        venue_caches: Mapping of venue_name → {leader_address → analysis_data}.
            Each analysis_data dict must have 'edge_summary' and optionally
            'leader_quality' and 'leader_classification'.

    Returns:
        List of VenueLeaderEntry objects.
    """
    entries: list[VenueLeaderEntry] = []

    for venue, cache in venue_caches.items():
        fee_rate = _get_venue_fee_rate(venue)

        for addr, data in cache.items():
            es = data.get("edge_summary", {})
            quality = data.get("leader_quality", {})
            cl = data.get("leader_classification", {})

            entries.append(VenueLeaderEntry(
                address=f"{venue}:{addr}",
                venue=venue,
                mean_edge=es.get("mean_edge", 0.0),
                std_edge=es.get("std_edge", 0.01),
                n_trades=es.get("n_trades", 0),
                quality_score=quality.get("score", 0.0),
                family=cl.get("primary_family", "unknown"),
                fee_rate=fee_rate,
            ))

    logger.info(
        "cross-venue cache: %d leaders across %d venues",
        len(entries), len(venue_caches),
    )
    return entries


def _get_venue_fee_rate(venue: str) -> float:
    """Get effective fee rate for a venue from the registry."""
    try:
        from mentat.venues.registry import get_adapter
        adapter = get_adapter(venue)
        return adapter.get_fee_schedule().effective_fee()
    except Exception:
        return 0.02  # conservative default


def filter_cross_venue_leaders(
    entries: list[VenueLeaderEntry],
    constraints: CrossVenueConstraints,
) -> tuple[list[VenueLeaderEntry], list[VenueLeaderEntry]]:
    """Filter leaders by quality and trade count.

    Returns:
        Tuple of (included, excluded).
    """
    included = []
    excluded = []

    for e in entries:
        if e.quality_score < constraints.min_quality:
            excluded.append(e)
        elif e.n_trades < constraints.min_trades_per_leader:
            excluded.append(e)
        else:
            included.append(e)

    logger.info(
        "cross-venue filter: %d included, %d excluded",
        len(included), len(excluded),
    )
    return included, excluded


def optimize_cross_venue_portfolio(
    entries: list[VenueLeaderEntry],
    constraints: CrossVenueConstraints,
) -> PortfolioAllocation:
    """Optimize portfolio across multiple venues.

    Builds covariance from synthetic returns, applies venue concentration
    constraints, and runs SLSQP optimization.

    Args:
        entries: Filtered VenueLeaderEntry list.
        constraints: Cross-venue constraints.

    Returns:
        PortfolioAllocation with venue-prefixed addresses.
    """
    if not entries:
        return PortfolioAllocation(
            weights={},
            expected_edge=0.0,
            expected_risk=0.0,
            diversification_ratio=0.0,
            rebalance_needed=False,
            family_exposure={},
            excluded=[],
            method="equal_weight",
        )

    n = len(entries)
    addresses = [e.address for e in entries]

    # Fee-adjusted edges
    expected_edges = {
        e.address: e.mean_edge - e.fee_rate
        for e in entries
    }

    # Synthetic returns for covariance
    rng = np.random.RandomState(42)
    n_samples = 100
    returns = np.zeros((n_samples, n))
    for j, e in enumerate(entries):
        returns[:, j] = rng.normal(
            e.mean_edge - e.fee_rate,
            max(e.std_edge, 0.001),
            n_samples,
        )

    # Cross-venue correlation: same-venue leaders get positive correlation boost
    if n > 1:
        corr = np.eye(n)
        for i in range(n):
            for j in range(i + 1, n):
                if entries[i].venue == entries[j].venue:
                    corr[i, j] = corr[j, i] = 0.3  # intra-venue correlation
                else:
                    corr[i, j] = corr[j, i] = 0.05  # cross-venue low correlation
        L = np.linalg.cholesky(corr + np.eye(n) * 0.01)
        returns = returns @ L.T

    cov = shrinkage_covariance(returns)

    # Family mapping: use "venue:family" to separate same-family across venues
    families = {e.address: f"{e.venue}:{e.family}" for e in entries}

    allocation = optimize_portfolio(
        expected_edges, cov, addresses, families, constraints,
    )

    # Compute venue exposure
    venue_exposure: dict[str, float] = {}
    for e in entries:
        w = allocation.weights.get(e.address, 0.0)
        venue_exposure[e.venue] = venue_exposure.get(e.venue, 0.0) + w

    allocation.family_exposure = {
        **allocation.family_exposure,
        **{f"venue:{k}": round(v, 4) for k, v in venue_exposure.items()},
    }

    logger.info(
        "cross-venue portfolio: %d leaders, %d venues, method=%s edge=%.4f",
        n, len(venue_exposure), allocation.method, allocation.expected_edge,
    )
    return allocation
