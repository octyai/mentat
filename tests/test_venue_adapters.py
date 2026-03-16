# Tests for venue adapter framework (Phase 3b PRDM1).

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest


class TestFeeSchedule:
    def test_default_fees(self):
        from mentat.venues.types import FeeSchedule
        fs = FeeSchedule()
        assert fs.taker_fee == 0.02
        assert fs.effective_fee() == 0.02

    def test_custom_fees(self):
        from mentat.venues.types import FeeSchedule
        fs = FeeSchedule(maker_fee=0.001, taker_fee=0.01, settlement_fee=0.005)
        assert fs.effective_fee() == 0.015

    def test_round_trip(self):
        from mentat.venues.types import FeeSchedule
        fs = FeeSchedule(taker_fee=0.03, settlement_fee=0.01)
        d = fs.to_dict()
        fs2 = FeeSchedule.from_dict(d)
        assert fs2.taker_fee == fs.taker_fee
        assert fs2.settlement_fee == fs.settlement_fee


class TestVenueConfig:
    def test_config_to_dict(self):
        from mentat.venues.types import VenueConfig
        cfg = VenueConfig(venue_name="test", base_url="https://example.com")
        d = cfg.to_dict()
        assert d["venue_name"] == "test"
        assert "fee_schedule" in d


class TestNormalizedTrade:
    def test_trade_to_dict(self):
        from mentat.venues.types import NormalizedTrade
        t = NormalizedTrade(event_ts_ms=1000, side="buy", price=0.55, size=10.0, venue="test")
        d = t.to_dict()
        assert d["event_ts_ms"] == 1000
        assert d["side"] == "buy"


class TestPolymarketAdapter:
    def test_venue_name(self):
        from mentat.venues.polymarket import PolymarketAdapter
        adapter = PolymarketAdapter()
        assert adapter.venue_name == "polymarket"

    def test_fee_schedule(self):
        from mentat.venues.polymarket import PolymarketAdapter
        adapter = PolymarketAdapter()
        fs = adapter.get_fee_schedule()
        assert fs.taker_fee == 0.02

    def test_normalize_trades(self):
        from mentat.venues.polymarket import PolymarketAdapter
        adapter = PolymarketAdapter()
        raw = [
            {"timestamp": 1000, "side": "BUY", "price": 0.55, "size": 10, "market": "m1"},
            {"timestamp": 2000, "side": "sell", "price": 0.60, "amount": 5, "market": "m2"},
        ]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 2
        assert trades[0].side == "buy"
        assert trades[0].venue == "polymarket"
        assert trades[1].size == 5.0

    def test_trades_to_dataframe(self):
        from mentat.venues.polymarket import PolymarketAdapter
        adapter = PolymarketAdapter()
        raw = [
            {"timestamp": 2000, "side": "buy", "price": 0.5, "size": 1},
            {"timestamp": 1000, "side": "sell", "price": 0.6, "size": 2},
        ]
        trades = adapter.normalize_trades(raw)
        df = adapter.trades_to_dataframe(trades)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
        assert df.iloc[0]["event_ts_ms"] == 1000  # sorted

    def test_get_market_info(self):
        from mentat.venues.polymarket import PolymarketAdapter
        adapter = PolymarketAdapter()
        info = adapter.get_market_info("market_123")
        assert info["venue"] == "polymarket"

    def test_to_dict(self):
        from mentat.venues.polymarket import PolymarketAdapter
        adapter = PolymarketAdapter()
        d = adapter.to_dict()
        assert d["venue_name"] == "polymarket"
        assert "fee_schedule" in d


class TestDefaultCapabilities:
    def test_default_capabilities(self):
        """Base VenueAdapter default capabilities is {"trades"}."""
        from mentat.venues.base import VenueAdapter
        from mentat.venues.types import FeeSchedule, VenueConfig

        class MinimalAdapter(VenueAdapter):
            @property
            def venue_name(self) -> str:
                return "minimal"
            def get_fee_schedule(self) -> FeeSchedule:
                return FeeSchedule()
            def normalize_trades(self, raw_trades):
                return []
            def get_market_info(self, market_id):
                return {}

        adapter = MinimalAdapter(VenueConfig(venue_name="minimal"))
        assert adapter.capabilities == {"trades"}


class TestCapabilitiesPerVenue:
    def test_polymarket_capabilities(self):
        from mentat.venues.polymarket import PolymarketAdapter
        caps = PolymarketAdapter().capabilities
        assert caps == {"trades", "leader_profiles", "order_book", "api_live"}

    def test_kalshi_capabilities(self):
        from mentat.venues.kalshi import KalshiAdapter
        caps = KalshiAdapter().capabilities
        assert caps == {"trades", "leader_profiles", "api_live"}

    def test_manifold_capabilities(self):
        from mentat.venues.manifold import ManifoldAdapter
        caps = ManifoldAdapter().capabilities
        assert caps == {"trades", "leader_profiles", "api_live"}

    def test_metaculus_capabilities(self):
        from mentat.venues.metaculus import MetaculusAdapter
        caps = MetaculusAdapter().capabilities
        assert caps == {"predictions", "api_live"}

    def test_metaculus_is_not_trading_venue(self):
        """Metaculus does not have 'trades' capability."""
        from mentat.venues.metaculus import MetaculusAdapter
        assert "trades" not in MetaculusAdapter().capabilities


class TestVenueRegistry:
    def test_list_venues(self):
        from mentat.venues.registry import list_venues
        venues = list_venues()
        names = [v["venue_name"] for v in venues]
        assert "polymarket" in names

    def test_get_adapter(self):
        from mentat.venues.registry import get_adapter
        adapter = get_adapter("polymarket")
        assert adapter.venue_name == "polymarket"

    def test_get_unknown_venue(self):
        from mentat.venues.registry import get_adapter
        with pytest.raises(KeyError, match="Unknown venue"):
            get_adapter("nonexistent_venue")

    def test_register_custom_venue(self):
        from mentat.venues.base import VenueAdapter
        from mentat.venues.registry import VENUE_REGISTRY, register_venue, get_adapter
        from mentat.venues.types import FeeSchedule, NormalizedTrade, VenueConfig

        class MockAdapter(VenueAdapter):
            @property
            def venue_name(self) -> str:
                return "mock"
            def get_fee_schedule(self) -> FeeSchedule:
                return FeeSchedule()
            def normalize_trades(self, raw_trades):
                return []
            def get_market_info(self, market_id):
                return {}

        register_venue("mock", MockAdapter)
        try:
            adapter = get_adapter("mock", VenueConfig(venue_name="mock"))
            assert adapter.venue_name == "mock"
        finally:
            VENUE_REGISTRY.pop("mock", None)

    def test_registry_all_four_venues(self):
        from mentat.venues.registry import VENUE_REGISTRY
        assert "polymarket" in VENUE_REGISTRY
        assert "kalshi" in VENUE_REGISTRY
        assert "manifold" in VENUE_REGISTRY
        assert "metaculus" in VENUE_REGISTRY

    def test_get_manifold_adapter(self):
        from mentat.venues.registry import get_adapter
        adapter = get_adapter("manifold")
        assert adapter.venue_name == "manifold"

    def test_get_metaculus_adapter(self):
        from mentat.venues.registry import get_adapter
        adapter = get_adapter("metaculus")
        assert adapter.venue_name == "metaculus"

    def test_list_venues_includes_capabilities(self):
        from mentat.venues.registry import list_venues
        venues = list_venues()
        for v in venues:
            assert "capabilities" in v
            assert isinstance(v["capabilities"], list)
            assert len(v["capabilities"]) > 0
