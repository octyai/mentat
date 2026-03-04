# Tests for ExecutionDB (Phase 4 Step 3).

from __future__ import annotations

from pathlib import Path

import pytest


class TestExecutionDB:
    def test_create_db(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        db = ExecutionDB(tmp_path / "test.db")
        assert db is not None
        db.close()

    def test_insert_and_get_execution(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        er = ExecutionResult(
            trade_id="t1", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.65, size=10.0,
            fee=0.20, timestamp_ms=1000000,
        )
        db.insert_execution(er)
        result = db.get_execution("t1")
        assert result is not None
        assert result["trade_id"] == "t1"
        assert result["price"] == 0.65
        db.close()

    def test_get_nonexistent(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        db = ExecutionDB(tmp_path / "test.db")
        assert db.get_execution("nonexistent") is None
        db.close()

    def test_settle_execution(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        er = ExecutionResult(
            trade_id="t2", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.5, size=1.0,
            fee=0.01, timestamp_ms=1000,
        )
        db.insert_execution(er)
        assert db.settle_execution("t2", 1.0, 0.49) is True
        result = db.get_execution("t2")
        assert result["settled"] == 1
        assert result["realized_pnl"] == 0.49
        db.close()

    def test_settle_nonexistent(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        db = ExecutionDB(tmp_path / "test.db")
        assert db.settle_execution("nope", 1.0, 0.0) is False
        db.close()

    def test_list_executions(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        for i in range(5):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
            )
            db.insert_execution(er)
        results = db.list_executions()
        assert len(results) == 5
        db.close()

    def test_list_filter_strategy(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        for i, sid in enumerate(["s1", "s1", "s2"]):
            er = ExecutionResult(
                trade_id=f"t-{sid}-{i}", strategy_id=sid, model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
            )
            db.insert_execution(er)
        results = db.list_executions(strategy_id="s1")
        assert len(results) == 2
        db.close()

    def test_list_settled_only(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        er1 = ExecutionResult(trade_id="t1", strategy_id="s1", model_id="m1",
                              venue="p", side="buy", price=0.5, size=1.0, fee=0.01, timestamp_ms=1000)
        er2 = ExecutionResult(trade_id="t2", strategy_id="s1", model_id="m1",
                              venue="p", side="buy", price=0.5, size=1.0, fee=0.01, timestamp_ms=1001,
                              settled=True, realized_pnl=0.1)
        db.insert_execution(er1)
        db.insert_execution(er2)
        assert len(db.list_executions(settled_only=True)) == 1
        db.close()

    def test_execution_metrics(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        for i in range(10):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i, latency_ms=5.0,
                settled=True, realized_pnl=0.1 if i % 2 == 0 else -0.05,
            )
            db.insert_execution(er)
        metrics = db.get_execution_metrics("m1")
        assert metrics["n_trades"] == 10
        assert metrics["n_settled"] == 10
        assert metrics["win_rate"] > 0
        db.close()

    def test_insert_and_get_prediction(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import PredictionRecord
        db = ExecutionDB(tmp_path / "test.db")
        pr = PredictionRecord(
            prediction_id="p1", trade_id="t1",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        db.insert_prediction(pr)
        acc = db.get_prediction_accuracy("m1")
        assert acc["total"] == 1
        db.close()

    def test_settle_prediction(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import PredictionRecord
        db = ExecutionDB(tmp_path / "test.db")
        pr = PredictionRecord(
            prediction_id="p1", trade_id="t1",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        db.insert_prediction(pr)
        assert db.settle_prediction("t1", "buy", 10.0) is True
        acc = db.get_prediction_accuracy("m1")
        assert acc["accuracy"] == 1.0  # predicted buy, actual buy = correct
        db.close()

    def test_settle_prediction_wrong(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import PredictionRecord
        db = ExecutionDB(tmp_path / "test.db")
        pr = PredictionRecord(
            prediction_id="p2", trade_id="t2",
            strategy_id="s1", model_id="m1",
            predicted_score=0.8, predicted_direction="buy",
        )
        db.insert_prediction(pr)
        db.settle_prediction("t2", "sell", -5.0)
        acc = db.get_prediction_accuracy("m1")
        assert acc["accuracy"] == 0.0
        db.close()

    def test_insert_and_get_snapshot(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        db = ExecutionDB(tmp_path / "test.db")
        snapshot = {
            "snapshot_id": "snap1", "model_id": "m1", "strategy_id": "s1",
            "snapshot_at": "2026-01-01T00:00:00Z", "n_trades": 10,
            "n_settled": 5, "total_pnl": 1.5, "win_rate": 0.6,
            "avg_latency_ms": 5.0, "prediction_accuracy": 0.7,
            "data": {"total_fees": 0.5},
        }
        db.insert_snapshot(snapshot)
        timeline = db.get_timeline("m1")
        assert len(timeline) == 1
        assert timeline[0]["snapshot_id"] == "snap1"
        assert "data" in timeline[0]
        db.close()

    def test_timeline_ordering(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        db = ExecutionDB(tmp_path / "test.db")
        for i in range(3):
            db.insert_snapshot({
                "snapshot_id": f"s{i}", "model_id": "m1", "strategy_id": "s1",
                "snapshot_at": f"2026-01-0{i+1}T00:00:00Z",
                "data": {},
            })
        timeline = db.get_timeline("m1")
        assert len(timeline) == 3
        assert timeline[0]["snapshot_id"] == "s2"  # newest first
        db.close()

    def test_prediction_accuracy_empty(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        db = ExecutionDB(tmp_path / "test.db")
        acc = db.get_prediction_accuracy("nonexistent")
        assert acc["total"] == 0
        assert acc["accuracy"] == 0.0
        db.close()

    def test_multiple_models(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        db = ExecutionDB(tmp_path / "test.db")
        for model in ["m1", "m2"]:
            er = ExecutionResult(
                trade_id=f"t-{model}", strategy_id="s1", model_id=model,
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000, settled=True, realized_pnl=0.1,
            )
            db.insert_execution(er)
        m1 = db.get_execution_metrics("m1")
        m2 = db.get_execution_metrics("m2")
        assert m1["n_trades"] == 1
        assert m2["n_trades"] == 1
        db.close()
