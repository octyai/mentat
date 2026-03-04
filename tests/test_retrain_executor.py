# Tests for retrain executor (M-PRD-049).

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mentat.execution.retrain_executor import (
    STAGES,
    RetrainExecutor,
    RetrainProgress,
    ValidationThresholds,
    poll_and_execute,
)


# ---------------------------------------------------------------------------
# RetrainProgress
# ---------------------------------------------------------------------------


def test_retrain_progress_to_dict() -> None:
    """Serialization includes all expected keys."""
    p = RetrainProgress(
        request_id="r1",
        model_id="m1",
        strategy_id="s1",
        stage="training",
        started_at="2026-01-01T00:00:00+00:00",
    )
    d = p.to_dict()
    assert d["request_id"] == "r1"
    assert d["model_id"] == "m1"
    assert d["strategy_id"] == "s1"
    assert d["stage"] == "training"
    assert d["started_at"] == "2026-01-01T00:00:00+00:00"
    assert d["completed_at"] is None
    assert d["duration_ms"] is None
    assert d["stage_history"] == []
    # result/error absent when empty
    assert "result" not in d
    assert "error" not in d


def test_retrain_progress_advance_stage() -> None:
    """Stage transitions are recorded in stage_history."""
    p = RetrainProgress(request_id="r1", model_id="m1", strategy_id="s1")
    assert p.stage == "pending"
    p.advance_stage("preparing")
    assert p.stage == "preparing"
    assert len(p.stage_history) == 1
    assert p.stage_history[0]["from"] == "pending"
    assert p.stage_history[0]["to"] == "preparing"
    assert "at" in p.stage_history[0]

    p.advance_stage("training")
    assert p.stage == "training"
    assert len(p.stage_history) == 2
    assert p.stage_history[1]["from"] == "preparing"


# ---------------------------------------------------------------------------
# ValidationThresholds
# ---------------------------------------------------------------------------


def test_validation_thresholds_defaults() -> None:
    """Default values are correct."""
    t = ValidationThresholds()
    assert t.min_sharpe == 0.5
    assert t.max_drawdown_pct == 25.0
    assert t.min_win_rate == 0.45
    assert t.min_num_trades == 10
    assert t.max_improvement_required is False


def test_validation_thresholds_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment variable overrides work."""
    monkeypatch.setenv("MENTAT_RETRAIN_MIN_SHARPE", "1.0")
    monkeypatch.setenv("MENTAT_RETRAIN_MAX_DRAWDOWN_PCT", "15.0")
    monkeypatch.setenv("MENTAT_RETRAIN_MIN_WIN_RATE", "0.55")
    monkeypatch.setenv("MENTAT_RETRAIN_MIN_NUM_TRADES", "25")
    t = ValidationThresholds.from_env()
    assert t.min_sharpe == 1.0
    assert t.max_drawdown_pct == 15.0
    assert t.min_win_rate == 0.55
    assert t.min_num_trades == 25


def test_validation_thresholds_to_dict() -> None:
    """Serialization includes all fields."""
    t = ValidationThresholds(min_sharpe=0.8, max_drawdown_pct=20.0)
    d = t.to_dict()
    assert d["min_sharpe"] == 0.8
    assert d["max_drawdown_pct"] == 20.0
    assert d["min_win_rate"] == 0.45
    assert d["min_num_trades"] == 10
    assert d["max_improvement_required"] is False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _good_config() -> dict[str, Any]:
    """Pipeline config with backtest results that pass all default thresholds."""
    return {
        "model_type": "classifier",
        "backtest_result": {
            "sharpe_ratio": 1.5,
            "net_pnl": 5000,
            "max_drawdown": 5000,  # 5% of 100k
            "num_trades": 50,
            "win_rate": 0.55,
        },
    }


def _bad_sharpe_config() -> dict[str, Any]:
    """Pipeline config with sharpe below threshold."""
    return {
        "model_type": "classifier",
        "backtest_result": {
            "sharpe_ratio": 0.1,  # Below 0.5 default
            "net_pnl": 100,
            "max_drawdown": 2000,
            "num_trades": 50,
            "win_rate": 0.55,
        },
    }


def _make_executor(**kwargs: Any) -> RetrainExecutor:
    """Create an executor with explicit thresholds (avoid env pollution)."""
    return RetrainExecutor(thresholds=ValidationThresholds(), **kwargs)


# ---------------------------------------------------------------------------
# RetrainExecutor
# ---------------------------------------------------------------------------


def test_executor_can_accept() -> None:
    """max_concurrent is respected."""
    ex = _make_executor(max_concurrent=1)
    assert ex.can_accept() is True
    # Simulate a running job
    with ex._lock:
        ex._running_count = 1
    assert ex.can_accept() is False
    with ex._lock:
        ex._running_count = 0
    assert ex.can_accept() is True


def test_executor_execute_passing() -> None:
    """Good backtest_result passes validation and completes."""
    ex = _make_executor()
    progress = ex.execute(
        request_id="r-pass",
        model_id="m1",
        strategy_id="s1",
        pipeline_config=_good_config(),
    )
    assert progress.stage == "completed"
    assert progress.error is None
    assert progress.completed_at is not None
    assert progress.duration_ms is not None and progress.duration_ms >= 0
    assert progress.result["validation"]["passed"] is True
    assert progress.result["backtest"]["sharpe_ratio"] == 1.5


def test_executor_execute_validation_failure() -> None:
    """Bad sharpe fails validation stage and reports failure."""
    ex = _make_executor()
    progress = ex.execute(
        request_id="r-fail",
        model_id="m1",
        strategy_id="s1",
        pipeline_config=_bad_sharpe_config(),
    )
    assert progress.stage == "failed"
    assert progress.error is not None
    assert "Validation failed" in progress.error
    assert progress.result["validation"]["passed"] is False
    assert any("sharpe_ratio" in f for f in progress.result["validation"]["failures"])


def test_executor_execute_stages() -> None:
    """All expected stages are visited in correct order for a passing run."""
    ex = _make_executor()
    progress = ex.execute(
        request_id="r-stages",
        model_id="m1",
        strategy_id="s1",
        pipeline_config=_good_config(),
    )
    visited = [h["to"] for h in progress.stage_history]
    expected = ["preparing", "training", "backtesting", "validating", "exporting", "completed"]
    assert visited == expected


def test_executor_rate_limit() -> None:
    """Submit 2 jobs when max_concurrent=1; second fails with rate limit."""
    ex = _make_executor(max_concurrent=1)
    barrier = threading.Barrier(2, timeout=5)
    results: list[RetrainProgress] = [None, None]  # type: ignore[list-item]

    def _run(idx: int, req_id: str) -> None:
        # First job: block briefly so both jobs are in flight
        if idx == 0:
            # Monkey-patch _run_training to wait at barrier
            original = ex._run_training

            def slow_training(config: dict[str, Any]) -> dict[str, Any]:
                barrier.wait()
                return original(config)

            ex._run_training = slow_training  # type: ignore[assignment]

        if idx == 1:
            # Wait for first job to acquire the slot
            time.sleep(0.05)

        results[idx] = ex.execute(
            request_id=req_id,
            model_id="m1",
            strategy_id="s1",
            pipeline_config=_good_config(),
        )
        if idx == 1:
            # Release barrier so first job can finish
            try:
                barrier.wait()
            except threading.BrokenBarrierError:
                pass

    t0 = threading.Thread(target=_run, args=(0, "r-first"))
    t1 = threading.Thread(target=_run, args=(1, "r-second"))
    t0.start()
    t1.start()
    t0.join(timeout=10)
    t1.join(timeout=10)

    # One should complete, one should fail with rate limit
    stages = {results[0].stage, results[1].stage}
    assert "failed" in stages
    # The failed one should mention rate limit
    failed = results[0] if results[0].stage == "failed" else results[1]
    assert "Rate limit" in (failed.error or "")


def test_executor_get_progress() -> None:
    """After execution, get_progress returns the correct progress."""
    ex = _make_executor()
    ex.execute(
        request_id="r-progress",
        model_id="m1",
        strategy_id="s1",
        pipeline_config=_good_config(),
    )
    p = ex.get_progress("r-progress")
    assert p is not None
    assert p.request_id == "r-progress"
    assert p.stage == "completed"


def test_executor_get_active() -> None:
    """During execution, active list is non-empty."""
    ex = _make_executor()
    saw_active = threading.Event()
    active_snapshot: list[dict[str, Any]] = []

    original = ex._run_training

    def slow_training(config: dict[str, Any]) -> dict[str, Any]:
        saw_active.set()
        time.sleep(0.1)  # Give test thread time to check
        return original(config)

    ex._run_training = slow_training  # type: ignore[assignment]

    def _run() -> None:
        ex.execute(
            request_id="r-active",
            model_id="m1",
            strategy_id="s1",
            pipeline_config=_good_config(),
        )

    t = threading.Thread(target=_run)
    t.start()
    saw_active.wait(timeout=5)
    time.sleep(0.01)  # Small delay to ensure active dict is populated
    active_snapshot.extend(ex.get_active())
    t.join(timeout=10)

    assert len(active_snapshot) >= 1
    assert active_snapshot[0]["request_id"] == "r-active"


def test_executor_get_history() -> None:
    """After completion, the run appears in history."""
    ex = _make_executor()
    ex.execute(
        request_id="r-hist-1",
        model_id="m1",
        strategy_id="s1",
        pipeline_config=_good_config(),
    )
    ex.execute(
        request_id="r-hist-2",
        model_id="m2",
        strategy_id="s2",
        pipeline_config=_good_config(),
    )
    history = ex.get_history()
    assert len(history) == 2
    assert history[0]["request_id"] == "r-hist-1"
    assert history[1]["request_id"] == "r-hist-2"


def test_executor_error_handling() -> None:
    """Exception in training is caught and executor reports failed gracefully."""
    ex = _make_executor()

    def exploding_training(config: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("GPU on fire")

    ex._run_training = exploding_training  # type: ignore[assignment]

    progress = ex.execute(
        request_id="r-err",
        model_id="m1",
        strategy_id="s1",
        pipeline_config=_good_config(),
    )
    assert progress.stage == "failed"
    assert "GPU on fire" in (progress.error or "")
    assert progress.completed_at is not None
    assert progress.duration_ms is not None
    # Executor should still be able to accept new jobs
    assert ex.can_accept() is True


# ---------------------------------------------------------------------------
# poll_and_execute
# ---------------------------------------------------------------------------


def test_poll_and_execute_found(tmp_path: Path) -> None:
    """Create approved request in queue, poll finds and executes it."""
    from mentat.execution.retraining import RetrainingQueue, RetrainingRequest

    q = RetrainingQueue(tmp_path / "retrain.db")
    req = RetrainingRequest(
        request_id="r-poll", model_id="m1", strategy_id="s1", reason="manual"
    )
    q.submit(req)
    q.approve("r-poll", "admin")

    ex = _make_executor()
    config = _good_config()
    result = poll_and_execute(q, ex, pipeline_config=config)

    assert result is not None
    assert result.request_id == "r-poll"
    assert result.stage == "completed"

    # Queue should show completed
    got = q.get("r-poll")
    assert got is not None
    assert got["status"] == "completed"
    q.close()


def test_poll_and_execute_empty(tmp_path: Path) -> None:
    """No approved requests returns None."""
    from mentat.execution.retraining import RetrainingQueue, RetrainingRequest

    q = RetrainingQueue(tmp_path / "retrain.db")
    # Submit but do NOT approve
    req = RetrainingRequest(
        request_id="r-pending", model_id="m1", strategy_id="s1", reason="manual"
    )
    q.submit(req)

    ex = _make_executor()
    result = poll_and_execute(q, ex)
    assert result is None
    q.close()
