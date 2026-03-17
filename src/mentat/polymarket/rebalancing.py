# Rebalancing reactor: event-driven portfolio reoptimization.

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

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

    Subscribes to relevant events on the EventBus and triggers
    portfolio reoptimization when conditions change, subject
    to cooldown and configuration.
    """

    def __init__(
        self,
        config: RebalanceConfig | None = None,
        db_path: str = ":memory:",
    ):
        self.config = config or RebalanceConfig()
        self._lock = threading.Lock()
        self._last_rebalance_time: float = 0.0
        self._subscription = None
        self._running = False
        self._thread: threading.Thread | None = None
        self._total_triggered = 0
        self._total_skipped = 0
        self._db = self._init_db(db_path)

    def _init_db(self, db_path: str) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        if db_path != ":memory:":
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rebalance_history (
                record_id TEXT PRIMARY KEY,
                trigger TEXT NOT NULL,
                trigger_event_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                executed INTEGER NOT NULL,
                skipped_reason TEXT,
                old_weights TEXT NOT NULL,
                new_weights TEXT NOT NULL,
                weight_shift REAL NOT NULL
            )
        """)
        conn.commit()
        return conn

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

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get recent rebalance history."""
        import json
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM rebalance_history ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["old_weights"] = json.loads(d["old_weights"])
            d["new_weights"] = json.loads(d["new_weights"])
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

            self._subscription = bus.subscribe(filter_types={
                EventType.CRANK_REGIME_CHANGED,
                EventType.DRIFT_ALERT,
                EventType.CRANK_WALLET_INTEL,
                EventType.TRADE_SETTLED,
                EventType.LEADER_DISCOVERED,
            })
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
        self._evaluate_rebalance(trigger, event.event_id)

    def _evaluate_rebalance(self, trigger: str, event_id: str) -> None:
        """Evaluate whether to rebalance and record the decision."""
        import json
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

        # Get current portfolio
        old_weights = self._get_current_weights()

        # Compute new portfolio
        new_weights = self._compute_new_weights()

        # Calculate aggregate shift
        weight_shift = self._compute_weight_shift(old_weights, new_weights)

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

        # Persist to DB (lock protects shared connection)
        with self._lock:
            self._db.execute(
                """INSERT INTO rebalance_history
                   (record_id, trigger, trigger_event_id, timestamp, executed,
                    skipped_reason, old_weights, new_weights, weight_shift)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (record.record_id, record.trigger, record.trigger_event_id,
                 record.timestamp, int(record.executed), record.skipped_reason,
                 json.dumps(record.old_weights), json.dumps(record.new_weights),
                 record.weight_shift),
            )
            self._db.commit()

        with self._lock:
            self._total_triggered += 1
            self._last_rebalance_time = now

        # Prometheus
        try:
            from mentat.api.prometheus import REBALANCE_TOTAL
            REBALANCE_TOTAL.labels(trigger=trigger).inc()
        except Exception:
            pass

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
            import mentat.api.app
            import sys
            mod = sys.modules.get("mentat.api.app")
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
            import mentat.api.app
            import sys
            mod = sys.modules.get("mentat.api.app")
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
    def _compute_weight_shift(
        old: dict[str, float],
        new: dict[str, float],
    ) -> float:
        """Compute aggregate absolute weight shift."""
        all_keys = set(old) | set(new)
        return sum(abs(new.get(k, 0.0) - old.get(k, 0.0)) for k in all_keys)

    def close(self) -> None:
        """Stop reactor and close DB."""
        self.stop()
        if self._db:
            self._db.close()
