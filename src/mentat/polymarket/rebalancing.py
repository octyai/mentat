# Rebalancing reactor: event-driven portfolio reoptimization.

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)

# Trigger priority (lower = higher priority)
TRIGGER_PRIORITY = {
    "regime_change": 1,
    "drift_alert": 2,
    "leader_discovered": 3,
    "trade_settled": 4,
    "manual": 0,
}


@dataclass
class RebalanceConfig:
    """Configuration for the rebalancing reactor."""

    cooldown_seconds: float = 300.0
    """Minimum seconds between rebalances."""

    enabled: bool = True
    """Whether the reactor is active."""

    auto_execute: bool = False
    """Whether to auto-execute rebalances or just record decisions."""

    min_weight_shift: float = 0.05
    """Minimum aggregate weight shift to trigger actual rebalance."""

    dedup_window_seconds: float = 60.0
    """Minimum seconds before the same trigger type can fire again."""

    trigger_thresholds: dict[str, float] = field(default_factory=lambda: {
        "settled_trade_pnl_ticks": 1.0,
        "new_leader_min_confidence": 0.75,
        "drift_alert_quality_delta": 0.10,
    })
    """Per-trigger filtering thresholds."""


@dataclass
class RebalanceRecord:
    """Audit record of a rebalance decision."""

    record_id: str
    trigger: str
    trigger_event_id: str
    timestamp: str
    executed: bool
    skipped_reason: str | None
    old_weights: dict[str, float]
    new_weights: dict[str, float]
    weight_shift: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "trigger": self.trigger,
            "trigger_event_id": self.trigger_event_id,
            "timestamp": self.timestamp,
            "executed": self.executed,
            "skipped_reason": self.skipped_reason,
            "old_weights": self.old_weights,
            "new_weights": self.new_weights,
            "weight_shift": round(self.weight_shift, 6),
        }


class RebalancingReactor:
    """Event-driven portfolio rebalancing reactor.

    Requires a ``DatabaseBackend`` instance (PostgreSQL).
    """

    def __init__(
        self,
        backend: DatabaseBackend,
        config: RebalanceConfig | None = None,
    ):
        self.config = config or RebalanceConfig()
        self._lock = threading.Lock()
        self._last_rebalance_time: float = 0.0
        self._last_trigger_times: dict[str, float] = {}
        self._subscription = None
        self._running = False
        self._thread: threading.Thread | None = None
        self._total_triggered = 0
        self._total_skipped = 0

        self._backend = backend
        self._backend.execute_script(get_schema("rebalancing", self._backend.dialect))

    def get_status(self) -> dict[str, Any]:
        """Get reactor status."""
        with self._lock:
            return {
                "running": self._running,
                "enabled": self.config.enabled,
                "auto_execute": self.config.auto_execute,
                "cooldown_seconds": self.config.cooldown_seconds,
                "min_weight_shift": self.config.min_weight_shift,
                "total_triggered": self._total_triggered,
                "total_skipped": self._total_skipped,
                "last_rebalance_time": self._last_rebalance_time,
            }

    def get_history(
        self,
        limit: int = 50,
        offset: int = 0,
        trigger_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get recent rebalance history.

        Args:
            limit: Maximum rows to return (1–500).
            offset: Row offset for pagination.
            trigger_type: Optional trigger name to filter by.
        """
        if trigger_type:
            rows = self._backend.fetch_all(
                "SELECT * FROM timeseries.rebalance_history"
                " WHERE trigger = %s ORDER BY timestamp DESC LIMIT %s OFFSET %s",
                (trigger_type, limit, offset),
            )
        else:
            rows = self._backend.fetch_all(
                "SELECT * FROM timeseries.rebalance_history"
                " ORDER BY timestamp DESC LIMIT %s OFFSET %s",
                (limit, offset),
            )
        result = []
        for d in rows:
            ow = d["old_weights"]
            nw = d["new_weights"]
            d["old_weights"] = json.loads(ow) if isinstance(ow, str) else ow
            d["new_weights"] = json.loads(nw) if isinstance(nw, str) else nw
            d["executed"] = bool(d["executed"])
            result.append(d)
        return result

    def configure(self, **kwargs: Any) -> dict[str, Any]:
        """Update reactor configuration."""
        with self._lock:
            for k, v in kwargs.items():
                if hasattr(self.config, k):
                    setattr(self.config, k, v)
        return self.get_status()

    def start(self) -> None:
        """Start the reactor background thread."""
        if self._running:
            return

        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is None:
                logger.warning("event bus not available; reactor not started")
                return

            self._subscription = bus.subscribe(
                filter_types={
                    EventType.CRANK_REGIME_CHANGED,
                    EventType.DRIFT_ALERT,
                    EventType.CRANK_WALLET_INTEL,
                    EventType.TRADE_SETTLED,
                    EventType.LEADER_DISCOVERED,
                },
                source="rebalancing",
            )
        except Exception:
            logger.warning("failed to subscribe to event bus")
            return

        self._running = True
        self._thread = threading.Thread(
            target=self._run_loop,
            name="rebalancing-reactor",
            daemon=True,
        )
        self._thread.start()
        logger.info("rebalancing reactor started")

    def stop(self) -> None:
        """Stop the reactor."""
        self._running = False
        if self._subscription is not None:
            self._subscription.close()
            self._subscription = None
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None
        logger.info("rebalancing reactor stopped")

    def _run_loop(self) -> None:
        """Main reactor loop: poll subscription and handle events."""
        while self._running and self._subscription is not None:
            try:
                event = self._subscription.get(timeout=1.0)
                if event is None:
                    continue
                self._handle_event(event)
            except Exception:
                if self._running:
                    time.sleep(0.5)

    def _handle_event(self, event: Any) -> None:
        """Process a single event and decide whether to rebalance."""
        from mentat.api.event_bus import EventType

        trigger_map = {
            EventType.CRANK_REGIME_CHANGED: "regime_change",
            EventType.DRIFT_ALERT: "drift_alert",
            EventType.CRANK_WALLET_INTEL: "leader_discovered",
            EventType.LEADER_DISCOVERED: "leader_discovered",
            EventType.TRADE_SETTLED: "trade_settled",
        }

        trigger = trigger_map.get(event.event_type, "unknown")

        # --- Deduplication: skip if same trigger fired within dedup_window_seconds ---
        now_mono = time.monotonic()
        with self._lock:
            last_time = self._last_trigger_times.get(trigger, 0.0)
            if now_mono - last_time < self.config.dedup_window_seconds and last_time > 0:
                logger.debug(
                    "rebalance trigger deduplicated: trigger=%s elapsed=%.1f < %.1f",
                    trigger, now_mono - last_time, self.config.dedup_window_seconds,
                )
                return
            self._last_trigger_times[trigger] = now_mono

        # --- Threshold filtering ---
        data = getattr(event, "data", {}) or {}
        thresholds = self.config.trigger_thresholds

        if event.event_type == EventType.TRADE_SETTLED:
            pnl_ticks = abs(data.get("pnl_ticks", 0))
            threshold = thresholds.get("settled_trade_pnl_ticks", 1.0)
            if pnl_ticks < threshold:
                logger.debug(
                    "rebalance trigger filtered (low pnl): pnl_ticks=%.2f < %.2f",
                    pnl_ticks, threshold,
                )
                return
        elif event.event_type == EventType.LEADER_DISCOVERED:
            confidence = data.get("confidence", 0)
            threshold = thresholds.get("new_leader_min_confidence", 0.75)
            if confidence < threshold:
                logger.debug(
                    "rebalance trigger filtered (low confidence): confidence=%.3f < %.3f",
                    confidence, threshold,
                )
                return
        elif event.event_type == EventType.DRIFT_ALERT:
            quality_delta = abs(data.get("quality_delta", 0))
            threshold = thresholds.get("drift_alert_quality_delta", 0.10)
            if quality_delta < threshold:
                logger.debug(
                    "rebalance trigger filtered (low quality_delta): delta=%.3f < %.3f",
                    quality_delta, threshold,
                )
                return
        # CRANK_REGIME_CHANGED and CRANK_WALLET_INTEL always pass

        self._evaluate_rebalance(trigger, event.event_id)

    def _evaluate_rebalance(self, trigger: str, event_id: str) -> None:
        """Evaluate whether to rebalance and record the decision."""
        from uuid import uuid4

        now = time.monotonic()
        now_iso = datetime.now(timezone.utc).isoformat()

        with self._lock:
            if not self.config.enabled:
                return

            # Check cooldown
            elapsed = now - self._last_rebalance_time
            if elapsed < self.config.cooldown_seconds and self._last_rebalance_time > 0:
                self._total_skipped += 1
                try:
                    from mentat.api.prometheus import REBALANCE_COOLDOWN_SKIPPED
                    REBALANCE_COOLDOWN_SKIPPED.inc()
                except Exception:
                    pass
                logger.debug(
                    "rebalance skipped (cooldown): trigger=%s elapsed=%.0f < %.0f",
                    trigger, elapsed, self.config.cooldown_seconds,
                )
                return

        # Get current portfolio and compute new weights — timed for the histogram.
        _t0 = time.monotonic()
        old_weights = self._get_current_weights()
        new_weights = self._compute_new_weights()
        weight_shift = self._compute_weight_shift(old_weights, new_weights)
        _duration_ms = (time.monotonic() - _t0) * 1000.0

        # Determine if execution threshold is met
        should_execute = (
            self.config.auto_execute
            and weight_shift >= self.config.min_weight_shift
        )
        skipped_reason = None
        if not self.config.auto_execute:
            skipped_reason = "auto_execute disabled"
        elif weight_shift < self.config.min_weight_shift:
            skipped_reason = f"weight_shift {weight_shift:.4f} < {self.config.min_weight_shift}"

        record = RebalanceRecord(
            record_id=str(uuid4()),
            trigger=trigger,
            trigger_event_id=event_id,
            timestamp=now_iso,
            executed=should_execute,
            skipped_reason=skipped_reason,
            old_weights=old_weights,
            new_weights=new_weights,
            weight_shift=weight_shift,
        )

        # Persist to DB
        self._backend.execute(
            """INSERT INTO timeseries.rebalance_history
               (record_id, trigger, trigger_event_id, timestamp, executed,
                skipped_reason, old_weights, new_weights, weight_shift)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (record.record_id, record.trigger, record.trigger_event_id,
             record.timestamp, record.executed, record.skipped_reason,
             json.dumps(record.old_weights), json.dumps(record.new_weights),
             record.weight_shift),
        )

        with self._lock:
            self._total_triggered += 1
            self._last_rebalance_time = now

        # Prometheus
        try:
            from mentat.api.prometheus import (
                REBALANCE_DURATION_MS,
                REBALANCE_TOTAL,
                REBALANCE_WEIGHT_DELTA_AVG,
            )
            REBALANCE_TOTAL.labels(trigger=trigger).inc()
            REBALANCE_DURATION_MS.observe(_duration_ms)
            all_keys = set(old_weights) | set(new_weights)
            avg_delta = weight_shift / max(len(all_keys), 1)
            REBALANCE_WEIGHT_DELTA_AVG.set(avg_delta)
        except Exception:
            pass

        # Propagate to _PORTFOLIO_CURRENT so Crank's polling sees updated weights
        if should_execute and new_weights:
            try:
                self._update_portfolio_current(new_weights, record.record_id)
            except Exception:
                logger.debug("failed to update _PORTFOLIO_CURRENT", exc_info=True)

        # Emit events
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.REBALANCE_TRIGGERED, {
                    "record_id": record.record_id,
                    "trigger": trigger,
                    "weight_shift": weight_shift,
                    "executed": should_execute,
                })
                if should_execute:
                    bus.publish(EventType.REBALANCE_COMPLETED, {
                        "record_id": record.record_id,
                        "new_weights": new_weights,
                    })
        except Exception:
            pass

        logger.info(
            "rebalance %s: trigger=%s shift=%.4f %s",
            "executed" if should_execute else "recorded",
            trigger, weight_shift,
            f"(skipped: {skipped_reason})" if skipped_reason else "",
        )

    def _get_current_weights(self) -> dict[str, float]:
        """Get current portfolio weights from the app singleton."""
        try:
            import sys
            mod = sys.modules.get("mentat.api.singletons")
            if mod is not None:
                current = getattr(mod, "_PORTFOLIO_CURRENT", None)
                if current is not None:
                    return current.get("weights", {})
        except Exception:
            pass
        return {}

    def _compute_new_weights(self) -> dict[str, float]:
        """Recompute portfolio weights using current cached data."""
        try:
            import sys
            mod = sys.modules.get("mentat.api.singletons")
            if mod is None:
                return {}

            cache = getattr(mod, "_POLYMARKET_CACHE", {})
            if not cache:
                return {}

            from mentat.polymarket.portfolio import (
                PortfolioConstraints,
                build_portfolio_bundle,
            )
            import tempfile
            from pathlib import Path

            constraints = PortfolioConstraints()
            with tempfile.TemporaryDirectory() as tmpdir:
                allocation = build_portfolio_bundle(
                    cache, constraints, Path(tmpdir) / "rebalance",
                )
            return allocation.weights
        except Exception:
            logger.debug("failed to compute new weights", exc_info=True)
            return {}

    @staticmethod
    def _update_portfolio_current(
        new_weights: dict[str, float],
        rebalance_record_id: str,
    ) -> None:
        """Push rebalanced weights into _PORTFOLIO_CURRENT so Crank sees them.

        Crank polls GET /api/polymarket/portfolio/current every ~300s.
        Without this, the reactor computes new weights but never propagates
        them to the endpoint Crank actually reads.

        Also injects an ``allocations`` array matching Crank's expected
        deserialization schema (LeaderAllocationEntry per leader).
        """
        import sys
        mod = sys.modules.get("mentat.api.singletons")
        if mod is None:
            return

        current = getattr(mod, "_PORTFOLIO_CURRENT", None)
        if current is None:
            # No prior optimization — build a minimal allocation response
            current = {}

        now_iso = datetime.now(timezone.utc).isoformat()

        # Merge new weights into the existing portfolio state
        updated = dict(current)
        updated["weights"] = new_weights
        updated["_optimized_at"] = now_iso
        updated["_rebalanced_by"] = rebalance_record_id
        updated["rebalance_needed"] = False

        # Build Crank-compatible ``allocations`` array
        excluded = updated.get("excluded", [])
        allocations = []
        for addr, weight in new_weights.items():
            allocations.append({
                "address": addr,
                "weight": weight,
                "expected_edge": None,
                "excluded": addr in excluded,
            })
        # Include explicitly excluded leaders with weight 0
        for addr in excluded:
            if addr not in new_weights:
                allocations.append({
                    "address": addr,
                    "weight": 0.0,
                    "expected_edge": None,
                    "excluded": True,
                })
        updated["allocations"] = allocations
        updated["total_leaders"] = len(new_weights)
        updated["generated_at"] = now_iso

        mod._PORTFOLIO_CURRENT = updated  # type: ignore[attr-defined]
        logger.info(
            "updated _PORTFOLIO_CURRENT: %d leaders, rebalance_id=%s",
            len(new_weights), rebalance_record_id,
        )

    @staticmethod
    def _compute_weight_shift(
        old: dict[str, float],
        new: dict[str, float],
    ) -> float:
        """Compute aggregate absolute weight shift."""
        all_keys = set(old) | set(new)
        return sum(abs(new.get(k, 0.0) - old.get(k, 0.0)) for k in all_keys)

    def close(self) -> None:
        """Stop reactor."""
        self.stop()
