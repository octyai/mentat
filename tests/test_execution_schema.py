# Tests for execution schema (Phase 4 Step 3).

from __future__ import annotations

import pytest


class TestExecutionResult:
    def test_to_dict(self):
        from mentat.execution.schema import ExecutionResult
        er = ExecutionResult(
            trade_id="t1", strategy_id="s1", model_id="m1",
            venue="polymarket", side="buy", price=0.65,
            size=10.0, fee=0.20, timestamp_ms=1000000,
        )
        d = er.to_dict()
        assert d["trade_id"] == "t1"
        assert d["price"] == 0.65
        assert d["settled"] is False

    def test_from_dict(self):
        from mentat.execution.schema import ExecutionResult
        data = {
            "trade_id": "t2", "strategy_id": "s1", "model_id": "m1",
            "venue": "kalshi", "side": "sell", "price": 0.40,
            "size": 5.0, "fee": 0.07, "timestamp_ms": 2000000,
        }
        er = ExecutionResult.from_dict(data)
        assert er.trade_id == "t2"
        assert er.venue == "kalshi"

    def test_settlement_fields(self):
        from mentat.execution.schema import ExecutionResult
        er = ExecutionResult(
            trade_id="t3", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.5, size=1.0, fee=0.01,
            timestamp_ms=1000, settled=True, settlement_price=1.0, realized_pnl=0.49,
        )
        d = er.to_dict()
        assert d["settled"] is True
        assert d["realized_pnl"] == 0.49

    def test_prediction_context(self):
        from mentat.execution.schema import ExecutionResult
        er = ExecutionResult(
            trade_id="t4", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.5, size=1.0, fee=0.01,
            timestamp_ms=1000, model_predicted_score=0.85, signal_ts_ms=900,
        )
        assert er.model_predicted_score == 0.85
        assert er.signal_ts_ms == 900


class TestPredictionRecord:
    def test_to_dict(self):
        from mentat.execution.schema import PredictionRecord
        pr = PredictionRecord(
            prediction_id="p1", trade_id="t1",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        d = pr.to_dict()
        assert d["prediction_id"] == "p1"
        assert d["correct"] is None

    def test_from_dict(self):
        from mentat.execution.schema import PredictionRecord
        data = {
            "prediction_id": "p2", "trade_id": "t2",
            "strategy_id": "s1", "model_id": "m1",
            "predicted_score": 0.3, "predicted_direction": "sell",
        }
        pr = PredictionRecord.from_dict(data)
        assert pr.predicted_direction == "sell"

    def test_settled_prediction(self):
        from mentat.execution.schema import PredictionRecord
        pr = PredictionRecord(
            prediction_id="p3", trade_id="t3",
            strategy_id="s1", model_id="m1",
            predicted_score=0.7, predicted_direction="buy",
            actual_direction="buy", actual_pnl=10.0, correct=True,
        )
        d = pr.to_dict()
        assert d["correct"] is True
        assert d["actual_pnl"] == 10.0
