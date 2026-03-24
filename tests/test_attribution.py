# Tests for execution quality attribution.

from __future__ import annotations

import pytest

from mentat.execution.attribution import (
    LeaderAttribution,
    PortfolioAttribution,
    TradeAttribution,
    compute_leader_attribution,
    compute_portfolio_attribution,
    compute_trade_attribution,
)
from mentat.execution.db import ExecutionDB
from tests.test_execution_db import _ExecMockBackend


def _make_exec_db() -> ExecutionDB:
    return ExecutionDB(_ExecMockBackend())


# ---------------------------------------------------------------------------
# Dataclass serialization
# ---------------------------------------------------------------------------


class TestDataclassSerialization:
    def test_trade_attribution_to_dict(self):
        ta = TradeAttribution(
            trade_id="t1", leader_address="0x1", venue="polymarket",
            realized_pnl=10.0, leader_alpha=8.0, timing_slippage=-1.0,
            fee_drag=-0.5, regime_mismatch=0.0, correlation_cost=3.5,
            attribution_ts="2026-03-15T00:00:00Z",
        )
        d = ta.to_dict()
        assert d["trade_id"] == "t1"
        assert d["realized_pnl"] == 10.0
        assert d["leader_alpha"] == 8.0

    def test_trade_attribution_from_dict(self):
        d = {
            "trade_id": "t2", "leader_address": "0x2", "venue": "kalshi",
            "realized_pnl": -5.0, "leader_alpha": -3.0, "timing_slippage": -0.5,
            "fee_drag": -1.0, "regime_mismatch": -0.5, "correlation_cost": 0.0,
            "attribution_ts": "2026-03-15T00:00:00Z",
        }
        ta = TradeAttribution.from_dict(d)
        assert ta.trade_id == "t2"
        assert ta.realized_pnl == -5.0

    def test_trade_attribution_roundtrip_with_regime_fields(self):
        """from_dict → to_dict roundtrip preserves regime_at_trade and regime_at_training."""
        original = {
            "trade_id": "t_roundtrip",
            "leader_address": "0xabc",
            "venue": "polymarket",
            "realized_pnl": 7.5,
            "leader_alpha": 6.0,
            "timing_slippage": -0.3,
            "fee_drag": -0.2,
            "regime_mismatch": 0.0,
            "correlation_cost": 2.0,
            "attribution_ts": "2026-03-15T12:00:00+00:00",
            "regime_at_trade": "crisis",
            "regime_at_training": "calm",
        }
        ta = TradeAttribution.from_dict(original)
        assert ta.regime_at_trade == "crisis"
        assert ta.regime_at_training == "calm"

        roundtripped = ta.to_dict()
        assert roundtripped["trade_id"] == original["trade_id"]
        assert roundtripped["leader_address"] == original["leader_address"]
        assert roundtripped["realized_pnl"] == original["realized_pnl"]
        assert roundtripped["regime_at_trade"] == "crisis"
        assert roundtripped["regime_at_training"] == "calm"
        assert roundtripped["attribution_ts"] == original["attribution_ts"]

    def test_trade_attribution_roundtrip_defaults(self):
        """from_dict → to_dict roundtrip with optional fields absent uses safe defaults."""
        minimal = {
            "trade_id": "t_minimal",
            "leader_address": "",
            "venue": "kalshi",
            "realized_pnl": 0.0,
            "leader_alpha": 0.0,
            "timing_slippage": 0.0,
            "fee_drag": 0.0,
            "regime_mismatch": 0.0,
            "correlation_cost": 0.0,
            "attribution_ts": "2026-03-15T00:00:00+00:00",
        }
        ta = TradeAttribution.from_dict(minimal)
        assert ta.regime_at_trade is None
        assert ta.regime_at_training is None

        roundtripped = ta.to_dict()
        assert roundtripped["regime_at_trade"] is None
        assert roundtripped["regime_at_training"] is None

    def test_leader_attribution_to_dict(self):
        la = LeaderAttribution(
            leader_address="0x1", window_start_ms=0, window_end_ms=1000,
            n_trades=5, total_pnl=10.0, total_alpha=8.0, total_slippage=-1.0,
            total_fee_drag=-2.0, total_regime_mismatch=0.0, total_correlation_cost=5.0,
            alpha_pct=80.0, slippage_pct=-10.0, fee_drag_pct=-20.0,
        )
        d = la.to_dict()
        assert d["n_trades"] == 5
        assert d["alpha_pct"] == 80.0

    def test_portfolio_attribution_to_dict(self):
        pa = PortfolioAttribution(
            window_start_ms=0, window_end_ms=1000,
            n_leaders=2, n_trades=10, total_pnl=20.0,
            total_alpha=15.0, total_slippage=-2.0, total_fee_drag=-3.0,
            total_regime_mismatch=0.0, total_correlation_cost=10.0,
        )
        d = pa.to_dict()
        assert d["n_leaders"] == 2
        assert d["per_leader"] == []


# ---------------------------------------------------------------------------
# Trade attribution — balance guarantee
# ---------------------------------------------------------------------------


class TestComputeTradeAttribution:
    def test_sum_equals_realized_pnl(self):
        """Core invariant: sum of 5 factors == realized_pnl."""
        trade = {
            "trade_id": "t1", "side": "buy", "price": 0.55, "size": 100,
            "fee": 2.0, "settlement_price": 0.60, "realized_pnl": 5.0,
            "venue": "polymarket",
        }
        attr = compute_trade_attribution(trade, fair_value_at_signal=0.52)
        total = (
            attr.leader_alpha + attr.timing_slippage + attr.fee_drag
            + attr.regime_mismatch + attr.correlation_cost
        )
        assert abs(total - attr.realized_pnl) < 1e-6

    def test_balanced_with_regime_mismatch(self):
        """Sum still balanced when regimes differ."""
        trade = {
            "trade_id": "t2", "side": "sell", "price": 0.70, "size": 50,
            "fee": 1.0, "settlement_price": 0.65, "realized_pnl": -3.0,
            "venue": "kalshi",
        }
        attr = compute_trade_attribution(
            trade, fair_value_at_signal=0.68,
            regime_at_trade="crisis", regime_at_training="calm",
        )
        total = (
            attr.leader_alpha + attr.timing_slippage + attr.fee_drag
            + attr.regime_mismatch + attr.correlation_cost
        )
        assert abs(total - attr.realized_pnl) < 1e-6

    def test_balanced_no_fair_value(self):
        """When no fair value, alpha absorbs PnL minus fees."""
        trade = {
            "trade_id": "t3", "side": "buy", "price": 0.50, "size": 100,
            "fee": 1.5, "realized_pnl": 8.0, "venue": "polymarket",
        }
        attr = compute_trade_attribution(trade)
        total = (
            attr.leader_alpha + attr.timing_slippage + attr.fee_drag
            + attr.regime_mismatch + attr.correlation_cost
        )
        assert abs(total - attr.realized_pnl) < 1e-6

    def test_fee_drag_always_negative(self):
        trade = {
            "trade_id": "t4", "side": "buy", "price": 0.50, "size": 10,
            "fee": 0.5, "realized_pnl": 2.0, "venue": "polymarket",
        }
        attr = compute_trade_attribution(trade)
        assert attr.fee_drag <= 0

    def test_regime_match_no_mismatch(self):
        """Same regime → regime_mismatch = 0."""
        trade = {
            "trade_id": "t5", "side": "buy", "price": 0.50, "size": 10,
            "fee": 0.1, "realized_pnl": 1.0, "venue": "polymarket",
        }
        attr = compute_trade_attribution(
            trade, regime_at_trade="calm", regime_at_training="calm",
        )
        assert attr.regime_mismatch == 0.0

    def test_regime_mismatch_on_loss(self):
        """Regime mismatch penalty applied on losses."""
        trade = {
            "trade_id": "t6", "side": "buy", "price": 0.50, "size": 10,
            "fee": 0.1, "realized_pnl": -5.0, "venue": "polymarket",
        }
        attr = compute_trade_attribution(
            trade, regime_at_trade="crisis", regime_at_training="calm",
        )
        assert attr.regime_mismatch < 0  # negative (penalty)

    def test_zero_pnl_trade(self):
        trade = {
            "trade_id": "t7", "side": "buy", "price": 0.50, "size": 10,
            "fee": 0.0, "realized_pnl": 0.0, "venue": "polymarket",
        }
        attr = compute_trade_attribution(trade)
        total = (
            attr.leader_alpha + attr.timing_slippage + attr.fee_drag
            + attr.regime_mismatch + attr.correlation_cost
        )
        assert abs(total) < 1e-8


# ---------------------------------------------------------------------------
# Leader aggregation
# ---------------------------------------------------------------------------


class TestLeaderAggregation:
    def _make_attributions(self) -> list[TradeAttribution]:
        return [
            TradeAttribution(
                trade_id="t1", leader_address="0x1", venue="polymarket",
                realized_pnl=10.0, leader_alpha=7.0, timing_slippage=-1.0,
                fee_drag=-0.5, regime_mismatch=0.0, correlation_cost=4.5,
                attribution_ts="2026-03-15T00:00:00Z",
            ),
            TradeAttribution(
                trade_id="t2", leader_address="0x1", venue="polymarket",
                realized_pnl=-3.0, leader_alpha=-1.0, timing_slippage=-0.5,
                fee_drag=-0.5, regime_mismatch=-0.5, correlation_cost=-0.5,
                attribution_ts="2026-03-15T01:00:00Z",
            ),
        ]

    def test_aggregation_sums(self):
        attrs = self._make_attributions()
        la = compute_leader_attribution(attrs, "0x1")
        assert la.n_trades == 2
        assert abs(la.total_pnl - 7.0) < 1e-6
        assert abs(la.total_alpha - 6.0) < 1e-6
        assert abs(la.total_fee_drag - (-1.0)) < 1e-6

    def test_empty_attributions(self):
        la = compute_leader_attribution([], "0x1")
        assert la.n_trades == 0
        assert la.total_pnl == 0.0

    def test_percentages(self):
        attrs = self._make_attributions()
        la = compute_leader_attribution(attrs, "0x1")
        # alpha_pct = 6.0 / 7.0 * 100 ≈ 85.71
        assert la.alpha_pct > 0


# ---------------------------------------------------------------------------
# Portfolio attribution
# ---------------------------------------------------------------------------


class TestPortfolioAttribution:
    def test_portfolio_from_leaders(self):
        leaders = [
            LeaderAttribution(
                leader_address="0x1", window_start_ms=0, window_end_ms=1000,
                n_trades=5, total_pnl=10.0, total_alpha=8.0, total_slippage=-1.0,
                total_fee_drag=-2.0, total_regime_mismatch=0.0, total_correlation_cost=5.0,
                alpha_pct=80.0, slippage_pct=-10.0, fee_drag_pct=-20.0,
            ),
            LeaderAttribution(
                leader_address="0x2", window_start_ms=0, window_end_ms=1000,
                n_trades=3, total_pnl=-2.0, total_alpha=1.0, total_slippage=-0.5,
                total_fee_drag=-1.0, total_regime_mismatch=-0.5, total_correlation_cost=-1.0,
                alpha_pct=-50.0, slippage_pct=25.0, fee_drag_pct=50.0,
            ),
        ]
        pa = compute_portfolio_attribution(leaders)
        assert pa.n_leaders == 2
        assert pa.n_trades == 8
        assert abs(pa.total_pnl - 8.0) < 1e-6

    def test_empty_portfolio(self):
        pa = compute_portfolio_attribution([])
        assert pa.n_leaders == 0
        assert pa.total_pnl == 0.0


# ---------------------------------------------------------------------------
# DB persistence
# ---------------------------------------------------------------------------


class TestAttributionPersistence:
    def test_insert_and_get(self):
        db = _make_exec_db()
        attr = TradeAttribution(
            trade_id="t1", leader_address="0x1", venue="polymarket",
            realized_pnl=5.0, leader_alpha=4.0, timing_slippage=-0.5,
            fee_drag=-0.3, regime_mismatch=0.0, correlation_cost=1.8,
            attribution_ts="2026-03-15T00:00:00Z",
        )
        db.insert_attribution(attr)

        loaded = db.get_attribution("t1")
        assert loaded is not None
        assert loaded["realized_pnl"] == 5.0
        assert loaded["leader_alpha"] == 4.0
        db.close()

    def test_list_by_leader(self):
        db = _make_exec_db()
        for i, addr in enumerate(["0x1", "0x1", "0x2"]):
            db.insert_attribution(TradeAttribution(
                trade_id=f"t{i}", leader_address=addr, venue="polymarket",
                realized_pnl=1.0, leader_alpha=0.5, timing_slippage=0.0,
                fee_drag=-0.1, regime_mismatch=0.0, correlation_cost=0.6,
                attribution_ts="2026-03-15T00:00:00Z",
            ))

        leader1 = db.list_attributions(leader_address="0x1")
        assert len(leader1) == 2

        all_attrs = db.list_attributions()
        assert len(all_attrs) == 3
        db.close()

    def test_get_nonexistent(self):
        db = _make_exec_db()
        assert db.get_attribution("nope") is None
        db.close()


# ---------------------------------------------------------------------------
# Prometheus counter
# ---------------------------------------------------------------------------


class TestPrometheusCounter:
    def test_counter_registered(self):
        from mentat.api.prometheus import ATTRIBUTION_COMPUTED
        assert ATTRIBUTION_COMPUTED is not None

    def test_counter_increments(self):
        from mentat.api.prometheus import ATTRIBUTION_COMPUTED, REGISTRY

        before = REGISTRY.get_sample_value("mentat_attribution_computed_total") or 0
        compute_trade_attribution({
            "trade_id": "prom_test", "side": "buy", "price": 0.5,
            "size": 10, "fee": 0.1, "realized_pnl": 1.0,
        })
        after = REGISTRY.get_sample_value("mentat_attribution_computed_total") or 0
        assert after > before
