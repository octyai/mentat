# Tests for execution drift detectors (Phase 4 Step 3).

from __future__ import annotations

from pathlib import Path

import pytest


class TestLivePerformanceDriftDetector:
    def test_no_trades_no_alert(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.drift_detector import LivePerformanceDriftDetector
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        detector = LivePerformanceDriftDetector()
        alerts = detector.check("m1", db, config, {"net_pnl": 100})
        assert len(alerts) == 0
        db.close()

    def test_critical_drift(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.drift_detector import LivePerformanceDriftDetector
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        for i in range(25):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
                settled=True, realized_pnl=-1.0,
            )
            db.insert_execution(er)
        detector = LivePerformanceDriftDetector()
        alerts = detector.check("m1", db, config, {"net_pnl": 100.0})
        critical = [a for a in alerts if a.severity == "critical"]
        assert len(critical) >= 1
        db.close()

    def test_warning_drift(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.drift_detector import LivePerformanceDriftDetector
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        for i in range(25):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
                settled=True, realized_pnl=2.0,  # 50 total, ratio = 0.5
            )
            db.insert_execution(er)
        detector = LivePerformanceDriftDetector()
        alerts = detector.check("m1", db, config, {"net_pnl": 100.0})
        assert any(a.severity == "warning" for a in alerts)
        db.close()

    def test_consecutive_losses(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.drift_detector import LivePerformanceDriftDetector
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        for i in range(25):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
                settled=True, realized_pnl=-0.1,  # all losses
            )
            db.insert_execution(er)
        detector = LivePerformanceDriftDetector()
        alerts = detector.check("m1", db, config, {"net_pnl": 100.0})
        assert any("consecutive" in a.message.lower() for a in alerts)
        db.close()


class TestPredictionAccuracyDriftDetector:
    def test_no_settled_no_alert(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.drift_detector import PredictionAccuracyDriftDetector
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        detector = PredictionAccuracyDriftDetector()
        alerts = detector.check("m1", db, config)
        assert len(alerts) == 0
        db.close()

    def test_low_accuracy_alert(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import PredictionRecord
        from mentat.execution.drift_detector import PredictionAccuracyDriftDetector
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        # Insert 30 predictions, mostly wrong
        for i in range(30):
            pr = PredictionRecord(
                prediction_id=f"p{i}", trade_id=f"t{i}",
                strategy_id="s1", model_id="m1",
                predicted_score=0.7, predicted_direction="buy",
                actual_direction="sell" if i < 25 else "buy",
                actual_pnl=-1.0 if i < 25 else 1.0,
                correct=i >= 25,
            )
            db.insert_prediction(pr)
        detector = PredictionAccuracyDriftDetector()
        alerts = detector.check("m1", db, config)
        assert len(alerts) >= 1
        assert "accuracy" in alerts[0].message.lower()
        db.close()


class TestRunExecutionMonitorCheck:
    def test_combined_check(self, tmp_path: Path):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult
        from mentat.execution.drift_detector import run_execution_monitor_check
        from mentat.polymarket.monitor import MonitorConfig
        db = ExecutionDB(tmp_path / "test.db")
        config = MonitorConfig()
        for i in range(25):
            er = ExecutionResult(
                trade_id=f"t{i}", strategy_id="s1", model_id="m1",
                venue="poly", side="buy", price=0.5, size=1.0,
                fee=0.01, timestamp_ms=1000 + i,
                settled=True, realized_pnl=-0.5,
            )
            db.insert_execution(er)
        alerts = run_execution_monitor_check("m1", db, config, {"net_pnl": 100.0})
        assert len(alerts) >= 1
        db.close()
