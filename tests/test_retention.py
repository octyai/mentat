# Tests for mentat.api.retention (data retention policies and purge)

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from mentat.api.retention import RetentionManager, RetentionPolicy, RetentionResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Stateful mock backends for retention tests
# ---------------------------------------------------------------------------


class _RetentionExecMockBackend:
    """Stateful mock DatabaseBackend supporting the SQL patterns used by
    ExecutionDB and RetentionManager for execution/prediction/snapshot tables.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # keyed by trade_id
        self._executions: dict[str, dict[str, Any]] = {}
        # keyed by prediction_id
        self._predictions: dict[str, dict[str, Any]] = {}
        # keyed by snapshot_id
        self._snapshots: dict[str, dict[str, Any]] = {}
        # attributions keyed by trade_id
        self._attributions: dict[str, dict[str, Any]] = {}

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        s = sql.strip().lower()
        with self._lock:
            # INSERT INTO execution_results
            if "execution_results" in s and s.startswith("insert"):
                # (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at)
                cols_end = s.index("values")
                cols_part = sql[sql.lower().index("("):sql.lower().index("values")].strip()
                cols = [c.strip().strip("()") for c in cols_part.split(",")]
                row: dict[str, Any] = {}
                for i, col in enumerate(cols):
                    row[col.strip()] = params[i]
                trade_id = row.get("trade_id", params[0])
                self._executions[trade_id] = row
                return 1

            # DELETE FROM execution_results WHERE created_at < %s
            if "execution_results" in s and s.startswith("delete") and "created_at" in s:
                cutoff = params[0]
                to_delete = [k for k, v in self._executions.items()
                             if str(v.get("created_at", "")) < str(cutoff)]
                for k in to_delete:
                    del self._executions[k]
                return len(to_delete)

            # INSERT INTO prediction_records
            if "prediction_records" in s and s.startswith("insert"):
                # (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at)
                pred_id = params[0]
                self._predictions[pred_id] = {
                    "prediction_id": params[0],
                    "trade_id": params[1],
                    "strategy_id": params[2],
                    "model_id": params[3],
                    "predicted_score": params[4],
                    "predicted_direction": params[5],
                    "created_at": params[6],
                }
                return 1

            # DELETE FROM prediction_records WHERE created_at < %s
            if "prediction_records" in s and s.startswith("delete") and "created_at" in s:
                cutoff = params[0]
                to_delete = [k for k, v in self._predictions.items()
                             if str(v.get("created_at", "")) < str(cutoff)]
                for k in to_delete:
                    del self._predictions[k]
                return len(to_delete)

            # INSERT INTO model_performance_snapshots
            if "model_performance_snapshots" in s and s.startswith("insert"):
                # (snapshot_id, model_id, strategy_id, snapshot_at)
                snap_id = params[0]
                self._snapshots[snap_id] = {
                    "snapshot_id": params[0],
                    "model_id": params[1],
                    "strategy_id": params[2],
                    "snapshot_at": params[3],
                }
                return 1

            # DELETE FROM model_performance_snapshots WHERE snapshot_at < %s
            if "model_performance_snapshots" in s and s.startswith("delete") and "snapshot_at" in s:
                cutoff = params[0]
                to_delete = [k for k, v in self._snapshots.items()
                             if str(v.get("snapshot_at", "")) < str(cutoff)]
                for k in to_delete:
                    del self._snapshots[k]
                return len(to_delete)

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        s = sql.strip().lower()
        with self._lock:
            # SELECT COUNT(*) as cnt FROM prediction_records
            if "count(*)" in s and "prediction_records" in s:
                return {"cnt": len(self._predictions)}

            # SELECT prediction_id FROM prediction_records (single remaining)
            if "prediction_id" in s and "prediction_records" in s and "where" not in s:
                rows = list(self._predictions.values())
                return rows[0] if rows else None

            # SELECT COUNT(*) as cnt FROM model_performance_snapshots
            if "count(*)" in s and "model_performance_snapshots" in s:
                return {"cnt": len(self._snapshots)}

            # SELECT snapshot_id FROM model_performance_snapshots (single remaining)
            if "snapshot_id" in s and "model_performance_snapshots" in s and "where" not in s:
                rows = list(self._snapshots.values())
                return rows[0] if rows else None

            # SELECT ... FROM execution_results WHERE trade_id = %s
            if "execution_results" in s and "trade_id" in s and params:
                return self._executions.get(params[0])

        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        s = sql.strip().lower()
        with self._lock:
            if "execution_results" in s:
                rows = list(self._executions.values())
                if params:
                    # filter by model_id
                    if "model_id" in s:
                        model_id = params[0]
                        rows = [r for r in rows if r.get("model_id") == model_id]
                return rows

            if "prediction_records" in s:
                return list(self._predictions.values())

            if "trade_attributions" in s:
                return list(self._attributions.values())

        return []

    def close(self) -> None:
        pass


class _RetentionMonitorMockBackend:
    """Stateful mock for MonitorDB that also supports retention DELETE operations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._quality: list[dict[str, Any]] = []
        self._alerts: list[dict[str, Any]] = []
        self._next_alert_id = 1

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        s = sql.strip().lower()
        with self._lock:
            # INSERT INTO quality_history
            if "quality_history" in s and s.startswith("insert"):
                address, ts, score, grade, components_json = params
                self._quality.append({
                    "address": address, "timestamp": ts,
                    "score": score, "grade": grade,
                    "components_json": components_json,
                })
                return 1

            # DELETE FROM quality_history WHERE timestamp < %s
            if "quality_history" in s and s.startswith("delete"):
                cutoff = params[0]
                before = len(self._quality)
                self._quality = [r for r in self._quality
                                 if str(r["timestamp"]) >= str(cutoff)]
                return before - len(self._quality)

            # UPDATE alerts SET acknowledged = TRUE WHERE id = %s
            if "alerts" in s and "update" in s and "acknowledged" in s:
                alert_id = params[0]
                updated = 0
                for row in self._alerts:
                    if row["id"] == alert_id:
                        row["acknowledged"] = True
                        updated += 1
                return updated

            # DELETE FROM alerts WHERE timestamp < %s AND acknowledged
            if "alerts" in s and s.startswith("delete") and "acknowledged" in s:
                cutoff = params[0]
                before = len(self._alerts)
                self._alerts = [r for r in self._alerts
                                if not (str(r["timestamp"]) < str(cutoff) and r["acknowledged"])]
                return before - len(self._alerts)

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        s = sql.strip().lower()
        with self._lock:
            # INSERT INTO alerts ... RETURNING id
            if "alerts" in s and "insert" in s and "returning" in s:
                address, ts, alert_type, severity, message = params
                alert_id = self._next_alert_id
                self._next_alert_id += 1
                self._alerts.append({
                    "id": alert_id, "address": address, "timestamp": ts,
                    "alert_type": alert_type, "severity": severity,
                    "message": message, "acknowledged": False,
                })
                return {"id": alert_id}
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        s = sql.strip().lower()
        with self._lock:
            if "quality_history" in s:
                address = params[0] if params else None
                limit = int(params[1]) if len(params) > 1 else 100
                rows = self._quality
                if address is not None:
                    rows = [r for r in rows if r["address"] == address]
                rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
                return rows[:limit]

            if "alerts" in s and "select" in s:
                rows = list(self._alerts)
                params_list = list(params)
                idx = 0
                if "and address" in s:
                    rows = [r for r in rows if r["address"] == params_list[idx]]
                    idx += 1
                if "and timestamp >=" in s:
                    rows = [r for r in rows if r["timestamp"] >= params_list[idx]]
                    idx += 1
                limit = int(params_list[idx]) if idx < len(params_list) else 100
                rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
                return rows[:limit]

        return []

    def close(self) -> None:
        pass


class _RetentionRetainMockBackend:
    """Stateful mock for RetrainingQueue that supports retention DELETE.

    submit() params: (request_id, model_id, strategy_id, reason, status,
                      priority, created_at, approved_at, approved_by,
                      completed_at, details)  — 11 total
    approve() params: (approved_at, approved_by, request_id)
    complete() params: (completed_at, request_id)
    fail() params: (request_id,)
    reject() params: (approved_by, request_id)
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[str, dict[str, Any]] = {}

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        s = sql.strip().lower()
        with self._lock:
            # INSERT INTO retraining_requests (11 params)
            # (request_id, model_id, strategy_id, reason, status, priority,
            #  created_at, approved_at, approved_by, completed_at, details)
            if "retraining_requests" in s and s.startswith("insert"):
                (request_id, model_id, strategy_id, reason, status, priority,
                 created_at, approved_at, approved_by, completed_at, details) = params
                self._requests[request_id] = {
                    "request_id": request_id, "model_id": model_id,
                    "strategy_id": strategy_id, "reason": reason,
                    "status": status, "priority": priority,
                    "created_at": created_at, "approved_at": approved_at,
                    "approved_by": approved_by, "completed_at": completed_at,
                    "details": details,
                }
                return 1

            if "retraining_requests" in s and "update" in s:
                # Determine which SET clause applies by looking at what comes right after SET
                # SET status='approved' ... params: (approved_at, approved_by, request_id)
                if "set status='approved'" in s:
                    approved_at, approved_by, request_id = params[0], params[1], params[2]
                    row = self._requests.get(request_id)
                    if row and row.get("status") == "pending_approval":
                        row["status"] = "approved"
                        row["approved_at"] = approved_at
                        row["approved_by"] = approved_by
                        return 1
                    return 0

                # SET status='completed' ... params: (completed_at, request_id)
                if "set status='completed'" in s:
                    completed_at, request_id = params[0], params[1]
                    row = self._requests.get(request_id)
                    if row and row.get("status") == "approved":
                        row["status"] = "completed"
                        row["completed_at"] = completed_at
                        return 1
                    return 0

                # SET status='failed' ... params: (request_id,)
                if "set status='failed'" in s:
                    request_id = params[0]
                    row = self._requests.get(request_id)
                    if row and row.get("status") in ("approved", "pending_approval"):
                        row["status"] = "failed"
                        return 1
                    return 0

                # SET status='rejected' ... params: (approved_by, request_id)
                if "set status='rejected'" in s:
                    approved_by, request_id = params[0], params[1]
                    row = self._requests.get(request_id)
                    if row and row.get("status") == "pending_approval":
                        row["status"] = "rejected"
                        row["approved_by"] = approved_by
                        return 1
                    return 0

            # DELETE ... WHERE created_at < %s AND status IN (...)
            if "retraining_requests" in s and s.startswith("delete") and "created_at" in s:
                cutoff = params[0]
                purge_statuses = {"completed", "failed", "rejected"}
                to_delete = [
                    k for k, v in self._requests.items()
                    if str(v.get("created_at", "")) < str(cutoff)
                    and v.get("status") in purge_statuses
                ]
                for k in to_delete:
                    del self._requests[k]
                return len(to_delete)

        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        s = sql.strip().lower()
        with self._lock:
            if "retraining_requests" in s and "where" in s and params:
                return self._requests.get(params[0])
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        s = sql.strip().lower()
        with self._lock:
            if "retraining_requests" in s:
                rows = list(self._requests.values())
                if "status" in s and params:
                    status = params[0]
                    rows = [r for r in rows if r.get("status") == status]
                return rows
        return []

    def close(self) -> None:
        pass


def _make_execution_db() -> Any:
    """Create an ExecutionDB backed by a stateful retention mock."""
    from mentat.execution.db import ExecutionDB
    return ExecutionDB(_RetentionExecMockBackend())


def _make_monitor_db() -> Any:
    """Create a MonitorDB backed by a stateful retention mock."""
    from mentat.polymarket.monitor_db import MonitorDB
    return MonitorDB(_RetentionMonitorMockBackend())


def _make_retraining_queue() -> Any:
    """Create a RetrainingQueue backed by a stateful retention mock."""
    from mentat.execution.retraining import RetrainingQueue
    return RetrainingQueue(_RetentionRetainMockBackend())


# ---------------------------------------------------------------------------
# RetentionPolicy unit tests
# ---------------------------------------------------------------------------


def test_retention_policy_defaults() -> None:
    """Default TTL values match spec: jobs=90, executions=180, alerts=60, etc."""
    mgr = RetentionManager()
    expected = {
        "jobs": 90,
        "executions": 180,
        "alerts": 60,
        "snapshots": 365,
        "predictions": 180,
        "retraining": 180,
        "quality_history": 90,
    }
    for name, ttl in expected.items():
        policy = mgr.get_policy(name)
        assert policy is not None, f"Missing policy: {name}"
        assert policy.ttl_days == ttl, f"Policy {name}: expected {ttl}, got {policy.ttl_days}"
        assert policy.enabled is True


def test_retention_policy_cutoff() -> None:
    """cutoff_iso() produces a timestamp approximately ttl_days in the past."""
    policy = RetentionPolicy(name="test", ttl_days=30)
    cutoff_str = policy.cutoff_iso()
    cutoff_dt = datetime.fromisoformat(cutoff_str)
    expected = datetime.now(timezone.utc) - timedelta(days=30)
    # Within 5 seconds is close enough
    assert abs((cutoff_dt - expected).total_seconds()) < 5


def test_retention_policy_to_dict() -> None:
    """to_dict() returns all expected keys with correct types."""
    policy = RetentionPolicy(name="mytest", ttl_days=45, enabled=False)
    d = policy.to_dict()
    assert d["name"] == "mytest"
    assert d["ttl_days"] == 45
    assert d["enabled"] is False
    assert "cutoff" in d
    # Cutoff should be parseable ISO
    datetime.fromisoformat(d["cutoff"])


# ---------------------------------------------------------------------------
# RetentionManager tests
# ---------------------------------------------------------------------------


def test_retention_manager_get_policies() -> None:
    """get_policies() returns all 7 policies."""
    mgr = RetentionManager()
    policies = mgr.get_policies()
    assert len(policies) == 7
    names = {p["name"] for p in policies}
    assert names == {"jobs", "executions", "alerts", "snapshots", "predictions", "retraining", "quality_history"}


def test_retention_manager_update_policy() -> None:
    """update_policy() changes TTL and enabled state."""
    mgr = RetentionManager()
    result = mgr.update_policy("jobs", ttl_days=30, enabled=False)
    assert result is not None
    assert result["ttl_days"] == 30
    assert result["enabled"] is False
    # Verify it persisted in the manager
    policy = mgr.get_policy("jobs")
    assert policy is not None
    assert policy.ttl_days == 30
    assert policy.enabled is False


def test_retention_manager_update_missing() -> None:
    """update_policy() returns None for unknown policy name."""
    mgr = RetentionManager()
    result = mgr.update_policy("nonexistent_policy", ttl_days=10)
    assert result is None


# ---------------------------------------------------------------------------
# Purge: JobStore
# ---------------------------------------------------------------------------


def test_retention_purge_job_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Purge removes old JobStore records but keeps recent ones."""
    from mentat.api.job_store import JobStore

    monkeypatch.setenv("TEST_RET_JOBS", str(tmp_path / "ret_jobs.json"))
    store = JobStore(name="ret_test", env_var="TEST_RET_JOBS")

    # Old record (well before the 90-day default cutoff)
    store.insert("old1", {"created_at": "2020-01-01T00:00:00+00:00", "label": "old"})
    store.insert("old2", {"created_at": "2020-06-15T00:00:00+00:00", "label": "old"})
    # Recent record (within TTL)
    now_iso = datetime.now(timezone.utc).isoformat()
    store.insert("new1", {"created_at": now_iso, "label": "new"})

    mgr = RetentionManager()
    result = mgr.purge_job_store(store)

    assert result.policy_name == "jobs"
    assert result.records_purged == 2
    assert result.error is None
    assert result.duration_ms >= 0
    assert store.get("old1") is None
    assert store.get("old2") is None
    assert store.get("new1") is not None


# ---------------------------------------------------------------------------
# Purge: ExecutionDB tables
# ---------------------------------------------------------------------------


def test_retention_purge_executions() -> None:
    """Purge removes old execution_results but keeps recent ones."""
    db = _make_execution_db()
    # Insert old record
    db._backend.execute(
        "INSERT INTO execution_results (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        ("t_old", "s1", "m1", "poly", "buy", 0.5, 10, 0.01, 1000, "2020-01-01T00:00:00"),
    )
    # Insert recent record
    db._backend.execute(
        "INSERT INTO execution_results (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        ("t_new", "s1", "m1", "poly", "buy", 0.5, 10, 0.01, 2000, datetime.now(timezone.utc).isoformat()),
    )

    mgr = RetentionManager()
    result = mgr.purge_executions(db)

    assert result.policy_name == "executions"
    assert result.records_purged == 1
    assert result.error is None
    # Verify old is gone, new remains
    assert db.get_execution("t_old") is None
    assert db.get_execution("t_new") is not None
    db.close()


def test_retention_purge_predictions() -> None:
    """Purge removes old prediction_records but keeps recent ones."""
    db = _make_execution_db()
    db._backend.execute(
        "INSERT INTO prediction_records (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        ("p_old", "t1", "s1", "m1", 0.8, "buy", "2020-01-01T00:00:00"),
    )
    db._backend.execute(
        "INSERT INTO prediction_records (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        ("p_new", "t2", "s1", "m1", 0.9, "sell", datetime.now(timezone.utc).isoformat()),
    )

    mgr = RetentionManager()
    result = mgr.purge_predictions(db)

    assert result.policy_name == "predictions"
    assert result.records_purged == 1
    assert result.error is None
    # Verify
    row = db._backend.fetch_one("SELECT COUNT(*) as cnt FROM prediction_records")
    assert row["cnt"] == 1
    remaining = db._backend.fetch_one("SELECT prediction_id FROM prediction_records")
    assert remaining["prediction_id"] == "p_new"
    db.close()


def test_retention_purge_snapshots() -> None:
    """Purge removes old model_performance_snapshots but keeps recent ones."""
    db = _make_execution_db()
    db._backend.execute(
        "INSERT INTO model_performance_snapshots (snapshot_id, model_id, strategy_id, snapshot_at) VALUES (%s, %s, %s, %s)",
        ("snap_old", "m1", "s1", "2020-01-01T00:00:00"),
    )
    db._backend.execute(
        "INSERT INTO model_performance_snapshots (snapshot_id, model_id, strategy_id, snapshot_at) VALUES (%s, %s, %s, %s)",
        ("snap_new", "m1", "s1", datetime.now(timezone.utc).isoformat()),
    )

    mgr = RetentionManager()
    result = mgr.purge_snapshots(db)

    assert result.policy_name == "snapshots"
    assert result.records_purged == 1
    assert result.error is None
    # Verify
    row = db._backend.fetch_one("SELECT COUNT(*) as cnt FROM model_performance_snapshots")
    assert row["cnt"] == 1
    remaining = db._backend.fetch_one("SELECT snapshot_id FROM model_performance_snapshots")
    assert remaining["snapshot_id"] == "snap_new"
    db.close()


# ---------------------------------------------------------------------------
# Purge: MonitorDB tables
# ---------------------------------------------------------------------------


def test_retention_purge_alerts() -> None:
    """Purge removes old acknowledged alerts but keeps unacknowledged and recent ones."""
    db = _make_monitor_db()

    # Old acknowledged alert (should be purged)
    db.record_alert("addr1", "drift", "warning", "old alert", timestamp="2020-01-01T00:00:00+00:00")
    # Need to acknowledge it
    alerts = db.get_alerts(address="addr1")
    db.acknowledge_alert(alerts[0]["id"])

    # Old UNacknowledged alert (should NOT be purged -- only acknowledged ones are purged)
    db.record_alert("addr2", "drift", "warning", "old unacked", timestamp="2020-01-02T00:00:00+00:00")

    # Recent acknowledged alert (should NOT be purged -- within TTL)
    db.record_alert("addr3", "loss", "critical", "recent alert", timestamp=datetime.now(timezone.utc).isoformat())
    recent_alerts = db.get_alerts(address="addr3")
    db.acknowledge_alert(recent_alerts[0]["id"])

    mgr = RetentionManager()
    result = mgr.purge_alerts(db)

    assert result.policy_name == "alerts"
    assert result.records_purged == 1
    assert result.error is None

    # Old unacked should still exist
    remaining = db.get_alerts(address="addr2")
    assert len(remaining) == 1
    # Recent acked should still exist
    remaining_recent = db.get_alerts(address="addr3")
    assert len(remaining_recent) == 1
    db.close()


def test_retention_purge_quality_history() -> None:
    """Purge removes old quality_history records but keeps recent ones."""
    db = _make_monitor_db()

    # Old quality record
    db.record_quality("addr1", 0.8, "A", {"edge": 0.05}, timestamp="2020-01-01T00:00:00+00:00")
    # Recent quality record
    db.record_quality("addr1", 0.9, "A+", {"edge": 0.07}, timestamp=datetime.now(timezone.utc).isoformat())

    mgr = RetentionManager()
    result = mgr.purge_quality_history(db)

    assert result.policy_name == "quality_history"
    assert result.records_purged == 1
    assert result.error is None
    # Only recent should remain
    history = db.get_quality_history("addr1")
    assert len(history) == 1
    assert history[0]["grade"] == "A+"
    db.close()


# ---------------------------------------------------------------------------
# Purge: RetrainingQueue
# ---------------------------------------------------------------------------


def test_retention_purge_retraining() -> None:
    """Purge removes old completed/failed/rejected requests but keeps pending ones."""
    from mentat.execution.retraining import RetrainingRequest

    queue = _make_retraining_queue()

    # Old completed request (should be purged)
    req_old = RetrainingRequest(
        request_id="r_old_completed",
        model_id="m1",
        strategy_id="s1",
        reason="manual",
        status="pending_approval",
        created_at="2020-01-01T00:00:00+00:00",
    )
    queue.submit(req_old)
    queue.approve("r_old_completed")
    queue.complete("r_old_completed")

    # Old failed request (should be purged)
    req_old_fail = RetrainingRequest(
        request_id="r_old_failed",
        model_id="m1",
        strategy_id="s1",
        reason="drift",
        status="pending_approval",
        created_at="2020-01-02T00:00:00+00:00",
    )
    queue.submit(req_old_fail)
    queue.fail("r_old_failed")

    # Old pending request (should NOT be purged -- only completed/failed/rejected)
    req_old_pending = RetrainingRequest(
        request_id="r_old_pending",
        model_id="m1",
        strategy_id="s1",
        reason="manual",
        status="pending_approval",
        created_at="2020-01-03T00:00:00+00:00",
    )
    queue.submit(req_old_pending)

    # Recent completed request (should NOT be purged -- within TTL)
    req_new = RetrainingRequest(
        request_id="r_new_completed",
        model_id="m1",
        strategy_id="s1",
        reason="manual",
        status="pending_approval",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    queue.submit(req_new)
    queue.approve("r_new_completed")
    queue.complete("r_new_completed")

    mgr = RetentionManager()
    result = mgr.purge_retraining(queue)

    assert result.policy_name == "retraining"
    assert result.records_purged == 2  # r_old_completed + r_old_failed
    assert result.error is None

    # Old pending should still exist
    assert queue.get("r_old_pending") is not None
    # Recent completed should still exist
    assert queue.get("r_new_completed") is not None
    # Old completed/failed should be gone
    assert queue.get("r_old_completed") is None
    assert queue.get("r_old_failed") is None
    queue.close()


# ---------------------------------------------------------------------------
# purge_all integration
# ---------------------------------------------------------------------------


def test_retention_purge_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """purge_all runs across multiple stores and aggregates results."""
    from mentat.api.job_store import JobStore
    from mentat.execution.retraining import RetrainingRequest

    # -- JobStore --
    monkeypatch.setenv("TEST_PURGE_ALL_JOBS", str(tmp_path / "purge_all_jobs.json"))
    store = JobStore(name="purge_all", env_var="TEST_PURGE_ALL_JOBS")
    store.insert("j_old", {"created_at": "2020-01-01T00:00:00+00:00", "v": 1})
    store.insert("j_new", {"created_at": datetime.now(timezone.utc).isoformat(), "v": 2})

    # -- ExecutionDB --
    exec_db = _make_execution_db()
    exec_db._backend.execute(
        "INSERT INTO execution_results (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        ("t_old", "s1", "m1", "poly", "buy", 0.5, 10, 0.01, 1000, "2020-01-01T00:00:00"),
    )
    exec_db._backend.execute(
        "INSERT INTO prediction_records (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        ("p_old", "t1", "s1", "m1", 0.8, "buy", "2020-01-01T00:00:00"),
    )
    exec_db._backend.execute(
        "INSERT INTO model_performance_snapshots (snapshot_id, model_id, strategy_id, snapshot_at) VALUES (%s, %s, %s, %s)",
        ("snap_old", "m1", "s1", "2020-01-01T00:00:00"),
    )

    # -- MonitorDB --
    mon_db = _make_monitor_db()
    mon_db.record_alert("a1", "drift", "warning", "old alert", timestamp="2020-01-01T00:00:00+00:00")
    old_alerts = mon_db.get_alerts(address="a1")
    mon_db.acknowledge_alert(old_alerts[0]["id"])
    mon_db.record_quality("a1", 0.8, "A", {"e": 0.05}, timestamp="2020-01-01T00:00:00+00:00")

    # -- RetrainingQueue --
    retrain_q = _make_retraining_queue()
    req = RetrainingRequest(
        request_id="r_old",
        model_id="m1",
        strategy_id="s1",
        reason="manual",
        created_at="2020-01-01T00:00:00+00:00",
    )
    retrain_q.submit(req)
    retrain_q.approve("r_old")
    retrain_q.complete("r_old")

    # -- Run purge_all --
    mgr = RetentionManager()
    results = mgr.purge_all(
        job_stores=[store],
        execution_db=exec_db,
        monitor_db=mon_db,
        retraining_queue=retrain_q,
    )

    # Should have 7 result entries: 1 jobs + 3 exec + 2 monitor + 1 retraining
    assert len(results) == 7
    total = sum(r["records_purged"] for r in results)
    # 1 old job + 1 exec + 1 pred + 1 snap + 1 alert + 1 quality + 1 retraining = 7
    assert total == 7

    # All errors should be None
    for r in results:
        assert r.get("error") is None, f"Error in {r['policy_name']}: {r.get('error')}"

    # History should reflect the purge
    history = mgr.get_history()
    assert len(history) == 7

    # Cleanup
    exec_db.close()
    mon_db.close()
    retrain_q.close()
