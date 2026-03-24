# Live vs backtest comparison and performance tracking.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from mentat.execution.db import ExecutionDB

logger = logging.getLogger(__name__)


@dataclass
class LiveVsBacktestComparison:
    """Comparison of live execution vs backtest predictions."""
    model_id: str
    live_metrics: dict[str, Any]
    backtest_metrics: dict[str, Any]
    performance_ratio: float  # live_pnl / backtest_pnl (1.0 = perfect, <1 = degradation)
    degradation_severity: str  # "none" | "mild" | "moderate" | "severe"
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "live_metrics": self.live_metrics,
            "backtest_metrics": self.backtest_metrics,
            "performance_ratio": round(self.performance_ratio, 4),
            "degradation_severity": self.degradation_severity,
            "details": self.details,
        }


def compare_live_vs_backtest(
    db: ExecutionDB,
    model_id: str,
    backtest_metrics: dict[str, Any],
) -> LiveVsBacktestComparison:
    """Compare live execution performance against backtest predictions.

    Args:
        db: ExecutionDB with live results.
        model_id: Model to compare.
        backtest_metrics: Dict with backtest net_pnl, sharpe_ratio, win_rate, etc.

    Returns:
        LiveVsBacktestComparison with performance ratio and degradation severity.
    """
    live = db.get_execution_metrics(model_id)
    prediction_acc = db.get_prediction_accuracy(model_id)

    live_pnl = float(live.get("total_pnl", 0))
    backtest_pnl = float(backtest_metrics.get("net_pnl", 0))

    # Performance ratio
    if abs(backtest_pnl) < 1e-10:
        ratio = 1.0 if abs(live_pnl) < 1e-10 else 0.0
    else:
        ratio = live_pnl / backtest_pnl

    # Degradation severity
    if ratio >= 0.8:
        severity = "none"
    elif ratio >= 0.5:
        severity = "mild"
    elif ratio >= 0.2:
        severity = "moderate"
    else:
        severity = "severe"

    details = {
        "live_pnl": live_pnl,
        "backtest_pnl": backtest_pnl,
        "live_win_rate": live.get("win_rate", 0),
        "backtest_win_rate": backtest_metrics.get("win_rate", 0),
        "live_n_trades": live.get("n_trades", 0),
        "live_n_settled": live.get("n_settled", 0),
        "prediction_accuracy": prediction_acc.get("accuracy", 0),
        "avg_latency_ms": live.get("avg_latency_ms", 0),
        "avg_slippage_ticks": live.get("avg_slippage_ticks", 0),
    }

    result = LiveVsBacktestComparison(
        model_id=model_id,
        live_metrics=live,
        backtest_metrics=backtest_metrics,
        performance_ratio=ratio,
        degradation_severity=severity,
        details=details,
    )

    logger.info(
        "live vs backtest: model=%s ratio=%.2f severity=%s",
        model_id, ratio, severity,
    )
    return result


def build_performance_snapshot(
    db: ExecutionDB,
    model_id: str,
    strategy_id: str = "",
) -> dict[str, Any]:
    """Build a periodic performance snapshot for timeline tracking.

    Args:
        db: ExecutionDB instance.
        model_id: Model to snapshot.
        strategy_id: Optional strategy ID.

    Returns:
        Snapshot dict ready for insertion.
    """
    metrics = db.get_execution_metrics(model_id)
    pred_acc = db.get_prediction_accuracy(model_id)

    snapshot = {
        "snapshot_id": str(uuid4()),
        "model_id": model_id,
        "strategy_id": strategy_id,
        "snapshot_at": datetime.now(timezone.utc).isoformat(),
        "n_trades": metrics.get("n_trades", 0),
        "n_settled": metrics.get("n_settled", 0),
        "total_pnl": metrics.get("total_pnl", 0),
        "win_rate": metrics.get("win_rate", 0),
        "avg_latency_ms": metrics.get("avg_latency_ms", 0),
        "prediction_accuracy": pred_acc.get("accuracy", 0),
        "data": {
            "total_fees": metrics.get("total_fees", 0),
            "avg_slippage_ticks": metrics.get("avg_slippage_ticks", 0),
            "pred_total": pred_acc.get("total", 0),
            "pred_correct": pred_acc.get("correct_count", 0),
        },
    }

    db.insert_snapshot(snapshot)
    logger.info("snapshot created model=%s n_trades=%d", model_id, snapshot["n_trades"])
    return snapshot
