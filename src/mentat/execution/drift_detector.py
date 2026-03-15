# Execution-based drift detectors: live performance and prediction accuracy.

from __future__ import annotations

import logging
from typing import Any

from mentat.execution.db import ExecutionDB
from mentat.polymarket.monitor import Alert, MonitorConfig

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


class LivePerformanceDriftDetector:
    """Detect when live performance degrades vs backtest expectations."""

    def check(
        self,
        model_id: str,
        db: ExecutionDB,
        config: MonitorConfig,
        backtest_metrics: dict[str, Any] | None = None,
    ) -> list[Alert]:
        """Check for live performance drift.

        Uses performance ratio thresholds from MonitorConfig.
        """
        alerts: list[Alert] = []
        metrics = db.get_execution_metrics(model_id)
        n_trades = metrics.get("n_trades", 0)

        if n_trades < getattr(config, "retraining_min_trades", 10):
            return alerts  # Not enough trades to judge

        if backtest_metrics is None:
            return alerts

        live_pnl = float(metrics.get("total_pnl", 0))
        backtest_pnl = float(backtest_metrics.get("net_pnl", 0))

        if abs(backtest_pnl) < 1e-10:
            return alerts

        ratio = live_pnl / backtest_pnl

        critical_threshold = getattr(config, "performance_ratio_critical", 0.3)
        warning_threshold = getattr(config, "performance_ratio_warning", 0.6)

        if ratio < critical_threshold:
            alerts.append(Alert(
                address=model_id,
                alert_type="live_performance_drift",
                severity="critical",
                message=f"Live/backtest ratio {ratio:.2f} below critical threshold {critical_threshold}",
            ))
        elif ratio < warning_threshold:
            alerts.append(Alert(
                address=model_id,
                alert_type="live_performance_drift",
                severity="warning",
                message=f"Live/backtest ratio {ratio:.2f} below warning threshold {warning_threshold}",
            ))

        # Consecutive loss check
        consecutive_limit = getattr(config, "consecutive_loss_limit", 10)
        settled = db.list_executions(model_id=model_id, settled_only=True, limit=consecutive_limit)
        if len(settled) >= consecutive_limit:
            all_losses = all(r.get("realized_pnl", 0) < 0 for r in settled[:consecutive_limit])
            if all_losses:
                alerts.append(Alert(
                    address=model_id,
                    alert_type="consecutive_losses",
                    severity="critical",
                    message=f"{consecutive_limit} consecutive losses detected",
                ))

        if alerts:
            try:
                from mentat.api.prometheus import DRIFT_ALERTS
                DRIFT_ALERTS.labels(detector_type="live_performance").inc(len(alerts))
            except Exception:
                pass

        return alerts


class PredictionAccuracyDriftDetector:
    """Detect when prediction accuracy drops below threshold."""

    def check(
        self,
        model_id: str,
        db: ExecutionDB,
        config: MonitorConfig,
    ) -> list[Alert]:
        """Check for prediction accuracy drift."""
        alerts: list[Alert] = []
        acc = db.get_prediction_accuracy(model_id)
        settled_count = acc.get("settled_count", 0) or 0

        min_trades = getattr(config, "retraining_min_trades", 10)
        if settled_count < min_trades:
            return alerts

        accuracy = acc.get("accuracy", 0.5)
        min_accuracy = getattr(config, "min_prediction_accuracy", 0.45)

        if accuracy < min_accuracy:
            alerts.append(Alert(
                address=model_id,
                alert_type="prediction_accuracy_drift",
                severity="warning",
                message=f"Prediction accuracy {accuracy:.1%} below threshold {min_accuracy:.1%} ({settled_count} settled)",
            ))

        if alerts:
            try:
                from mentat.api.prometheus import DRIFT_ALERTS
                DRIFT_ALERTS.labels(detector_type="prediction_accuracy").inc(len(alerts))
            except Exception:
                pass

        return alerts


def run_execution_monitor_check(
    model_id: str,
    db: ExecutionDB,
    config: MonitorConfig,
    backtest_metrics: dict[str, Any] | None = None,
    monitor_db: Any | None = None,
) -> list[Alert]:
    """Run all execution-based drift checks for a model.

    Args:
        model_id: Model to check.
        db: ExecutionDB with live results.
        config: MonitorConfig with thresholds.
        backtest_metrics: Backtest comparison metrics.
        monitor_db: Optional MonitorDB to record alerts.

    Returns:
        List of alerts generated.
    """
    all_alerts: list[Alert] = []

    all_alerts.extend(
        LivePerformanceDriftDetector().check(model_id, db, config, backtest_metrics)
    )
    all_alerts.extend(
        PredictionAccuracyDriftDetector().check(model_id, db, config)
    )

    # Record alerts to monitor DB if available
    if monitor_db is not None:
        for alert in all_alerts:
            try:
                monitor_db.record_alert(
                    address=alert.address,
                    alert_type=alert.alert_type,
                    severity=alert.severity,
                    message=alert.message,
                    timestamp=alert.timestamp,
                )
            except Exception:
                pass  # best effort

    for alert in all_alerts:
        _try_emit("drift.alert", {
            "model_id": model_id,
            "alert_type": alert.alert_type,
            "severity": alert.severity,
            "message": alert.message,
        })

    logger.info("execution monitor check for %s: %d alerts", model_id, len(all_alerts))
    return all_alerts
