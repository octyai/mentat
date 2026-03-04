# Tests for execution tracker (Phase 4 Step 3).

from __future__ import annotations

from pathlib import Path

import pytest


class TestLiveVsBacktestComparison:
    def test_to_dict(self):
        from mentat.execution.tracker import LiveVsBacktestComparison
        comp = LiveVsBacktestComparison(
            model_id="m1", live_metrics={}, backtest_metrics={},
            performance_ratio=0.8, degradation_severity="none",
        )
        d = comp.to_dict()
        assert d["performance_ratio"] == 0.8
        assert d["degradation_severity"] == "none"


class TestCompare:
    def test_no_degradation(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.tracker import compare_live_vs_backtest
        db = ExecutionDB(tmp_path / "test.db")
        for i in range(10):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
                settled=True, realized_pnl=1.0,
            )
            db.insert_execution(er)
        backtest = {"net_pnl": 10.0, "win_rate": 1.0}
        result = compare_live_vs_backtest(db, "m1", backtest)
        assert result.performance_ratio == 1.0
        assert result.degradation_severity == "none"
        db.close()

    def test_severe_degradation(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.tracker import compare_live_vs_backtest
        db = ExecutionDB(tmp_path / "test.db")
        er = ExecutionResult(
            trade_id="t1", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.5, size=1.0,
            fee=0.01, timestamp_ms=1000,
            settled=True, realized_pnl=-5.0,
        )
        db.insert_execution(er)
        backtest = {"net_pnl": 100.0, "win_rate": 0.7}
        result = compare_live_vs_backtest(db, "m1", backtest)
        assert result.degradation_severity == "severe"
        db.close()

    def test_zero_backtest(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.tracker import compare_live_vs_backtest
        db = ExecutionDB(tmp_path / "test.db")
        backtest = {"net_pnl": 0.0}
        result = compare_live_vs_backtest(db, "m1", backtest)
        assert result.performance_ratio == 1.0  # both zero
        db.close()

    def test_mild_degradation(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.tracker import compare_live_vs_backtest
        db = ExecutionDB(tmp_path / "test.db")
        er = ExecutionResult(
            trade_id="t1", strategy_id="s1", model_id="m1",
            venue="poly", side="buy", price=0.5, size=1.0,
            fee=0.01, timestamp_ms=1000,
            settled=True, realized_pnl=6.0,
        )
        db.insert_execution(er)
        backtest = {"net_pnl": 10.0}
        result = compare_live_vs_backtest(db, "m1", backtest)
        assert result.degradation_severity == "mild"
        db.close()


class TestBuildSnapshot:
    def test_snapshot(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.tracker import build_performance_snapshot
        db = ExecutionDB(tmp_path / "test.db")
        for i in range(5):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
                settled=True, realized_pnl=0.1,
            )
            db.insert_execution(er)
        snap = build_performance_snapshot(db, "m1", "s1")
        assert snap["model_id"] == "m1"
        assert snap["n_trades"] == 5
        assert snap["snapshot_id"]
        # Verify it was saved
        timeline = db.get_timeline("m1")
        assert len(timeline) == 1
        db.close()

    def test_snapshot_empty(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.tracker import build_performance_snapshot
        db = ExecutionDB(tmp_path / "test.db")
        snap = build_performance_snapshot(db, "no_model")
        assert snap["n_trades"] == 0
        db.close()
