# Live drift monitor: detect edge decay, classification drift, quality drops, inactivity.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class Alert:
    """A monitoring alert for a leader."""

    address: str
    alert_type: str  # edge_decay | classification_drift | quality_drop | inactivity
    severity: str  # info | warning | critical
    message: str
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "alert_type": self.alert_type,
            "severity": self.severity,
            "message": self.message,
            "timestamp": self.timestamp,
        }


@dataclass
class MonitorConfig:
    """Configuration for drift monitoring thresholds."""

    edge_decay_threshold: float = 0.5
    confidence_drop_threshold: float = 0.15
    quality_drop_threshold: float = 15.0
    max_inactive_hours: float = 24.0
    trigger_mode: str = "alert_only"  # "alert_only" | "auto_reanalyze"
    # Execution feedback thresholds (Phase 4)
    min_prediction_accuracy: float = 0.45
    performance_ratio_warning: float = 0.6
    performance_ratio_critical: float = 0.3
    retraining_min_trades: int = 20
    consecutive_loss_limit: int = 10

    def to_dict(self) -> dict[str, Any]:
        return {
            "edge_decay_threshold": self.edge_decay_threshold,
            "confidence_drop_threshold": self.confidence_drop_threshold,
            "quality_drop_threshold": self.quality_drop_threshold,
            "max_inactive_hours": self.max_inactive_hours,
            "trigger_mode": self.trigger_mode,
            "min_prediction_accuracy": self.min_prediction_accuracy,
            "performance_ratio_warning": self.performance_ratio_warning,
            "performance_ratio_critical": self.performance_ratio_critical,
            "retraining_min_trades": self.retraining_min_trades,
            "consecutive_loss_limit": self.consecutive_loss_limit,
        }


class EdgeDecayDetector:
    """Detect when realized edge drops below predicted edge."""

    def check(
        self,
        address: str,
        cache: dict[str, dict[str, Any]],
        config: MonitorConfig,
    ) -> list[Alert]:
        """Check for edge decay.

        Warning if realized/predicted ratio < threshold, critical if negative.
        """
        alerts: list[Alert] = []
        cached = cache.get(address)
        if not cached:
            alerts.append(Alert(
                address=address,
                alert_type="edge_decay",
                severity="warning",
                message="No cached analysis data available for edge decay check",
            ))
            return alerts

        es = cached.get("edge_summary", {})
        mean_edge = es.get("mean_edge", 0.0)
        favorable_pct = es.get("favorable_pct", 50.0)

        # Use favorable_pct as a proxy for realized vs predicted
        # If edge is negative → critical
        if mean_edge < 0:
            alerts.append(Alert(
                address=address,
                alert_type="edge_decay",
                severity="critical",
                message=f"Negative mean edge: {mean_edge:.4f}",
            ))
        elif favorable_pct / 100.0 < config.edge_decay_threshold:
            alerts.append(Alert(
                address=address,
                alert_type="edge_decay",
                severity="warning",
                message=f"Favorable trade ratio {favorable_pct:.1f}% below threshold {config.edge_decay_threshold*100:.0f}%",
            ))

        return alerts


class ClassificationDriftDetector:
    """Detect when leader's strategy classification changes."""

    def check(
        self,
        address: str,
        cache: dict[str, dict[str, Any]],
        db: Any,
        config: MonitorConfig,
        recent_trades: Any | None = None,
    ) -> list[Alert]:
        """Check for classification drift.

        Warning if family changed; info if confidence dropped significantly.
        """
        alerts: list[Alert] = []
        cached = cache.get(address)
        if not cached:
            return alerts

        classification = cached.get("leader_classification", {})
        current_family = classification.get("primary_family", "unknown")
        current_confidence = classification.get("primary_confidence", 0.0)

        # Compare against stored metadata
        meta = db.get_analysis_meta(address) if db else None
        if meta is None:
            return alerts

        prev_family = meta.get("primary_family")
        prev_confidence = meta.get("primary_confidence", 0.0)

        if prev_family and prev_family != current_family:
            alerts.append(Alert(
                address=address,
                alert_type="classification_drift",
                severity="warning",
                message=f"Family changed: {prev_family} → {current_family}",
            ))

        if prev_confidence and current_confidence < prev_confidence - config.confidence_drop_threshold:
            alerts.append(Alert(
                address=address,
                alert_type="classification_drift",
                severity="info",
                message=f"Confidence dropped: {prev_confidence:.2f} → {current_confidence:.2f}",
            ))

        return alerts


class QualityTrendDetector:
    """Detect when quality score drops significantly from recent window."""

    def check(
        self,
        address: str,
        db: Any,
        config: MonitorConfig,
    ) -> list[Alert]:
        """Check for quality score degradation.

        Alert if score dropped more than threshold from window max.
        """
        alerts: list[Alert] = []
        history = db.get_quality_history(address, limit=20)

        if len(history) < 2:
            return alerts

        scores = [h["score"] for h in history]
        window_max = max(scores)
        current = scores[0]  # newest first

        drop = window_max - current
        if drop > config.quality_drop_threshold:
            alerts.append(Alert(
                address=address,
                alert_type="quality_drop",
                severity="warning",
                message=f"Quality dropped {drop:.1f} pts from window max {window_max:.1f} to {current:.1f}",
            ))

        return alerts


class InactivityDetector:
    """Detect when a leader hasn't been analyzed recently."""

    def check(
        self,
        address: str,
        db: Any,
        config: MonitorConfig,
    ) -> list[Alert]:
        """Check for inactivity.

        Info if over max_inactive_hours, warning if over 2x.
        """
        alerts: list[Alert] = []
        meta = db.get_analysis_meta(address)
        if meta is None:
            return alerts

        last_analyzed = meta.get("last_analyzed_at")
        if not last_analyzed:
            return alerts

        try:
            last_dt = datetime.fromisoformat(last_analyzed)
        except (ValueError, TypeError):
            return alerts

        now = datetime.now(timezone.utc)
        hours_since = (now - last_dt).total_seconds() / 3600.0

        if hours_since > config.max_inactive_hours * 2:
            alerts.append(Alert(
                address=address,
                alert_type="inactivity",
                severity="warning",
                message=f"No analysis for {hours_since:.1f}h (threshold: {config.max_inactive_hours:.0f}h)",
            ))
        elif hours_since > config.max_inactive_hours:
            alerts.append(Alert(
                address=address,
                alert_type="inactivity",
                severity="info",
                message=f"No analysis for {hours_since:.1f}h (threshold: {config.max_inactive_hours:.0f}h)",
            ))

        return alerts


def run_monitor_check(
    address: str,
    db: Any,
    cache: dict[str, dict[str, Any]],
    config: MonitorConfig,
    recent_trades: Any | None = None,
) -> list[Alert]:
    """Run all monitor checks for a leader and record alerts.

    Args:
        address: Leader wallet address.
        db: MonitorDB instance.
        cache: Polymarket analysis cache.
        config: Monitoring thresholds.
        recent_trades: Optional recent trades DataFrame for re-classification.

    Returns:
        List of alerts generated.
    """
    all_alerts: list[Alert] = []

    # Run all detectors
    all_alerts.extend(EdgeDecayDetector().check(address, cache, config))
    all_alerts.extend(ClassificationDriftDetector().check(address, cache, db, config, recent_trades))
    all_alerts.extend(QualityTrendDetector().check(address, db, config))
    all_alerts.extend(InactivityDetector().check(address, db, config))

    # Record alerts to DB
    for alert in all_alerts:
        db.record_alert(
            address=alert.address,
            alert_type=alert.alert_type,
            severity=alert.severity,
            message=alert.message,
            timestamp=alert.timestamp,
        )

    logger.info("monitor check for %s: %d alerts", address, len(all_alerts))
    return all_alerts
