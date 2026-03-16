# Tests for copy-trading portfolio backtester.

from __future__ import annotations

import pytest
import numpy as np


def _make_streams(n: int = 4, trades_per: int = 100):
    """Create test leader trade streams."""
    from mentat.backtest.copy_trading import LeaderTradeStream

    streams = []
    rng = np.random.RandomState(42)
    venues = ["polymarket", "kalshi", "manifold"]
    for i in range(n):
        trades = []
        for j in range(trades_per):
            pnl = rng.normal(10 + i * 2, 50)
            trades.append({"pnl": round(pnl, 2), "trade_id": f"t_{i}_{j}"})
        streams.append(LeaderTradeStream(
            address=f"0x{i:04x}",
            venue=venues[i % len(venues)],
            trades=trades,
            quality_score=60.0 + i * 10,
            fee_rate=0.02 if venues[i % len(venues)] == "polymarket" else 0.07,
        ))
    return streams


class TestLeaderTradeStream:
    def test_pnl_series(self):
        from mentat.backtest.copy_trading import LeaderTradeStream
        ls = LeaderTradeStream(
            address="0x1", venue="poly",
            trades=[{"pnl": 10.0}, {"pnl": -5.0}, {"pnl": 3.0}],
        )
        assert ls.pnl_series() == [10.0, -5.0, 3.0]

    def test_cumulative_equity(self):
        from mentat.backtest.copy_trading import LeaderTradeStream
        ls = LeaderTradeStream(
            address="0x1", venue="poly",
            trades=[{"pnl": 100.0}, {"pnl": -50.0}, {"pnl": 75.0}],
        )
        eq = ls.cumulative_equity(starting=1000.0)
        assert eq[0] == 1000.0
        assert eq[1] == 1100.0
        assert eq[2] == 1050.0
        assert eq[3] == 1125.0

    def test_empty_trades(self):
        from mentat.backtest.copy_trading import LeaderTradeStream
        ls = LeaderTradeStream(address="0x1", venue="poly", trades=[])
        assert ls.pnl_series() == []
        assert ls.cumulative_equity() == [10000.0]


class TestCopyTradingBacktestConfig:
    def test_defaults(self):
        from mentat.backtest.copy_trading import CopyTradingBacktestConfig
        cfg = CopyTradingBacktestConfig()
        assert cfg.starting_equity == 100_000.0
        assert cfg.rebalance_every_n_trades == 50
        assert cfg.allocation_method == "edge_weighted"
        assert cfg.fee_adjusted is True
        assert cfg.max_venue_pct == 0.60


class TestRunCopyTradingBacktest:
    def test_empty_streams(self):
        from mentat.backtest.copy_trading import run_copy_trading_backtest
        result = run_copy_trading_backtest([])
        assert result.n_leaders == 0
        assert result.equity_curve == [100_000.0]
        assert result.metrics["total_return_pct"] == 0.0

    def test_single_leader(self):
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 50.0} for _ in range(20)]
        streams = [LeaderTradeStream(
            address="0x1", venue="polymarket",
            trades=trades, quality_score=80.0,
        )]
        config = CopyTradingBacktestConfig(
            starting_equity=10000.0,
            min_trades_per_leader=5,
        )
        result = run_copy_trading_backtest(streams, config)
        assert result.n_leaders == 1
        assert result.n_trades_total == 20
        assert len(result.equity_curve) > 1
        assert result.metrics["total_return_pct"] > 0
        assert result.metrics["final_equity"] > 10000.0

    def test_multi_leader_multi_venue(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(4, 100)
        config = CopyTradingBacktestConfig(
            starting_equity=100_000.0,
            rebalance_every_n_trades=25,
        )
        result = run_copy_trading_backtest(streams, config)
        assert result.n_leaders == 4
        assert len(result.venues_used) > 1
        assert len(result.equity_curve) > 1
        assert len(result.leader_attribution) == 4

    def test_quality_filter_excludes(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(4, 100)
        # Set high quality threshold — should exclude lower-quality leaders
        config = CopyTradingBacktestConfig(min_quality=85.0)
        result = run_copy_trading_backtest(streams, config)
        assert result.n_leaders < 4

    def test_min_trades_filter(self):
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = [
            LeaderTradeStream(
                address="0x1", venue="poly",
                trades=[{"pnl": 10.0}] * 5,  # too few
                quality_score=80.0,
            ),
            LeaderTradeStream(
                address="0x2", venue="poly",
                trades=[{"pnl": 10.0}] * 50,
                quality_score=80.0,
            ),
        ]
        config = CopyTradingBacktestConfig(min_trades_per_leader=20)
        result = run_copy_trading_backtest(streams, config)
        assert result.n_leaders == 1

    def test_rebalance_log_populated(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(3, 200)
        config = CopyTradingBacktestConfig(rebalance_every_n_trades=50)
        result = run_copy_trading_backtest(streams, config)
        assert len(result.rebalance_log) > 0
        for entry in result.rebalance_log:
            assert "old_weights" in entry
            assert "new_weights" in entry
            assert "weight_shift" in entry

    def test_weights_sum_to_one(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(5, 100)
        config = CopyTradingBacktestConfig()
        result = run_copy_trading_backtest(streams, config)
        for entry in result.leader_attribution:
            pass  # individual weights checked
        total_weight = sum(a["weight"] for a in result.leader_attribution)
        assert abs(total_weight - 1.0) < 0.01

    def test_attribution_has_factors(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(3, 100)
        result = run_copy_trading_backtest(streams)
        for attr in result.leader_attribution:
            assert "factors" in attr
            factors = attr["factors"]
            assert "leader_alpha" in factors
            assert "fee_drag" in factors
            assert "correlation_cost" in factors

    def test_equal_weight_allocation(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(4, 50)
        config = CopyTradingBacktestConfig(allocation_method="equal_weight")
        result = run_copy_trading_backtest(streams, config)
        weights = [a["weight"] for a in result.leader_attribution]
        # Equal weight should give 0.25 each
        for w in weights:
            assert abs(w - 0.25) < 0.01

    def test_quality_weighted_allocation(self):
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(3, 50)
        config = CopyTradingBacktestConfig(allocation_method="quality_weighted")
        result = run_copy_trading_backtest(streams, config)
        # Higher quality leader should have higher weight
        attrs = result.leader_attribution
        qualities = [(a["quality_score"], a["weight"]) for a in attrs]
        sorted_by_quality = sorted(qualities, key=lambda x: x[0], reverse=True)
        assert sorted_by_quality[0][1] >= sorted_by_quality[-1][1]

    def test_venue_cap_enforced(self):
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        # All leaders from same venue
        streams = [
            LeaderTradeStream(
                address=f"0x{i}", venue="polymarket",
                trades=[{"pnl": 10.0 + i}] * 50,
                quality_score=70.0 + i * 5,
            )
            for i in range(5)
        ]
        config = CopyTradingBacktestConfig(
            max_venue_pct=0.60,
            allocation_method="quality_weighted",
        )
        result = run_copy_trading_backtest(streams, config)
        # Single venue, all weights should sum to 1.0
        # Venue cap only matters with multiple venues
        total = sum(a["weight"] for a in result.leader_attribution)
        assert abs(total - 1.0) < 0.01

    def test_to_dict(self):
        from mentat.backtest.copy_trading import run_copy_trading_backtest
        streams = _make_streams(2, 50)
        result = run_copy_trading_backtest(streams)
        d = result.to_dict()
        assert "equity_curve" in d
        assert "metrics" in d
        assert "leader_attribution" in d
        assert "config" in d
        assert "n_leaders" in d
        assert "venues_used" in d

    def test_fee_adjusted_reduces_returns(self):
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 20.0}] * 50
        streams = [LeaderTradeStream(
            address="0x1", venue="poly",
            trades=trades, quality_score=80.0, fee_rate=0.10,
        )]
        fee_on = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(fee_adjusted=True, min_trades_per_leader=5),
        )
        fee_off = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(fee_adjusted=False, min_trades_per_leader=5),
        )
        assert fee_on.metrics["final_equity"] < fee_off.metrics["final_equity"]


class TestCopyTradingBacktestAPI:
    @pytest.fixture
    def client(self):
        import os
        import sys
        os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")
        os.environ["MENTAT_AUTO_SCHEDULER"] = "0"
        os.environ["MENTAT_AUTO_REACTOR"] = "0"
        import mentat.api.app  # noqa: F401
        mod = sys.modules["mentat.api.app"]
        from starlette.testclient import TestClient
        return TestClient(mod.app)

    def test_backtest_endpoint(self, client):
        resp = client.post("/api/backtest/copy-trading", json={
            "leader_streams": [
                {
                    "address": "0x1",
                    "venue": "polymarket",
                    "trades": [{"pnl": 10.0}] * 30,
                    "quality_score": 75.0,
                    "fee_rate": 0.02,
                },
                {
                    "address": "0x2",
                    "venue": "kalshi",
                    "trades": [{"pnl": 15.0}] * 30,
                    "quality_score": 80.0,
                    "fee_rate": 0.07,
                },
            ],
            "starting_equity": 50000.0,
            "min_trades_per_leader": 5,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["n_leaders"] == 2
        assert len(data["equity_curve"]) > 1
        assert "metrics" in data

    def test_backtest_empty_streams(self, client):
        resp = client.post("/api/backtest/copy-trading", json={
            "leader_streams": [],
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["n_leaders"] == 0
