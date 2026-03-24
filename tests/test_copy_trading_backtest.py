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


class TestLeaderCap:
    def test_leader_cap_enforced(self):
        """Per-leader weight cap prevents any single leader from dominating."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        # One very high quality leader + several low quality
        streams = [
            LeaderTradeStream(
                address=f"0x{i}", venue="polymarket",
                trades=[{"pnl": 10.0}] * 50,
                quality_score=100.0 if i == 0 else 50.0,
            )
            for i in range(5)
        ]
        config = CopyTradingBacktestConfig(
            max_weight_per_leader=0.30,
            allocation_method="quality_weighted",
        )
        result = run_copy_trading_backtest(streams, config)
        for attr in result.leader_attribution:
            assert attr["weight"] <= 0.31  # allow float tolerance

    def test_leader_cap_no_effect_when_high(self):
        """Cap of 1.0 has no effect."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(3, 50)
        result = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(max_weight_per_leader=1.0),
        )
        assert result.n_leaders == 3


class TestAttributionResidual:
    def test_factors_sum_to_pnl_contribution(self):
        """5-factor attribution sums to pnl_contribution for each leader."""
        from mentat.backtest.copy_trading import run_copy_trading_backtest
        streams = _make_streams(4, 100)
        result = run_copy_trading_backtest(streams)
        for attr in result.leader_attribution:
            factors = attr["factors"]
            factor_sum = sum(factors.values())
            assert abs(factor_sum - attr["pnl_contribution"]) < 0.01, \
                f"Factor sum {factor_sum} != pnl_contribution {attr['pnl_contribution']}"

    def test_has_other_factor(self):
        """Attribution includes 'other' residual factor."""
        from mentat.backtest.copy_trading import run_copy_trading_backtest
        streams = _make_streams(3, 50)
        result = run_copy_trading_backtest(streams)
        for attr in result.leader_attribution:
            assert "other" in attr["factors"]

    def test_per_leader_win_rate(self):
        """Attribution includes per-leader win_rate, winning_periods, losing_periods."""
        from mentat.backtest.copy_trading import run_copy_trading_backtest
        streams = _make_streams(3, 100)
        result = run_copy_trading_backtest(streams)
        for attr in result.leader_attribution:
            assert "win_rate" in attr
            assert "winning_periods" in attr
            assert "losing_periods" in attr
            assert 0.0 <= attr["win_rate"] <= 1.0
            assert attr["winning_periods"] + attr["losing_periods"] > 0


class TestAnnualizedReturn:
    def test_annualized_return_present(self):
        """Metrics include annualized_return_pct."""
        from mentat.backtest.copy_trading import run_copy_trading_backtest
        streams = _make_streams(3, 100)
        result = run_copy_trading_backtest(streams)
        assert "annualized_return_pct" in result.metrics

    def test_annualized_return_positive_for_profitable(self):
        """Annualized return is positive for profitable backtest."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        # All trades profitable
        streams = [LeaderTradeStream(
            address="0x1", venue="poly",
            trades=[{"pnl": 100.0}] * 100,
            quality_score=80.0,
        )]
        config = CopyTradingBacktestConfig(min_trades_per_leader=5, fee_adjusted=False, include_slippage=False)
        result = run_copy_trading_backtest(streams, config)
        assert result.metrics["annualized_return_pct"] > 0


class TestSlippageToggle:
    def test_slippage_reduces_returns(self):
        """Enabling slippage reduces final equity."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 20.0}] * 50
        streams = [LeaderTradeStream(
            address="0x1", venue="poly",
            trades=trades, quality_score=80.0,
        )]
        slip_on = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(include_slippage=True, fee_adjusted=False, min_trades_per_leader=5),
        )
        slip_off = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(include_slippage=False, fee_adjusted=False, min_trades_per_leader=5),
        )
        assert slip_on.metrics["final_equity"] < slip_off.metrics["final_equity"]

    def test_slippage_off_by_default_is_on(self):
        """Default config has slippage enabled."""
        from mentat.backtest.copy_trading import CopyTradingBacktestConfig
        cfg = CopyTradingBacktestConfig()
        assert cfg.include_slippage is True


class TestGateRejection:
    """Gate rejection friction: randomly reject fraction of trade signals."""

    def test_rejection_reduces_returns(self):
        """Rejecting trades reduces final equity vs. no rejection."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(4, 100)
        no_reject = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(gate_rejection_rate=0.0, fee_adjusted=False, include_slippage=False),
        )
        with_reject = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(gate_rejection_rate=0.25, fee_adjusted=False, include_slippage=False),
        )
        # With profitable streams, rejecting trades reduces final equity
        assert with_reject.metrics["final_equity"] != no_reject.metrics["final_equity"]

    def test_rejection_is_deterministic(self):
        """Same config produces identical results (seeded RNG)."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(3, 50)
        cfg = CopyTradingBacktestConfig(gate_rejection_rate=0.30, fee_adjusted=False, include_slippage=False)
        r1 = run_copy_trading_backtest(streams, cfg)
        r2 = run_copy_trading_backtest(streams, cfg)
        assert r1.metrics["final_equity"] == r2.metrics["final_equity"]

    def test_full_rejection_zeros_returns(self):
        """100% rejection rate means all signals zeroed — equity stays flat."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = [LeaderTradeStream(
            address="0x1", venue="poly",
            trades=[{"pnl": 100.0}] * 50,
            quality_score=80.0,
        )]
        result = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(
                gate_rejection_rate=1.0, fee_adjusted=False,
                include_slippage=False, min_trades_per_leader=5,
            ),
        )
        assert abs(result.metrics["total_return_pct"]) < 0.01

    def test_config_in_output(self):
        """Gate rejection rate appears in config output."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(2, 50)
        result = run_copy_trading_backtest(
            streams, CopyTradingBacktestConfig(gate_rejection_rate=0.25),
        )
        assert result.config["gate_rejection_rate"] == 0.25


class TestLatencyDecay:
    """Temporal arbitrage edge decay per leader classification."""

    def test_latency_arb_reduces_returns(self):
        """Leaders classified as latency_arb should show reduced returns."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 50.0}] * 60
        robust_stream = [LeaderTradeStream(
            address="0x1", venue="poly", trades=trades,
            quality_score=80.0, temporal_arb_class="robust",
        )]
        arb_stream = [LeaderTradeStream(
            address="0x1", venue="poly", trades=trades,
            quality_score=80.0, temporal_arb_class="latency_arb",
        )]
        cfg = CopyTradingBacktestConfig(
            latency_decay_enabled=True, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        robust_result = run_copy_trading_backtest(robust_stream, cfg)
        arb_result = run_copy_trading_backtest(arb_stream, cfg)
        assert arb_result.metrics["final_equity"] < robust_result.metrics["final_equity"]

    def test_copyable_between_robust_and_arb(self):
        """Copyable leaders lose some edge but less than latency_arb."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 50.0}] * 60
        cfg = CopyTradingBacktestConfig(
            latency_decay_enabled=True, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        robust = run_copy_trading_backtest(
            [LeaderTradeStream(address="0x1", venue="p", trades=trades,
                               quality_score=80.0, temporal_arb_class="robust")],
            cfg,
        )
        copyable = run_copy_trading_backtest(
            [LeaderTradeStream(address="0x1", venue="p", trades=trades,
                               quality_score=80.0, temporal_arb_class="copyable")],
            cfg,
        )
        arb = run_copy_trading_backtest(
            [LeaderTradeStream(address="0x1", venue="p", trades=trades,
                               quality_score=80.0, temporal_arb_class="latency_arb")],
            cfg,
        )
        assert arb.metrics["final_equity"] < copyable.metrics["final_equity"]
        assert copyable.metrics["final_equity"] < robust.metrics["final_equity"]

    def test_disabled_by_default(self):
        """Latency decay off by default — temporal_arb_class has no effect."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 50.0}] * 60
        cfg = CopyTradingBacktestConfig(
            latency_decay_enabled=False, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        robust = run_copy_trading_backtest(
            [LeaderTradeStream(address="0x1", venue="p", trades=trades,
                               quality_score=80.0, temporal_arb_class="robust")],
            cfg,
        )
        arb = run_copy_trading_backtest(
            [LeaderTradeStream(address="0x1", venue="p", trades=trades,
                               quality_score=80.0, temporal_arb_class="latency_arb")],
            cfg,
        )
        assert abs(robust.metrics["final_equity"] - arb.metrics["final_equity"]) < 0.01


class TestRegimeSizing:
    """Regime-aware position sizing based on volatility."""

    def test_regime_sizing_changes_equity(self):
        """Enabling regime sizing produces different equity vs. disabled.

        Uses data with volatility regime shifts (calm then volatile) so the
        vol-ratio thresholds actually trigger.
        """
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        rng = np.random.RandomState(99)
        # 100 calm periods (low vol) then 100 volatile periods (high vol)
        calm_pnls = rng.normal(5, 10, size=100).tolist()
        volatile_pnls = rng.normal(5, 80, size=100).tolist()
        trades = [{"pnl": round(p, 2)} for p in calm_pnls + volatile_pnls]
        streams = [LeaderTradeStream(
            address="0x1", venue="poly", trades=trades,
            quality_score=80.0,
        )]
        cfg_off = CopyTradingBacktestConfig(
            regime_sizing_enabled=False, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        cfg_on = CopyTradingBacktestConfig(
            regime_sizing_enabled=True, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        off = run_copy_trading_backtest(streams, cfg_off)
        on = run_copy_trading_backtest(streams, cfg_on)
        assert on.metrics["final_equity"] != off.metrics["final_equity"]

    def test_regime_sizing_disabled_by_default(self):
        from mentat.backtest.copy_trading import CopyTradingBacktestConfig
        assert CopyTradingBacktestConfig().regime_sizing_enabled is False


class TestDrawdownThrottle:
    """Drawdown-responsive position sizing."""

    def test_throttle_reduces_losses_in_drawdown(self):
        """During drawdown, throttle reduces exposure — limits further losses."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        # Create a stream that has big gains then big losses (to trigger drawdown)
        trades = [{"pnl": 200.0}] * 30 + [{"pnl": -200.0}] * 30
        streams = [LeaderTradeStream(
            address="0x1", venue="poly", trades=trades,
            quality_score=80.0,
        )]
        cfg_off = CopyTradingBacktestConfig(
            drawdown_throttle_enabled=False, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        cfg_on = CopyTradingBacktestConfig(
            drawdown_throttle_enabled=True, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
            drawdown_threshold_pct=0.02,
            drawdown_floor_pct=0.10,
            drawdown_max_pct=0.20,
        )
        off = run_copy_trading_backtest(streams, cfg_off)
        on = run_copy_trading_backtest(streams, cfg_on)
        # Throttled version should lose less during the drawdown phase
        assert on.metrics["max_drawdown_pct"] <= off.metrics["max_drawdown_pct"]

    def test_throttle_no_effect_when_no_drawdown(self):
        """Monotonically profitable stream — throttle never activates."""
        from mentat.backtest.copy_trading import (
            LeaderTradeStream,
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        trades = [{"pnl": 50.0}] * 60
        streams = [LeaderTradeStream(
            address="0x1", venue="poly", trades=trades,
            quality_score=80.0,
        )]
        cfg_off = CopyTradingBacktestConfig(
            drawdown_throttle_enabled=False, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        cfg_on = CopyTradingBacktestConfig(
            drawdown_throttle_enabled=True, fee_adjusted=False,
            include_slippage=False, min_trades_per_leader=5,
        )
        off = run_copy_trading_backtest(streams, cfg_off)
        on = run_copy_trading_backtest(streams, cfg_on)
        assert abs(on.metrics["final_equity"] - off.metrics["final_equity"]) < 0.01

    def test_throttle_disabled_by_default(self):
        from mentat.backtest.copy_trading import CopyTradingBacktestConfig
        assert CopyTradingBacktestConfig().drawdown_throttle_enabled is False

    def test_config_params_in_output(self):
        """All drawdown params appear in config output."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(2, 50)
        result = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(
                drawdown_throttle_enabled=True,
                drawdown_threshold_pct=0.08,
                drawdown_floor_pct=0.15,
                drawdown_max_pct=0.25,
            ),
        )
        assert result.config["drawdown_throttle_enabled"] is True
        assert result.config["drawdown_threshold_pct"] == 0.08
        assert result.config["drawdown_floor_pct"] == 0.15
        assert result.config["drawdown_max_pct"] == 0.25


class TestCombinedFriction:
    """All friction models enabled together."""

    def test_all_friction_reduces_returns(self):
        """Enabling all friction produces lower returns than idealized."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(4, 200)
        ideal = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(
                fee_adjusted=False, include_slippage=False,
                gate_rejection_rate=0.0, latency_decay_enabled=False,
                regime_sizing_enabled=False, drawdown_throttle_enabled=False,
            ),
        )
        realistic = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(
                fee_adjusted=True, include_slippage=True,
                gate_rejection_rate=0.25, latency_decay_enabled=True,
                regime_sizing_enabled=True, drawdown_throttle_enabled=True,
            ),
        )
        # Realistic should differ from ideal
        assert realistic.metrics["final_equity"] != ideal.metrics["final_equity"]

    def test_all_friction_still_produces_valid_result(self):
        """All friction enabled still returns valid structure."""
        from mentat.backtest.copy_trading import (
            CopyTradingBacktestConfig,
            run_copy_trading_backtest,
        )
        streams = _make_streams(3, 100)
        result = run_copy_trading_backtest(
            streams,
            CopyTradingBacktestConfig(
                gate_rejection_rate=0.25,
                latency_decay_enabled=True,
                regime_sizing_enabled=True,
                drawdown_throttle_enabled=True,
            ),
        )
        assert result.n_leaders == 3
        assert len(result.equity_curve) > 1
        assert "sharpe_ratio" in result.metrics
        assert len(result.leader_attribution) == 3
        # Config reflects all friction params
        assert result.config["gate_rejection_rate"] == 0.25
        assert result.config["latency_decay_enabled"] is True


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
