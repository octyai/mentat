# Tests for Manifold Markets venue adapter.

from __future__ import annotations

import pytest


class TestManifoldClient:
    def test_client_instantiation(self):
        from mentat.venues.manifold_client import ManifoldClient
        client = ManifoldClient()
        assert client.base_url.startswith("https://")
        assert client.rate_limit_rpm == 60

    def test_client_custom_config(self):
        from mentat.venues.manifold_client import ManifoldClient
        client = ManifoldClient(
            api_key="test-key",
            base_url="https://custom.api/v0",
            rate_limit_rpm=30,
            timeout=10.0,
        )
        assert client.api_key == "test-key"
        assert client.base_url == "https://custom.api/v0"
        assert client.rate_limit_rpm == 30
        assert client.timeout == 10.0

    def test_client_headers_with_key(self):
        from mentat.venues.manifold_client import ManifoldClient
        client = ManifoldClient(api_key="my-key")
        headers = client._headers()
        assert headers["Authorization"] == "Key my-key"

    def test_client_headers_without_key(self):
        from mentat.venues.manifold_client import ManifoldClient
        client = ManifoldClient(api_key="")
        headers = client._headers()
        assert "Authorization" not in headers

    def test_min_interval(self):
        from mentat.venues.manifold_client import ManifoldClient
        client = ManifoldClient(rate_limit_rpm=120)
        assert client._min_interval == pytest.approx(0.5)


class TestManifoldAdapter:
    def test_venue_name(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        assert adapter.venue_name == "manifold"

    def test_capabilities(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        caps = adapter.capabilities
        assert "trades" in caps
        assert "leader_profiles" in caps
        assert "api_live" in caps

    def test_fee_schedule(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        fs = adapter.get_fee_schedule()
        assert fs.taker_fee == 0.0
        assert fs.effective_fee() == 0.0

    def test_normalize_buy(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        raw = [{
            "createdTime": 1700000000000,
            "outcome": "YES",
            "probAfter": 0.65,
            "amount": 50,
            "contractId": "abc123",
        }]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 1
        assert trades[0].side == "buy"
        assert trades[0].price == 0.65
        assert trades[0].size == 50.0
        assert trades[0].market_id == "abc123"
        assert trades[0].venue == "manifold"
        assert trades[0].event_ts_ms == 1700000000000

    def test_normalize_sell(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        raw = [{
            "createdTime": 1700000001000,
            "outcome": "NO",
            "probAfter": 0.35,
            "amount": 25,
            "contractId": "xyz789",
        }]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 1
        assert trades[0].side == "sell"
        assert trades[0].price == 0.35
        assert trades[0].size == 25.0

    def test_normalize_empty(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        trades = adapter.normalize_trades([])
        assert trades == []

    def test_normalize_missing_fields(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        raw = [{"createdTime": 1000}]
        trades = adapter.normalize_trades(raw)
        assert len(trades) == 1
        assert trades[0].side == "buy"  # defaults to YES
        assert trades[0].price == 0.5  # default probAfter
        assert trades[0].size == 0.0  # no amount

    def test_normalize_negative_amount(self):
        """Negative amounts are normalized to positive size."""
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        raw = [{
            "createdTime": 1000,
            "outcome": "YES",
            "probAfter": 0.5,
            "amount": -30,
        }]
        trades = adapter.normalize_trades(raw)
        assert trades[0].size == 30.0

    def test_market_info(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        info = adapter.get_market_info("test-market")
        assert info["venue"] == "manifold"
        assert info["market_id"] == "test-market"
        assert info["fee_rate"] == 0.0

    def test_to_dict(self):
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        d = adapter.to_dict()
        assert d["venue_name"] == "manifold"
        assert "capabilities" in d
        assert "fee_schedule" in d

    def test_trades_to_dataframe(self):
        import pandas as pd
        from mentat.venues.manifold import ManifoldAdapter
        adapter = ManifoldAdapter()
        raw = [
            {"createdTime": 2000, "outcome": "YES", "probAfter": 0.6, "amount": 10},
            {"createdTime": 1000, "outcome": "NO", "probAfter": 0.4, "amount": 5},
        ]
        trades = adapter.normalize_trades(raw)
        df = adapter.trades_to_dataframe(trades)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
        assert df.iloc[0]["event_ts_ms"] == 1000  # sorted by timestamp

    def test_custom_config(self):
        from mentat.venues.manifold import ManifoldAdapter
        from mentat.venues.types import FeeSchedule, VenueConfig
        config = VenueConfig(
            venue_name="manifold",
            base_url="https://custom.manifold.api",
            fee_schedule=FeeSchedule(taker_fee=0.01),
        )
        adapter = ManifoldAdapter(config=config)
        assert adapter.get_fee_schedule().taker_fee == 0.01


class TestManifoldVenueBundle:
    def test_venue_bundle_integration(self, tmp_path):
        """build_venue_bundle works with ManifoldAdapter."""
        import json
        import numpy as np
        import pandas as pd

        from mentat.venues.manifold import ManifoldAdapter
        from mentat.venues.bundle import build_venue_bundle

        # Write test trade CSV
        rng = np.random.RandomState(42)
        n = 30
        df = pd.DataFrame({
            "event_ts_ms": np.arange(n) * 1000 + 1_000_000,
            "side": rng.choice(["buy", "sell"], size=n),
            "price": rng.uniform(0.01, 0.99, size=n).round(4),
            "size": rng.uniform(1, 100, size=n).round(2),
        })
        trade_csv = tmp_path / "trades.csv"
        df.to_csv(trade_csv, index=False)
        out = tmp_path / "bundle"

        result = build_venue_bundle(ManifoldAdapter(), trade_csv, out, name="manifold_test")
        assert result.is_dir()
        assert (result / "bundle.json").is_file()

        summary = json.loads((out / "edge_summary.json").read_text())
        assert summary["venue"] == "manifold"
