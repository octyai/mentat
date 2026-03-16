# Tests for Metaculus venue adapter.

from __future__ import annotations

import pytest


class TestMetaculusClient:
    def test_client_instantiation(self):
        from mentat.venues.metaculus_client import MetaculusClient
        client = MetaculusClient()
        assert client.base_url.startswith("https://")
        assert client.rate_limit_rpm == 30

    def test_client_custom_config(self):
        from mentat.venues.metaculus_client import MetaculusClient
        client = MetaculusClient(
            api_key="test-key",
            base_url="https://custom.metaculus/api2",
            rate_limit_rpm=60,
            timeout=15.0,
        )
        assert client.api_key == "test-key"
        assert client.base_url == "https://custom.metaculus/api2"
        assert client.rate_limit_rpm == 60
        assert client.timeout == 15.0

    def test_client_headers_with_key(self):
        from mentat.venues.metaculus_client import MetaculusClient
        client = MetaculusClient(api_key="my-token")
        headers = client._headers()
        assert headers["Authorization"] == "Token my-token"

    def test_client_headers_without_key(self):
        from mentat.venues.metaculus_client import MetaculusClient
        client = MetaculusClient(api_key="")
        headers = client._headers()
        assert "Authorization" not in headers

    def test_min_interval(self):
        from mentat.venues.metaculus_client import MetaculusClient
        client = MetaculusClient(rate_limit_rpm=30)
        assert client._min_interval == pytest.approx(2.0)


class TestMetaculusAdapter:
    def test_venue_name(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        assert adapter.venue_name == "metaculus"

    def test_capabilities(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        caps = adapter.capabilities
        assert "predictions" in caps
        assert "api_live" in caps
        assert "trades" not in caps

    def test_fee_schedule_zero(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        fs = adapter.get_fee_schedule()
        assert fs.taker_fee == 0.0
        assert fs.maker_fee == 0.0
        assert fs.settlement_fee == 0.0
        assert fs.effective_fee() == 0.0

    def test_normalize_prediction_above_median(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        raw = [{
            "t": 1700000000,
            "x": 0.75,
            "community_prediction": 0.60,
            "question_id": "q123",
            "weight": 1.0,
        }]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 1
        assert trades[0].side == "buy"  # above median
        assert trades[0].price == 0.75
        assert trades[0].venue == "metaculus"
        assert trades[0].market_id == "q123"
        # Timestamp converted from seconds to ms
        assert trades[0].event_ts_ms == 1700000000000

    def test_normalize_prediction_below_median(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        raw = [{
            "t": 1700000001,
            "x": 0.30,
            "community_prediction": 0.50,
            "question_id": "q456",
        }]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 1
        assert trades[0].side == "sell"  # below median

    def test_normalize_prediction_at_median(self):
        """Equal to median → sell (not bullish)."""
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        raw = [{"t": 1000, "x": 0.5, "community_prediction": 0.5}]
        trades = adapter.normalize_trades(raw)
        assert trades[0].side == "sell"

    def test_normalize_empty(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        assert adapter.normalize_trades([]) == []

    def test_normalize_timestamp_ms_passthrough(self):
        """Timestamps already in ms (>1e12) are passed through."""
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        raw = [{"t": 1700000000000, "x": 0.6, "community_prediction": 0.5}]
        trades = adapter.normalize_trades(raw)
        assert trades[0].event_ts_ms == 1700000000000

    def test_normalize_timestamp_seconds_converted(self):
        """Timestamps in seconds (<1e12) are converted to ms."""
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        raw = [{"t": 1700000000, "x": 0.6, "community_prediction": 0.5}]
        trades = adapter.normalize_trades(raw)
        assert trades[0].event_ts_ms == 1700000000000

    def test_market_info(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        info = adapter.get_market_info("q999")
        assert info["venue"] == "metaculus"
        assert info["market_id"] == "q999"
        assert info["fee_rate"] == 0.0

    def test_to_dict(self):
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        d = adapter.to_dict()
        assert d["venue_name"] == "metaculus"
        assert "capabilities" in d
        assert "predictions" in d["capabilities"]

    def test_trades_to_dataframe(self):
        import pandas as pd
        from mentat.venues.metaculus import MetaculusAdapter
        adapter = MetaculusAdapter()
        raw = [
            {"t": 2000000, "x": 0.7, "community_prediction": 0.5},
            {"t": 1000000, "x": 0.3, "community_prediction": 0.5},
        ]
        trades = adapter.normalize_trades(raw)
        df = adapter.trades_to_dataframe(trades)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
        assert df.iloc[0]["event_ts_ms"] < df.iloc[1]["event_ts_ms"]  # sorted
