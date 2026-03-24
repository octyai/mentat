"""Alerting pipeline: EventBus subscriber that evaluates rules and dispatches alerts."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from mentat.alerting.dispatcher import dispatch_alert
from mentat.alerting.rules import AlertDestination, AlertRule, DEFAULT_RULES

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


class AlertingPipeline:
    """Background thread that subscribes to EventBus, evaluates alert rules, and dispatches."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rules: dict[str, AlertRule] = {}
        self._cooldowns: dict[str, float] = {}  # rule_id -> last dispatch monotonic time
        self._stats = {
            "events_evaluated": 0,
            "alerts_dispatched": 0,
            "alerts_suppressed": 0,
            "dispatch_failures": 0,
        }
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._running = False

        # Load default rules
        for rule in DEFAULT_RULES:
            self._rules[rule.rule_id] = rule

    def start(self) -> None:
        """Start the alerting pipeline background thread."""
        if self._running:
            return
        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(
            target=self._run, name="mentat-alerting", daemon=True
        )
        self._thread.start()
        logger.info("alerting pipeline started with %d rules", len(self._rules))

    def _run(self) -> None:
        """Main loop: subscribe to event bus and process events."""
        try:
            from mentat.api.event_bus import get_event_bus
            bus = get_event_bus()
            if bus is None:
                logger.warning("alerting pipeline: event bus not available")
                self._running = False
                return

            sub = bus.subscribe(source="alerting")
            try:
                while not self._stop_event.is_set():
                    event = sub.get(timeout=1.0)
                    if event is None:
                        if sub.closed:
                            break
                        continue
                    self._evaluate(event)
            finally:
                bus.unsubscribe(sub)
        except Exception as e:
            logger.error("alerting pipeline error: %s", e)
        finally:
            self._running = False

    def _evaluate(self, event: Any) -> None:
        """Evaluate all rules against an event."""
        with self._lock:
            self._stats["events_evaluated"] += 1
            rules = list(self._rules.values())

        event_type = event.event_type.value if hasattr(event.event_type, "value") else str(event.event_type)
        severity = event.payload.get("severity", "warning") if isinstance(event.payload, dict) else "warning"

        for rule in rules:
            if rule.matches(event_type, severity):
                if self._is_cooled_down(rule):
                    self._dispatch(rule, event_type, event.payload if isinstance(event.payload, dict) else {})
                else:
                    with self._lock:
                        self._stats["alerts_suppressed"] += 1

    def _is_cooled_down(self, rule: AlertRule) -> bool:
        """Check if rule has passed its cooldown period."""
        now = time.monotonic()
        with self._lock:
            last = self._cooldowns.get(rule.rule_id)
        if last is None:
            return True  # Never dispatched, not in cooldown
        return (now - last) >= rule.cooldown_seconds

    def _dispatch(self, rule: AlertRule, event_type: str, payload: dict) -> None:
        """Dispatch alert to all destinations of a rule."""
        with self._lock:
            self._cooldowns[rule.rule_id] = time.monotonic()

        if not rule.destinations:
            # No destinations configured, just count it
            with self._lock:
                self._stats["alerts_dispatched"] += 1
            return

        for dest in rule.destinations:
            success = dispatch_alert(dest, event_type, payload, rule.name)
            with self._lock:
                if success:
                    self._stats["alerts_dispatched"] += 1
                else:
                    self._stats["dispatch_failures"] += 1

    def stop(self) -> None:
        """Stop the alerting pipeline."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        self._running = False
        logger.info("alerting pipeline stopped")

    # -- CRUD --

    def add_rule(self, rule: AlertRule) -> None:
        """Add or replace an alert rule."""
        with self._lock:
            self._rules[rule.rule_id] = rule

    def remove_rule(self, rule_id: str) -> bool:
        """Remove a rule by ID. Returns True if found."""
        with self._lock:
            return self._rules.pop(rule_id, None) is not None

    def list_rules(self) -> list[dict[str, Any]]:
        """List all rules."""
        with self._lock:
            return [r.to_dict() for r in self._rules.values()]

    def get_stats(self) -> dict[str, Any]:
        """Get alerting statistics."""
        with self._lock:
            return {
                "running": self._running,
                "rules_count": len(self._rules),
                **self._stats.copy(),
            }

    @property
    def is_running(self) -> bool:
        return self._running
