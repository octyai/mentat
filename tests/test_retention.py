# Tests for mentat.api.retention (data retention policies and purge)

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from mentat.api.retention import RetentionManager, RetentionPolicy, RetentionResult

logger = logging.getLogger(__name__)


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


def _make_execution_db(tmp_path: Path) -> Any:
    """Create an ExecutionDB at a temp path."""
    from mentat.execution.db import ExecutionDB
    return ExecutionDB(str(tmp_path / "exec_test.db"))


def test_retention_purge_executions(tmp_path: Path) -> None:
    """Purge removes old execution_results but keeps recent ones."""
    db = _make_execution_db(tmp_path)
    conn = db._get_conn()
    try:
        # Insert old record
        conn.execute(
            "INSERT INTO execution_results (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("t_old", "s1", "m1", "poly", "buy", 0.5, 10, 0.01, 1000, "2020-01-01T00:00:00"),
        )
        # Insert recent record
        conn.execute(
            "INSERT INTO execution_results (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("t_new", "s1", "m1", "poly", "buy", 0.5, 10, 0.01, 2000, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        db._return_conn(conn)

    mgr = RetentionManager()
    result = mgr.purge_executions(db)

    assert result.policy_name == "executions"
    assert result.records_purged == 1
    assert result.error is None
    # Verify old is gone, new remains
    assert db.get_execution("t_old") is None
    assert db.get_execution("t_new") is not None
    db.close()


def test_retention_purge_predictions(tmp_path: Path) -> None:
    """Purge removes old prediction_records but keeps recent ones."""
    db = _make_execution_db(tmp_path)
    conn = db._get_conn()
    try:
        conn.execute(
            "INSERT INTO prediction_records (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("p_old", "t1", "s1", "m1", 0.8, "buy", "2020-01-01T00:00:00"),
        )
        conn.execute(
            "INSERT INTO prediction_records (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("p_new", "t2", "s1", "m1", 0.9, "sell", datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        db._return_conn(conn)

    mgr = RetentionManager()
    result = mgr.purge_predictions(db)

    assert result.policy_name == "predictions"
    assert result.records_purged == 1
    assert result.error is None
    # Verify
    conn = db._get_conn()
    try:
        row = conn.execute("SELECT COUNT(*) as cnt FROM prediction_records").fetchone()
        assert row["cnt"] == 1
        remaining = conn.execute("SELECT prediction_id FROM prediction_records").fetchone()
        assert remaining["prediction_id"] == "p_new"
    finally:
        db._return_conn(conn)
    db.close()


def test_retention_purge_snapshots(tmp_path: Path) -> None:
    """Purge removes old model_performance_snapshots but keeps recent ones."""
    db = _make_execution_db(tmp_path)
    conn = db._get_conn()
    try:
        conn.execute(
            "INSERT INTO model_performance_snapshots (snapshot_id, model_id, strategy_id, snapshot_at) VALUES (?, ?, ?, ?)",
            ("snap_old", "m1", "s1", "2020-01-01T00:00:00"),
        )
        conn.execute(
            "INSERT INTO model_performance_snapshots (snapshot_id, model_id, strategy_id, snapshot_at) VALUES (?, ?, ?, ?)",
            ("snap_new", "m1", "s1", datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        db._return_conn(conn)

    mgr = RetentionManager()
    result = mgr.purge_snapshots(db)

    assert result.policy_name == "snapshots"
    assert result.records_purged == 1
    assert result.error is None
    # Verify
    conn = db._get_conn()
    try:
        row = conn.execute("SELECT COUNT(*) as cnt FROM model_performance_snapshots").fetchone()
        assert row["cnt"] == 1
        remaining = conn.execute("SELECT snapshot_id FROM model_performance_snapshots").fetchone()
        assert remaining["snapshot_id"] == "snap_new"
    finally:
        db._return_conn(conn)
    db.close()


# ---------------------------------------------------------------------------
# Purge: MonitorDB tables
# ---------------------------------------------------------------------------


def _make_monitor_db(tmp_path: Path) -> Any:
    """Create a MonitorDB at a temp path."""
    from mentat.polymarket.monitor_db import MonitorDB
    return MonitorDB(str(tmp_path / "monitor_test.db"))


def test_retention_purge_alerts(tmp_path: Path) -> None:
    """Purge removes old acknowledged alerts but keeps unacknowledged and recent ones."""
    db = _make_monitor_db(tmp_path)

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


def test_retention_purge_quality_history(tmp_path: Path) -> None:
    """Purge removes old quality_history records but keeps recent ones."""
    db = _make_monitor_db(tmp_path)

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


def test_retention_purge_retraining(tmp_path: Path) -> None:
    """Purge removes old completed/failed/rejected requests but keeps pending ones."""
    from mentat.execution.retraining import RetrainingQueue, RetrainingRequest

    queue = RetrainingQueue(str(tmp_path / "retrain_test.db"))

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
    from mentat.execution.db import ExecutionDB
    from mentat.execution.retraining import RetrainingQueue, RetrainingRequest
    from mentat.polymarket.monitor_db import MonitorDB

    # -- JobStore --
    monkeypatch.setenv("TEST_PURGE_ALL_JOBS", str(tmp_path / "purge_all_jobs.json"))
    store = JobStore(name="purge_all", env_var="TEST_PURGE_ALL_JOBS")
    store.insert("j_old", {"created_at": "2020-01-01T00:00:00+00:00", "v": 1})
    store.insert("j_new", {"created_at": datetime.now(timezone.utc).isoformat(), "v": 2})

    # -- ExecutionDB --
    exec_db = ExecutionDB(str(tmp_path / "purge_all_exec.db"))
    conn = exec_db._get_conn()
    try:
        conn.execute(
            "INSERT INTO execution_results (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("t_old", "s1", "m1", "poly", "buy", 0.5, 10, 0.01, 1000, "2020-01-01T00:00:00"),
        )
        conn.execute(
            "INSERT INTO prediction_records (prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("p_old", "t1", "s1", "m1", 0.8, "buy", "2020-01-01T00:00:00"),
        )
        conn.execute(
            "INSERT INTO model_performance_snapshots (snapshot_id, model_id, strategy_id, snapshot_at) VALUES (?, ?, ?, ?)",
            ("snap_old", "m1", "s1", "2020-01-01T00:00:00"),
        )
        conn.commit()
    finally:
        exec_db._return_conn(conn)

    # -- MonitorDB --
    mon_db = MonitorDB(str(tmp_path / "purge_all_monitor.db"))
    mon_db.record_alert("a1", "drift", "warning", "old alert", timestamp="2020-01-01T00:00:00+00:00")
    old_alerts = mon_db.get_alerts(address="a1")
    mon_db.acknowledge_alert(old_alerts[0]["id"])
    mon_db.record_quality("a1", 0.8, "A", {"e": 0.05}, timestamp="2020-01-01T00:00:00+00:00")

    # -- RetrainingQueue --
    retrain_q = RetrainingQueue(str(tmp_path / "purge_all_retrain.db"))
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
