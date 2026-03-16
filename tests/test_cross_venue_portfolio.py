# Tests for cross-venue portfolio construction.

from __future__ import annotations

import pytest
import numpy as np


def _make_entries(n: int = 6, venues: list[str] | None = None):
    """Create test VenueLeaderEntry instances."""
    from mentat.polymarket.cross_venue_portfolio import VenueLeaderEntry

    if venues is None:
        venues = ["polymarket", "kalshi", "manifold"]

    entries = []
    for i in range(n):
        venue = venues[i % len(venues)]
        entries.append(VenueLeaderEntry(
            address=f"{venue}:leader_{i}",
            venue=venue,
            mean_edge=0.01 + i * 0.002,
            std_edge=0.02,
            n_trades=50 + i * 10,
            quality_score=60.0 + i * 5,
            family=f"family_{i % 3}",
            fee_rate=0.02 if venue == "polymarket" else 0.07 if venue == "kalshi" else 0.0,
        ))
    return entries


class TestVenueLeaderEntry:
    def test_to_dict(self):
        from mentat.polymarket.cross_venue_portfolio import VenueLeaderEntry
        e = VenueLeaderEntry(
            address="poly:0x1", venue="polymarket",
            mean_edge=0.015, std_edge=0.02, n_trades=50,
            quality_score=70.0, family="directional", fee_rate=0.02,
        )
        d = e.to_dict()
        assert d["address"] == "poly:0x1"
        assert d["venue"] == "polymarket"
        assert d["fee_rate"] == 0.02


class TestBuildCrossVenueCache:
    def test_basic_merge(self):
        from mentat.polymarket.cross_venue_portfolio import build_cross_venue_cache

        venue_caches = {
            "polymarket": {
                "0x1": {"edge_summary": {"mean_edge": 0.01, "n_trades": 30}},
            },
            "kalshi": {
                "0x2": {"edge_summary": {"mean_edge": 0.02, "n_trades": 40}},
            },
        }
        entries = build_cross_venue_cache(venue_caches)
        assert len(entries) == 2
        assert entries[0].venue == "kalshi" or entries[0].venue == "polymarket"
        venues = {e.venue for e in entries}
        assert venues == {"polymarket", "kalshi"}

    def test_address_prefixed_with_venue(self):
        from mentat.polymarket.cross_venue_portfolio import build_cross_venue_cache

        venue_caches = {
            "polymarket": {"0xabc": {"edge_summary": {"mean_edge": 0.01}}},
        }
        entries = build_cross_venue_cache(venue_caches)
        assert entries[0].address == "polymarket:0xabc"

    def test_empty_caches(self):
        from mentat.polymarket.cross_venue_portfolio import build_cross_venue_cache
        entries = build_cross_venue_cache({})
        assert entries == []


class TestFilterCrossVenueLeaders:
    def test_filters_by_quality(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            filter_cross_venue_leaders,
        )
        entries = _make_entries(6)
        constraints = CrossVenueConstraints(min_quality=70.0, min_trades_per_leader=0)
        included, excluded = filter_cross_venue_leaders(entries, constraints)
        assert all(e.quality_score >= 70.0 for e in included)
        assert all(e.quality_score < 70.0 for e in excluded)

    def test_filters_by_trades(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            filter_cross_venue_leaders,
        )
        entries = _make_entries(6)
        constraints = CrossVenueConstraints(min_quality=0, min_trades_per_leader=80)
        included, excluded = filter_cross_venue_leaders(entries, constraints)
        assert all(e.n_trades >= 80 for e in included)

    def test_no_exclusions(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            filter_cross_venue_leaders,
        )
        entries = _make_entries(3)
        constraints = CrossVenueConstraints(min_quality=0, min_trades_per_leader=0)
        included, excluded = filter_cross_venue_leaders(entries, constraints)
        assert len(included) == 3
        assert len(excluded) == 0


class TestOptimizeCrossVenuePortfolio:
    def test_empty_returns_zero(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            optimize_cross_venue_portfolio,
        )
        allocation = optimize_cross_venue_portfolio([], CrossVenueConstraints())
        assert allocation.weights == {}
        assert allocation.expected_edge == 0.0

    def test_single_venue(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            optimize_cross_venue_portfolio,
        )
        entries = _make_entries(3, venues=["polymarket"])
        constraints = CrossVenueConstraints(min_leaders=1)
        allocation = optimize_cross_venue_portfolio(entries, constraints)
        assert len(allocation.weights) > 0
        assert abs(sum(allocation.weights.values()) - 1.0) < 1e-4

    def test_multi_venue(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            optimize_cross_venue_portfolio,
        )
        entries = _make_entries(6, venues=["polymarket", "kalshi", "manifold"])
        constraints = CrossVenueConstraints(min_leaders=3)
        allocation = optimize_cross_venue_portfolio(entries, constraints)
        assert len(allocation.weights) > 0
        assert abs(sum(allocation.weights.values()) - 1.0) < 1e-4

    def test_venue_exposure_tracked(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            optimize_cross_venue_portfolio,
        )
        entries = _make_entries(6, venues=["polymarket", "kalshi"])
        constraints = CrossVenueConstraints(min_leaders=3)
        allocation = optimize_cross_venue_portfolio(entries, constraints)
        # Should have venue:X keys in family_exposure
        venue_keys = [k for k in allocation.family_exposure if k.startswith("venue:")]
        assert len(venue_keys) > 0

    def test_fee_adjusted_edges(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            VenueLeaderEntry,
            optimize_cross_venue_portfolio,
        )
        # Same edge, different fees — lower fee should get higher weight
        entries = [
            VenueLeaderEntry(
                address="free:leader_a", venue="manifold",
                mean_edge=0.05, std_edge=0.02, n_trades=100,
                quality_score=80.0, fee_rate=0.0,
            ),
            VenueLeaderEntry(
                address="expensive:leader_b", venue="kalshi",
                mean_edge=0.05, std_edge=0.02, n_trades=100,
                quality_score=80.0, fee_rate=0.07,
            ),
        ]
        constraints = CrossVenueConstraints(min_leaders=1)
        allocation = optimize_cross_venue_portfolio(entries, constraints)
        # Free venue leader should have higher weight
        assert allocation.weights.get("free:leader_a", 0) >= allocation.weights.get("expensive:leader_b", 0)

    def test_weights_sum_to_one(self):
        from mentat.polymarket.cross_venue_portfolio import (
            CrossVenueConstraints,
            optimize_cross_venue_portfolio,
        )
        entries = _make_entries(8, venues=["polymarket", "kalshi", "manifold"])
        constraints = CrossVenueConstraints(min_leaders=5)
        allocation = optimize_cross_venue_portfolio(entries, constraints)
        total = sum(allocation.weights.values())
        assert abs(total - 1.0) < 1e-4
