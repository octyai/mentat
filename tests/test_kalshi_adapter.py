# Tests for Kalshi venue adapter (Phase 3b PRDM2).

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest


class TestKalshiClient:
    def test_client_defaults(self):
        from mentat.venues.kalshi_client import KalshiClient, DEFAULT_KALSHI_BASE_URL
        client = KalshiClient()
        assert client.base_url == DEFAULT_KALSHI_BASE_URL
        assert client.rate_limit_rpm == 60

    def test_client_custom_config(self):
        from mentat.venues.kalshi_client import KalshiClient
        client = KalshiClient(
            api_key="test_key",
            base_url="https://demo.kalshi.com/api",
            rate_limit_rpm=30,
        )
        assert client.api_key == "test_key"
        assert client.base_url == "https://demo.kalshi.com/api"
        assert client._min_interval == 2.0

    def test_request_requires_auth(self):
        import httpx
        from mentat.venues.kalshi_client import KalshiClient
        client = KalshiClient()
        with pytest.raises(httpx.HTTPStatusError):
            client.get_market("TEST-TICKER")


class TestNormalizeKalshiTrades:
    def test_normalize_basic(self):
        from mentat.venues.kalshi import normalize_kalshi_trades
        raw = [
            {
                "ticker": "KXBTC-24MAR",
                "created_time": "2026-01-15T10:30:00Z",
                "yes_price": 65,
                "count": 10,
                "taker_side": "yes",
            },
        ]
        trades = normalize_kalshi_trades(raw)
        assert len(trades) == 1
        assert trades[0].price == 0.65
        assert trades[0].side == "buy"
        assert trades[0].size == 10.0
        assert trades[0].venue == "kalshi"
        assert trades[0].event_ts_ms > 0

    def test_normalize_sell_side(self):
        from mentat.venues.kalshi import normalize_kalshi_trades
        raw = [{"created_time": "2026-01-15T10:30:00Z", "yes_price": 40, "count": 5, "taker_side": "no"}]
        trades = normalize_kalshi_trades(raw)
        assert trades[0].side == "sell"
        assert trades[0].price == 0.40

    def test_normalize_price_already_decimal(self):
        from mentat.venues.kalshi import normalize_kalshi_trades
        raw = [{"ts": 1000000, "price": 0.55, "size": 1, "side": "buy"}]
        trades = normalize_kalshi_trades(raw)
        assert trades[0].price == 0.55

    def test_normalize_empty(self):
        from mentat.venues.kalshi import normalize_kalshi_trades
        assert normalize_kalshi_trades([]) == []


class TestKalshiAdapter:
    def test_venue_name(self):
        from mentat.venues.kalshi import KalshiAdapter
        adapter = KalshiAdapter()
        assert adapter.venue_name == "kalshi"

    def test_fee_schedule(self):
        from mentat.venues.kalshi import KalshiAdapter, KALSHI_TAKER_FEE
        adapter = KalshiAdapter()
        fs = adapter.get_fee_schedule()
        assert fs.taker_fee == KALSHI_TAKER_FEE

    def test_adapter_normalize_trades(self):
        from mentat.venues.kalshi import KalshiAdapter
        adapter = KalshiAdapter()
        raw = [{"created_time": "2026-01-15T10:30:00Z", "yes_price": 70, "count": 3, "taker_side": "yes"}]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 1
        assert trades[0].price == 0.70

    def test_get_market_info(self):
        from mentat.venues.kalshi import KalshiAdapter
        adapter = KalshiAdapter()
        info = adapter.get_market_info("TICKER-1")
        assert info["venue"] == "kalshi"

    def test_to_dict(self):
        from mentat.venues.kalshi import KalshiAdapter
        adapter = KalshiAdapter()
        d = adapter.to_dict()
        assert d["venue_name"] == "kalshi"
        assert "fee_schedule" in d


class TestKalshiInRegistry:
    def test_kalshi_registered(self):
        from mentat.venues.registry import list_venues, get_adapter
        venues = list_venues()
        names = [v["venue_name"] for v in venues]
        assert "kalshi" in names
        adapter = get_adapter("kalshi")
        assert adapter.venue_name == "kalshi"
