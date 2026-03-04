# Tests for snapshot aggregator (M-PRD-051).

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest


def _make_db(tmp_path: Path, model_id: str = "model-1", n: int = 20):
    """Create an ExecutionDB with test execution results."""
    from mentat.execution.db import ExecutionDB
    from mentat.execution.schema import ExecutionResult

    db = ExecutionDB(tmp_path / "test_exec.db")
    for i in range(n):
        result = ExecutionResult(
            trade_id=str(uuid4()),
            strategy_id="strat-1",
            model_id=model_id,
            venue="test",
            side="buy",
            price=100.0 + i,
            size=1.0,
            fee=0.1,
            timestamp_ms=1000000 + i * 1000,
            settled=True,
            realized_pnl=float(i % 3 - 1),  # -1, 0, 1, -1, 0, 1, ...
        )
        db.insert_execution(result)
    return db


def _insert_snapshots(db, model_id: str, n: int = 5):
    """Insert n snapshot records directly into the DB for timeline testing."""
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    for i in range(n):
        snap = {
            "snapshot_id": str(uuid4()),
            "model_id": model_id,
            "strategy_id": "strat-1",
            "snapshot_at": (now - timedelta(days=i)).isoformat(),
            "n_trades": 10 + i * 2,
            "n_settled": 8 + i,
            "total_pnl": 5.0 + i * 1.5,
            "win_rate": 0.5 + i * 0.05,
            "avg_latency_ms": 20.0 - i,
            "prediction_accuracy": 0.6 + i * 0.02,
            "data": {},
        }
        db.insert_snapshot(snap)


def test_rolling_stats_basic(tmp_path: Path):
    """Compute rolling stats from a timeline with multiple snapshots."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    db = _make_db(tmp_path)
    _insert_snapshots(db, "model-1", n=10)

    aggregator = SnapshotAggregator()
    timeline = db.get_timeline("model-1", limit=200)
    stats = aggregator._compute_rolling_stats(timeline)

    # Should have stats for tracked metrics that exist in timeline
    assert "total_pnl" in stats
    assert "win_rate" in stats

    # Check that at least the 7-day window has data (all snapshots within last 7 days)
    for metric in ["total_pnl", "win_rate"]:
        if stats[metric]:
            window_keys = list(stats[metric].keys())
            assert len(window_keys) > 0
            first_window = stats[metric][window_keys[0]]
            assert first_window.count > 0
            assert first_window.mean != 0 or first_window.count > 0

    db.close()


def test_rolling_stats_empty_timeline(tmp_path: Path):
    """Empty timeline returns empty stats dict."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    aggregator = SnapshotAggregator()
    stats = aggregator._compute_rolling_stats([])
    assert stats == {}


def test_rolling_stats_to_dict(tmp_path: Path):
    """RollingStats.to_dict() serializes correctly."""
    from mentat.execution.snapshot_aggregator import RollingStats

    rs = RollingStats(
        window_days=7,
        count=10,
        mean=5.5,
        std=1.234567,
        min_val=1.0,
        max_val=10.0,
        trend=0.12345678,
    )
    d = rs.to_dict()
    assert d["window_days"] == 7
    assert d["count"] == 10
    assert d["mean"] == 5.5
    assert d["std"] == 1.234567
    assert d["min"] == 1.0
    assert d["max"] == 10.0
    assert d["trend"] == 0.12345678


def test_snapshot_diff_no_change(tmp_path: Path):
    """Identical snapshots produce severity 'none'."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    aggregator = SnapshotAggregator()
    snapshot = {
        "total_pnl": 10.0,
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    # Timeline with two identical snapshots
    timeline = [dict(snapshot), dict(snapshot)]
    diff = aggregator._compute_diff("model-1", snapshot, timeline)

    assert diff is not None
    assert diff.severity == "none"
    assert diff.significant_changes == []


def test_snapshot_diff_significant(tmp_path: Path):
    """Large change is detected as significant."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    aggregator = SnapshotAggregator()
    current = {
        "total_pnl": 20.0,
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    previous = {
        "total_pnl": 10.0,  # 100% change
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    timeline = [current, previous]
    diff = aggregator._compute_diff("model-1", current, timeline)

    assert diff is not None
    assert len(diff.significant_changes) >= 1
    assert any("total_pnl" in c for c in diff.significant_changes)
    assert diff.severity in ("mild", "moderate", "severe")


def test_snapshot_diff_severity_levels(tmp_path: Path):
    """Vary number of significant changes for mild/moderate/severe."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    aggregator = SnapshotAggregator()

    # 1 significant change -> mild
    current_1 = {
        "total_pnl": 20.0,
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    previous_1 = {
        "total_pnl": 10.0,
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    diff_1 = aggregator._compute_diff("m1", current_1, [current_1, previous_1])
    assert diff_1 is not None
    assert diff_1.severity == "mild"

    # 2 significant changes -> moderate
    current_2 = {
        "total_pnl": 20.0,
        "win_rate": 0.9,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    previous_2 = {
        "total_pnl": 10.0,
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    diff_2 = aggregator._compute_diff("m1", current_2, [current_2, previous_2])
    assert diff_2 is not None
    assert diff_2.severity == "moderate"

    # 4+ significant changes -> severe
    current_4 = {
        "total_pnl": 20.0,
        "win_rate": 0.9,
        "n_trades": 100,
        "avg_latency_ms": 30.0,
        "prediction_accuracy": 0.95,
    }
    previous_4 = {
        "total_pnl": 10.0,
        "win_rate": 0.6,
        "n_trades": 50,
        "avg_latency_ms": 15.0,
        "prediction_accuracy": 0.7,
    }
    diff_4 = aggregator._compute_diff("m1", current_4, [current_4, previous_4])
    assert diff_4 is not None
    assert diff_4.severity == "severe"


def test_aggregate_model(tmp_path: Path):
    """Aggregate a model: snapshot stored and result returned."""
    from mentat.execution.snapshot_aggregator import AggregationResult, SnapshotAggregator

    db = _make_db(tmp_path)
    aggregator = SnapshotAggregator()
    result = aggregator.aggregate_model(db, "model-1", "strat-1")

    assert isinstance(result, AggregationResult)
    assert result.model_id == "model-1"
    assert result.strategy_id == "strat-1"
    assert result.snapshot["model_id"] == "model-1"
    assert "snapshot_id" in result.snapshot
    assert "snapshot_at" in result.snapshot
    assert result.aggregated_at

    # Verify snapshot was stored in DB
    timeline = db.get_timeline("model-1")
    assert len(timeline) >= 1

    db.close()


def test_aggregate_model_rolling(tmp_path: Path):
    """Rolling stats computed for each window (7, 30, 90) after multiple snapshots."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    db = _make_db(tmp_path)
    _insert_snapshots(db, "model-1", n=10)

    aggregator = SnapshotAggregator()
    result = aggregator.aggregate_model(db, "model-1", "strat-1")

    # rolling_stats should have entries for tracked metrics
    assert result.rolling_stats
    for metric in ["total_pnl", "win_rate"]:
        if metric in result.rolling_stats:
            windows = result.rolling_stats[metric]
            # At least one window should have data since all snapshots are recent
            assert len(windows) > 0
            for window_days, stats in windows.items():
                assert window_days in [7, 30, 90]
                assert stats.count > 0

    db.close()


def test_aggregate_all(tmp_path: Path):
    """Aggregate multiple models at once."""
    from mentat.execution.db import ExecutionDB
    from mentat.execution.schema import ExecutionResult
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    db = ExecutionDB(tmp_path / "multi.db")
    for model_id in ["m1", "m2"]:
        for i in range(5):
            er = ExecutionResult(
                trade_id=str(uuid4()),
                strategy_id="s1",
                model_id=model_id,
                venue="test",
                side="buy",
                price=100.0,
                size=1.0,
                fee=0.1,
                timestamp_ms=1000 + i,
                settled=True,
                realized_pnl=1.0,
            )
            db.insert_execution(er)

    aggregator = SnapshotAggregator()
    results = aggregator.aggregate_all(db, [("m1", "s1"), ("m2", "s1")])

    assert len(results) == 2
    model_ids = [r.model_id for r in results]
    assert "m1" in model_ids
    assert "m2" in model_ids

    db.close()


def test_aggregate_model_with_diff(tmp_path: Path):
    """Insert two snapshots; second aggregation produces a diff."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    db = _make_db(tmp_path)

    # Insert a pre-existing snapshot so there is history to diff against
    _insert_snapshots(db, "model-1", n=1)

    aggregator = SnapshotAggregator()
    result = aggregator.aggregate_model(db, "model-1", "strat-1")

    # There should be a diff since we have a previous snapshot
    assert result.diff is not None
    assert result.diff.model_id == "model-1"
    assert isinstance(result.diff.metric_deltas, dict)
    assert result.diff.severity in ("none", "mild", "moderate", "severe")

    db.close()


def test_get_summary(tmp_path: Path):
    """Aggregate then get_summary returns latest result."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    db = _make_db(tmp_path)
    aggregator = SnapshotAggregator()
    aggregator.aggregate_model(db, "model-1", "strat-1")

    summary = aggregator.get_summary("model-1")
    assert summary is not None
    assert summary["model_id"] == "model-1"
    assert "snapshot" in summary
    assert "rolling_stats" in summary
    assert "aggregated_at" in summary

    db.close()


def test_get_summary_missing(tmp_path: Path):
    """Returns None for unknown model."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    aggregator = SnapshotAggregator()
    assert aggregator.get_summary("nonexistent") is None


def test_get_history(tmp_path: Path):
    """Aggregate multiple times, get_history returns all."""
    from mentat.execution.snapshot_aggregator import SnapshotAggregator

    db = _make_db(tmp_path)
    aggregator = SnapshotAggregator()
    aggregator.aggregate_model(db, "model-1", "strat-1")
    aggregator.aggregate_model(db, "model-1", "strat-1")

    history = aggregator.get_history()
    assert len(history) == 2
    for entry in history:
        assert entry["model_id"] == "model-1"

    db.close()


def test_aggregation_result_to_dict(tmp_path: Path):
    """Full serialization check on AggregationResult.to_dict()."""
    from mentat.execution.snapshot_aggregator import (
        AggregationResult,
        RollingStats,
        SnapshotAggregator,
        SnapshotDiff,
    )

    diff = SnapshotDiff(
        model_id="m1",
        metric_deltas={"total_pnl": 5.0, "win_rate": 0.1},
        significant_changes=["total_pnl improved by 50.0%"],
        severity="mild",
    )
    rolling = {
        "total_pnl": {
            7: RollingStats(
                window_days=7, count=5, mean=10.0, std=2.0,
                min_val=7.0, max_val=13.0, trend=0.5,
            ),
        },
    }
    result = AggregationResult(
        model_id="m1",
        strategy_id="s1",
        snapshot={"total_pnl": 15.0, "snapshot_id": "abc"},
        rolling_stats=rolling,
        diff=diff,
        aggregated_at="2026-03-04T00:00:00+00:00",
    )

    d = result.to_dict()
    assert d["model_id"] == "m1"
    assert d["strategy_id"] == "s1"
    assert d["snapshot"]["total_pnl"] == 15.0
    assert d["aggregated_at"] == "2026-03-04T00:00:00+00:00"

    # Rolling stats serialization
    assert "total_pnl" in d["rolling_stats"]
    assert "7" in d["rolling_stats"]["total_pnl"]
    rs = d["rolling_stats"]["total_pnl"]["7"]
    assert rs["window_days"] == 7
    assert rs["count"] == 5
    assert rs["mean"] == 10.0

    # Diff serialization
    assert d["diff"]["model_id"] == "m1"
    assert d["diff"]["severity"] == "mild"
    assert d["diff"]["metric_deltas"]["total_pnl"] == 5.0
    assert len(d["diff"]["significant_changes"]) == 1
