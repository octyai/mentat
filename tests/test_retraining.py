# Tests for retraining queue (Phase 4 Step 3).
# Uses stateful in-memory mock backend (no SQLite / PosixPath).

from __future__ import annotations

import json
import threading
from typing import Any

import pytest

# Path is no longer needed but keep import for safety



# ---------------------------------------------------------------------------
# Stateful mock backend for RetrainingQueue tests
# ---------------------------------------------------------------------------


class _RetainMockBackend:
    """In-memory mock DatabaseBackend for RetrainingQueue tests."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        # mentat.retraining_requests keyed by request_id
        self._requests: dict[str, dict[str, Any]] = {}

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # INSERT retraining_requests
            if "retraining_requests" in s and s.startswith("insert"):
                (request_id, model_id, strategy_id, reason, status, priority,
                 created_at, approved_at, approved_by, completed_at, details) = params
                self._requests[request_id] = {
                    "request_id": request_id, "model_id": model_id,
                    "strategy_id": strategy_id, "reason": reason,
                    "status": status, "priority": priority,
                    "created_at": created_at, "approved_at": approved_at,
                    "approved_by": approved_by, "completed_at": completed_at,
                    "details": json.loads(details) if isinstance(details, str) else details,
                }
                return 1

            if "retraining_requests" in s and "update" in s:
                # SET status='approved' params: (approved_at, approved_by, request_id)
                if "set status='approved'" in s:
                    now, approved_by, request_id = params[0], params[1], params[2]
                    req = self._requests.get(request_id)
                    if req and req["status"] == "pending_approval":
                        req["status"] = "approved"
                        req["approved_at"] = now
                        req["approved_by"] = approved_by
                        return 1
                    return 0

                # SET status='completed' params: (completed_at, request_id)
                if "set status='completed'" in s:
                    now, request_id = params[0], params[1]
                    req = self._requests.get(request_id)
                    if req and req["status"] == "approved":
                        req["status"] = "completed"
                        req["completed_at"] = now
                        return 1
                    return 0

                # SET status='failed' params: (request_id,)
                if "set status='failed'" in s:
                    request_id = params[0]
                    req = self._requests.get(request_id)
                    if req and req["status"] in ("approved", "pending_approval"):
                        req["status"] = "failed"
                        return 1
                    return 0

                # SET status='rejected' params: (approved_by, request_id)
                if "set status='rejected'" in s:
                    approved_by, request_id = params[0], params[1]
                    req = self._requests.get(request_id)
                    if req and req["status"] == "pending_approval":
                        req["status"] = "rejected"
                        req["approved_by"] = approved_by
                        return 1
                    return 0

            # DELETE for retention purge
            if "retraining_requests" in s and "delete" in s:
                # WHERE status IN (...) AND created_at < cutoff
                before = len(self._requests)
                terminal = {"completed", "failed", "rejected"}
                cutoff = params[0] if params else None
                if cutoff:
                    self._requests = {
                        k: v for k, v in self._requests.items()
                        if not (v["status"] in terminal and v["created_at"] < cutoff)
                    }
                return before - len(self._requests)

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "retraining_requests" in s and "where request_id" in s:
                return self._requests.get(params[0])
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            rows = list(self._requests.values())
            p = list(params)
            # Handle combined status + model_id filter
            if "status=%s" in s and "model_id=%s" in s and len(p) >= 2:
                rows = [r for r in rows if r["status"] == p[0] and r["model_id"] == p[1]]
            elif "status=%s" in s and p:
                status = p[0]
                rows = [r for r in rows if r["status"] == status]
            elif "model_id=%s" in s and p:
                mid = p[0]
                rows = [r for r in rows if r["model_id"] == mid]
            rows.sort(key=lambda r: r["created_at"])
            return rows

    def close(self) -> None:
        self._closed = True


def _make_queue():
    from mentat.execution.retraining import RetrainingQueue
    return RetrainingQueue(_RetainMockBackend())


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
    def test_submit_and_get(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        got = q.get("r1")
        assert got is not None
        assert got["status"] == "pending_approval"
        q.close()

    def test_approve(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        assert q.approve("r1", "admin") is True
        got = q.get("r1")
        assert got["status"] == "approved"
        assert got["approved_by"] == "admin"
        q.close()

    def test_reject(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        assert q.reject("r1") is True
        got = q.get("r1")
        assert got["status"] == "rejected"
        q.close()

    def test_complete(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        q.approve("r1")
        assert q.complete("r1") is True
        got = q.get("r1")
        assert got["status"] == "completed"
        q.close()

    def test_cannot_approve_rejected(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        q.reject("r1")
        assert q.approve("r1") is False
        q.close()

    def test_cannot_complete_pending(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        assert q.complete("r1") is False  # must approve first
        q.close()

    def test_fail(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        req = RetrainingRequest(request_id="r1", model_id="m1", strategy_id="s1", reason="manual")
        q.submit(req)
        q.approve("r1")
        assert q.fail("r1") is True
        got = q.get("r1")
        assert got["status"] == "failed"
        q.close()

    def test_list_by_status(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        for i in range(3):
            req = RetrainingRequest(request_id=f"r{i}", model_id="m1", strategy_id="s1", reason="manual")
            q.submit(req)
        q.approve("r0")
        pending = q.list_requests(status="pending_approval")
        assert len(pending) == 2
        approved = q.list_requests(status="approved")
        assert len(approved) == 1
        q.close()

    def test_list_by_model(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
        q = _make_queue()
        for i, mid in enumerate(["m1", "m1", "m2"]):
            req = RetrainingRequest(request_id=f"r-{mid}-{i}", model_id=mid, strategy_id="s1", reason="manual")
            q.submit(req)
        results = q.list_requests(model_id="m1")
        assert len(results) == 2
        q.close()

    def test_get_nonexistent(self):
        from mentat.execution.retraining import RetrainingQueue
        q = _make_queue()
        assert q.get("nonexistent") is None
        q.close()


class TestMaybeTriggerRetraining:
    def test_no_alerts_no_request(self):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        q = _make_queue()
        result = maybe_trigger_retraining("m1", "s1", [], q)
        assert result is None
        q.close()

    def test_creates_request_on_alerts(self):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = _make_queue()
        alerts = [
            Alert(address="m1", alert_type="live_performance_drift", severity="critical", message="bad"),
        ]
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is not None
        assert result.status == "pending_approval"  # NEVER auto-runs
        assert result.reason == "performance_degradation"
        assert result.priority == "critical"
        q.close()

    def test_skips_duplicate(self):
        from mentat.execution.retraining import RetrainingQueue, RetrainingRequest, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = _make_queue()
        # First request
        alerts = [Alert(address="m1", alert_type="x", severity="warning", message="first")]
        maybe_trigger_retraining("m1", "s1", alerts, q)
        # Second request should be skipped
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is None
        q.close()

    def test_consecutive_loss_reason(self):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = _make_queue()
        alerts = [Alert(address="m1", alert_type="consecutive_losses", severity="critical", message="10 losses")]
        result = maybe_trigger_retraining("m1", "s1", alerts, q)
        assert result is not None
        assert result.reason == "consecutive_losses"
        q.close()

    def test_prediction_drift_reason(self):
        from mentat.execution.retraining import RetrainingQueue, maybe_trigger_retraining
        from mentat.polymarket.monitor import Alert
        q = _make_queue()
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
