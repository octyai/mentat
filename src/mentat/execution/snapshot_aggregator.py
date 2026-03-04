"""Periodic performance snapshot aggregation with rolling window statistics.

Aggregates build_performance_snapshot() for active models, computes
rolling window statistics (7d/30d/90d), and detects drift via snapshot diffing.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    """Emit an event to the bus if available. Never raises."""
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class RollingStats:
    """Rolling window statistics for a metric."""
    window_days: int
    count: int
    mean: float
    std: float
    min_val: float
    max_val: float
    trend: float  # Linear trend slope (positive = improving)

    def to_dict(self) -> dict[str, Any]:
        return {
            "window_days": self.window_days,
            "count": self.count,
            "mean": round(self.mean, 6),
            "std": round(self.std, 6),
            "min": round(self.min_val, 6),
            "max": round(self.max_val, 6),
            "trend": round(self.trend, 8),
        }


@dataclass
class SnapshotDiff:
    """Diff between two snapshots."""
    model_id: str
    metric_deltas: dict[str, float]
    significant_changes: list[str]
    severity: str  # "none" | "mild" | "moderate" | "severe"

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "metric_deltas": {k: round(v, 6) for k, v in self.metric_deltas.items()},
            "significant_changes": self.significant_changes,
            "severity": self.severity,
        }


@dataclass
class AggregationResult:
    """Result of a snapshot aggregation run."""
    model_id: str
    strategy_id: str
    snapshot: dict[str, Any]
    rolling_stats: dict[str, dict[int, RollingStats]]  # metric -> {window_days -> stats}
    diff: SnapshotDiff | None
    aggregated_at: str

    def to_dict(self) -> dict[str, Any]:
        rolling = {}
        for metric, windows in self.rolling_stats.items():
            rolling[metric] = {str(w): s.to_dict() for w, s in windows.items()}
        d: dict[str, Any] = {
            "model_id": self.model_id,
            "strategy_id": self.strategy_id,
            "snapshot": self.snapshot,
            "rolling_stats": rolling,
            "aggregated_at": self.aggregated_at,
        }
        if self.diff:
            d["diff"] = self.diff.to_dict()
        return d


class SnapshotAggregator:
    """Aggregate performance snapshots and compute rolling statistics.

    For each active model:
    1. Build a new performance snapshot
    2. Store it in the database
    3. Compute rolling window statistics (7d, 30d, 90d)
    4. Diff against previous snapshot to detect drift
    """

    WINDOWS = [7, 30, 90]  # Rolling window sizes in days
    TRACKED_METRICS = ["total_pnl", "win_rate", "n_trades", "avg_latency_ms", "prediction_accuracy"]
    # Threshold for "significant" change (relative)
    SIGNIFICANCE_THRESHOLD = 0.15  # 15% change

    def __init__(self) -> None:
        self._history: list[AggregationResult] = []

    def aggregate_model(
        self,
        db: Any,
        model_id: str,
        strategy_id: str = "",
    ) -> AggregationResult:
        """Aggregate snapshot for a single model.

        Args:
            db: ExecutionDB instance.
            model_id: Model to aggregate.
            strategy_id: Associated strategy ID.

        Returns:
            AggregationResult with snapshot, rolling stats, and diff.
        """
        from mentat.execution.tracker import build_performance_snapshot

        # 1. Build new snapshot
        snapshot = build_performance_snapshot(db, model_id, strategy_id)
        snapshot["snapshot_id"] = str(uuid4())
        snapshot["snapshot_at"] = _now_iso()
        snapshot["model_id"] = model_id
        snapshot["strategy_id"] = strategy_id

        # 2. Store snapshot
        try:
            db.insert_snapshot(snapshot)
        except Exception as e:
            logger.warning("Failed to store snapshot for model=%s: %s", model_id, e)

        # 3. Get timeline for rolling stats
        timeline = db.get_timeline(model_id, limit=200)

        # 4. Compute rolling stats
        rolling_stats = self._compute_rolling_stats(timeline)

        # 5. Diff against previous
        diff = self._compute_diff(model_id, snapshot, timeline)

        result = AggregationResult(
            model_id=model_id,
            strategy_id=strategy_id,
            snapshot=snapshot,
            rolling_stats=rolling_stats,
            diff=diff,
            aggregated_at=_now_iso(),
        )

        self._history.append(result)
        _try_emit("snapshot.aggregated", {
            "model_id": model_id,
            "total_pnl": snapshot.get("total_pnl", 0),
            "n_trades": snapshot.get("n_trades", 0),
        })
        logger.info("snapshot aggregated model=%s pnl=%.2f trades=%d",
                     model_id, snapshot.get("total_pnl", 0), snapshot.get("n_trades", 0))

        return result

    def aggregate_all(
        self,
        db: Any,
        model_ids: list[tuple[str, str]],  # [(model_id, strategy_id), ...]
    ) -> list[AggregationResult]:
        """Aggregate snapshots for all specified models.

        Args:
            db: ExecutionDB instance.
            model_ids: List of (model_id, strategy_id) tuples.

        Returns:
            List of aggregation results.
        """
        results: list[AggregationResult] = []
        for model_id, strategy_id in model_ids:
            try:
                result = self.aggregate_model(db, model_id, strategy_id)
                results.append(result)
            except Exception as e:
                logger.warning("snapshot aggregation failed for model=%s: %s", model_id, e)
        return results

    def get_summary(self, model_id: str) -> dict[str, Any] | None:
        """Get latest aggregation summary for a model."""
        for result in reversed(self._history):
            if result.model_id == model_id:
                return result.to_dict()
        return None

    def get_timeline_summary(
        self,
        db: Any,
        model_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Get timeline snapshots with rolling stats."""
        timeline = db.get_timeline(model_id, limit=limit)
        return timeline

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get recent aggregation history."""
        return [r.to_dict() for r in self._history[-limit:]]

    def _compute_rolling_stats(
        self,
        timeline: list[dict[str, Any]],
    ) -> dict[str, dict[int, RollingStats]]:
        """Compute rolling window statistics from timeline snapshots."""
        if not timeline:
            return {}

        result: dict[str, dict[int, RollingStats]] = {}
        now = datetime.now(timezone.utc)

        for metric in self.TRACKED_METRICS:
            result[metric] = {}
            for window in self.WINDOWS:
                cutoff = now - timedelta(days=window)
                cutoff_iso = cutoff.isoformat()

                # Filter snapshots within window
                values = []
                for snap in timeline:
                    snap_at = snap.get("snapshot_at", "")
                    if snap_at >= cutoff_iso:
                        val = snap.get(metric)
                        if val is not None and isinstance(val, (int, float)):
                            values.append(float(val))

                if not values:
                    continue

                n = len(values)
                mean = sum(values) / n
                variance = sum((v - mean) ** 2 for v in values) / max(n - 1, 1)
                std = math.sqrt(variance)

                # Simple linear trend (slope of values over time)
                if n >= 2:
                    x_mean = (n - 1) / 2
                    numerator = sum((i - x_mean) * (v - mean) for i, v in enumerate(values))
                    denominator = sum((i - x_mean) ** 2 for i in range(n))
                    trend = numerator / denominator if denominator > 0 else 0.0
                else:
                    trend = 0.0

                result[metric][window] = RollingStats(
                    window_days=window,
                    count=n,
                    mean=mean,
                    std=std,
                    min_val=min(values),
                    max_val=max(values),
                    trend=trend,
                )

        return result

    def _compute_diff(
        self,
        model_id: str,
        current: dict[str, Any],
        timeline: list[dict[str, Any]],
    ) -> SnapshotDiff | None:
        """Compare current snapshot to the previous one."""
        if len(timeline) < 2:
            return None

        # Previous snapshot is the second in timeline (first is current)
        previous = timeline[1] if len(timeline) > 1 else timeline[0]

        deltas: dict[str, float] = {}
        significant: list[str] = []

        for metric in self.TRACKED_METRICS:
            curr_val = current.get(metric)
            prev_val = previous.get(metric)

            if curr_val is None or prev_val is None:
                continue
            if not isinstance(curr_val, (int, float)) or not isinstance(prev_val, (int, float)):
                continue

            delta = float(curr_val) - float(prev_val)
            deltas[metric] = delta

            # Check significance
            if abs(prev_val) > 1e-8:
                relative_change = abs(delta / float(prev_val))
                if relative_change >= self.SIGNIFICANCE_THRESHOLD:
                    direction = "improved" if delta > 0 else "degraded"
                    significant.append(f"{metric} {direction} by {relative_change:.1%}")

        # Determine severity
        if not significant:
            severity = "none"
        elif len(significant) == 1:
            severity = "mild"
        elif len(significant) <= 3:
            severity = "moderate"
        else:
            severity = "severe"

        return SnapshotDiff(
            model_id=model_id,
            metric_deltas=deltas,
            significant_changes=significant,
            severity=severity,
        )
