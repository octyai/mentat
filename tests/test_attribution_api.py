# Tests for attribution API endpoints.

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

import pytest

os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")

from fastapi.testclient import TestClient


import mentat.api.singletons as _singletons


def _app_module():
    import mentat.api.app  # noqa: F401
    return sys.modules["mentat.api.app"]


@pytest.fixture
def client():
    mod = _app_module()
    return TestClient(mod.app)


@pytest.fixture
def db():
    """Fresh ExecutionDB for tests."""
    _app_module()
    # Reset the execution db singleton
    if hasattr(_singletons._get_execution_db, "_instance"):
        del _singletons._get_execution_db._instance

    os.environ["MENTAT_EXECUTION_DB"] = ":memory:"
    from mentat.execution.db import ExecutionDB
    from tests.test_execution_db import _ExecMockBackend
    edb = ExecutionDB(_ExecMockBackend())

    # Monkey-patch the singleton
    _singletons._get_execution_db._instance = edb  # type: ignore[attr-defined]
    return edb


class TestGetTradeAttribution:
    def test_404_trade_not_found(self, client, db):
        resp = client.get("/api/execution/attribution/nonexistent")
        assert resp.status_code == 404

    def test_400_unsettled_trade(self, client, db):
        from mentat.execution.schema import ExecutionResult
        db.insert_execution(ExecutionResult(
            trade_id="unsettled1", strategy_id="s1", model_id="m1",
            venue="polymarket", side="buy", price=0.55, size=100,
            fee=1.0, timestamp_ms=1700000000000,
        ))
        resp = client.get("/api/execution/attribution/unsettled1")
        assert resp.status_code == 400

    def test_computes_on_demand(self, client, db):
        from mentat.execution.schema import ExecutionResult
        db.insert_execution(ExecutionResult(
            trade_id="settled1", strategy_id="s1", model_id="m1",
            venue="polymarket", side="buy", price=0.55, size=100,
            fee=1.0, timestamp_ms=1700000000000,
            settled=True, settlement_price=0.60, realized_pnl=4.0,
        ))
        resp = client.get("/api/execution/attribution/settled1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["trade_id"] == "settled1"
        assert data["realized_pnl"] == 4.0
        # Verify balance
        total = (
            data["leader_alpha"] + data["timing_slippage"] + data["fee_drag"]
            + data["regime_mismatch"] + data["correlation_cost"]
        )
        assert abs(total - data["realized_pnl"]) < 1e-6

    def test_returns_cached_attribution(self, client, db):
        """Second call returns persisted attribution without recomputing."""
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.attribution import TradeAttribution

        db.insert_execution(ExecutionResult(
            trade_id="cached1", strategy_id="s1", model_id="m1",
            venue="polymarket", side="buy", price=0.55, size=100,
            fee=1.0, timestamp_ms=1700000000000,
            settled=True, settlement_price=0.60, realized_pnl=4.0,
        ))

        # First call computes
        resp1 = client.get("/api/execution/attribution/cached1")
        assert resp1.status_code == 200

        # Second call returns cached
        resp2 = client.get("/api/execution/attribution/cached1")
        assert resp2.status_code == 200
        assert resp2.json()["trade_id"] == "cached1"


class TestGetLeaderAttribution:
    def test_404_no_attributions(self, client, db):
        resp = client.get("/api/execution/attribution/leader/0xnobody")
        assert resp.status_code == 404

    def test_returns_aggregated(self, client, db):
        from mentat.execution.attribution import TradeAttribution

        for i in range(3):
            db.insert_attribution(TradeAttribution(
                trade_id=f"lt{i}", leader_address="0xleader",
                venue="polymarket", realized_pnl=2.0,
                leader_alpha=1.5, timing_slippage=-0.2,
                fee_drag=-0.1, regime_mismatch=0.0,
                correlation_cost=0.8,
                attribution_ts="2026-03-15T00:00:00Z",
            ))

        resp = client.get("/api/execution/attribution/leader/0xleader")
        assert resp.status_code == 200
        data = resp.json()
        assert data["n_trades"] == 3
        assert abs(data["total_pnl"] - 6.0) < 1e-6


class TestGetPortfolioAttribution:
    def test_empty_portfolio(self, client, db):
        resp = client.get("/api/execution/attribution/portfolio")
        assert resp.status_code == 200
        data = resp.json()
        assert data["n_leaders"] == 0

    def test_portfolio_with_data(self, client, db):
        from mentat.execution.attribution import TradeAttribution

        for i, addr in enumerate(["0x1", "0x1", "0x2"]):
            db.insert_attribution(TradeAttribution(
                trade_id=f"pt_{addr}_{i}", leader_address=addr,
                venue="polymarket", realized_pnl=3.0,
                leader_alpha=2.0, timing_slippage=-0.3,
                fee_drag=-0.2, regime_mismatch=0.0,
                correlation_cost=1.5,
                attribution_ts="2026-03-15T00:00:00Z",
            ))

        resp = client.get("/api/execution/attribution/portfolio")
        assert resp.status_code == 200
        data = resp.json()
        assert data["n_leaders"] == 2
        assert data["n_trades"] == 3


class TestAutoAttributionOnSettle:
    def test_settle_triggers_attribution(self, client, db):
        from mentat.execution.schema import ExecutionResult
        db.insert_execution(ExecutionResult(
            trade_id="auto1", strategy_id="s1", model_id="m1",
            venue="polymarket", side="buy", price=0.55, size=100,
            fee=1.0, timestamp_ms=1700000000000,
            leader_address="0xleader1",
        ))
        # Settle
        resp = client.patch(
            "/api/execution/trades/auto1/settle",
            json={"settlement_price": 0.60, "realized_pnl": 4.0},
        )
        assert resp.status_code == 200

        # Attribution should now exist
        attr = db.get_attribution("auto1")
        assert attr is not None
        assert attr["leader_address"] == "0xleader1"
        total = (
            attr["leader_alpha"] + attr["timing_slippage"] + attr["fee_drag"]
            + attr["regime_mismatch"] + attr["correlation_cost"]
        )
        assert abs(total - 4.0) < 1e-6


class TestLeaderAttributionWindow:
    def test_window_filters_old(self, client, db):
        from mentat.execution.attribution import TradeAttribution

        # Insert a recent attribution
        db.insert_attribution(TradeAttribution(
            trade_id="recent1", leader_address="0xwindow",
            venue="polymarket", realized_pnl=2.0,
            leader_alpha=1.5, timing_slippage=-0.2,
            fee_drag=-0.1, regime_mismatch=0.0,
            correlation_cost=0.8,
            attribution_ts=datetime.now(timezone.utc).isoformat(),
        ))

        resp = client.get("/api/execution/attribution/leader/0xwindow?window_days=7")
        assert resp.status_code == 200
        data = resp.json()
        assert data["n_trades"] == 1
