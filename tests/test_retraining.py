# Tests for retraining queue (Phase 4 Step 3).

from __future__ import annotations

from pathlib import Path

import pytest


class TestRetrainingRequest:
    def test_to_dict(self):
        from mentat.execution.retraining import RetrainingRequest
        req = RetrainingRequest(
            request_id="r1", model_id="m1", strategy_id="s1",
            reason="performance_degradation",
        )
        d = req.to_dict()
        assert d["request_id"] == "r1"
        assert d["status"] == "pending_approval"

    def test_from_dict(self):
        from mentat.execution.retraining import RetrainingRequest
        data = {"request_id": "r2", "model_id": "m2", "strategy_id": "s2", "reason": "manual"}
        req = RetrainingRequest.from_dict(data)
        assert req.model_id == "m2"


class TestRetrainingQueue:
    def test_submit_and_get(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        got = q.get("r1")
        assert got is not None
        assert got["status"] == "pending_approval"
        q.close()

    def test_approve(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        assert q.approve("r1", "admin") is True
        got = q.get("r1")
        assert got["status"] == "approved"
        assert got["approved_by"] == "admin"
        q.close()

    def test_reject(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        assert q.reject("r1") is True
        got = q.get("r1")
        assert got["status"] == "rejected"
        q.close()

    def test_complete(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        q.approve("r1")
        assert q.complete("r1") is True
        got = q.get("r1")
        assert got["status"] == "completed"
        q.close()

    def test_cannot_approve_rejected(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        q.reject("r1")
        assert q.approve("r1") is False
        q.close()

    def test_cannot_complete_pending(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        assert q.complete("r1") is False  # must approve first
        q.close()

    def test_fail(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        q.approve("r1")
        assert q.fail("r1") is True
        got = q.get("r1")
        assert got["status"] == "failed"
        q.close()

    def test_list_by_status(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        for i in range(3):
            req = RetrainingRequest(request_id=f"r{i}", model_id="m1", strategy_id="s1", reason="manual")
            q.submit(req)
        q.approve("r0")
        pending = q.list_requests(status="pending_approval")
        assert len(pending) == 2
        approved = q.list_requests(status="approved")
        assert len(approved) == 1
        q.close()

    def test_list_by_model(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = RetrainingQueue(tmp_path / "retrain.db")
        for i, mid in enumerate(["m1", "m1", "m2"]):
            req = RetrainingRequest(request_id=f"r-{mid}-{i}", model_id=mid, strategy_id="s1", reason="manual")
            q.submit(req)
        results = q.list_requests(model_id="m1")
        assert len(results) == 2
        q.close()

    def test_get_nonexistent(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue
        q = RetrainingQueue(tmp_path / "retrain.db")
        assert q.get("nonexistent") is None
        q.close()


class TestMaybeTriggerRetraining:
    def test_no_alerts_no_request(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        q = RetrainingQueue(tmp_path / "retrain.db")
        result = maybe_trigger_retraining("m1", "s1", [], q)
        assert result is None
        q.close()

    def test_creates_request_on_alerts(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = RetrainingQueue(tmp_path / "retrain.db")
        alerts = [
            Alert(address="m1", alert_type="live_performance_drift", severity="critical", message="bad"),
        ]
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is not None
        assert result.status == "pending_approval"  # NEVER auto-runs
        assert result.reason == "performance_degradation"
        assert result.priority == "critical"
        q.close()

    def test_skips_duplicate(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = RetrainingQueue(tmp_path / "retrain.db")
        # First request
        alerts = [Alert(address="m1", alert_type="x", severity="warning", message="first")]
        maybe_trigger_retraining("m1", "s1", alerts, q)
        # Second request should be skipped
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is None
        q.close()

    def test_consecutive_loss_reason(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = RetrainingQueue(tmp_path / "retrain.db")
        alerts = [Alert(address="m1", alert_type="consecutive_losses", severity="critical", message="10 losses")]
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is not None
        assert result.reason == "consecutive_losses"
        q.close()

    def test_prediction_drift_reason(self, tmp_path: Path):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = RetrainingQueue(tmp_path / "retrain.db")
        alerts = [Alert(address="m1", alert_type="prediction_accuracy_drift", severity="warning", message="low acc")]
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is not None
        assert result.reason == "prediction_drift"
        q.close()


class TestMonitorConfigExtension:
    def test_new_fields_exist(self):
        from mentat.polymarket.monitor import MonitorConfig
        config = MonitorConfig()
        assert hasattr(config, "min_prediction_accuracy")
        assert hasattr(config, "performance_ratio_warning")
        assert hasattr(config, "performance_ratio_critical")
        assert hasattr(config, "retraining_min_trades")
        assert hasattr(config, "consecutive_loss_limit")

    def test_defaults(self):
        from mentat.polymarket.monitor import MonitorConfig
        config = MonitorConfig()
        assert config.min_prediction_accuracy == 0.45
        assert config.performance_ratio_warning == 0.6
        assert config.performance_ratio_critical == 0.3
        assert config.retraining_min_trades == 20
        assert config.consecutive_loss_limit == 10

    def test_to_dict_includes_new_fields(self):
        from mentat.polymarket.monitor import MonitorConfig
        d = MonitorConfig().to_dict()
        assert "min_prediction_accuracy" in d
        assert "retraining_min_trades" in d
