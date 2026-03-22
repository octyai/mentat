"""Governance Event Bridge — subscribes to EventBus, writes audit log entries.

Maps each EventType to a structured audit log entry with entity_type and action.
Runs as a background thread draining the subscription queue.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from mentat.api.event_bus import Event, EventBus, EventType
from mentat.governance.service import GovernanceService

logger = logging.getLogger(__name__)

# Mapping: EventType -> (entity_type, action)
EVENT_AUDIT_MAP: dict[EventType, tuple[str, str]] = {
    EventType.TRADE_INGESTED: ("trade", "ingested"),
    EventType.TRADE_SETTLED: ("trade", "settled"),
    EventType.DRIFT_ALERT: ("model", "drift_detected"),
    EventType.RETRAIN_REQUESTED: ("retraining", "requested"),
    EventType.RETRAIN_APPROVED: ("retraining", "approved"),
    EventType.RETRAIN_STAGE_CHANGED: ("retraining", "stage_changed"),
    EventType.RETRAIN_COMPLETED: ("retraining", "completed"),
    EventType.RETRAIN_FAILED: ("retraining", "failed"),
    EventType.PROMOTION_DECIDED: ("promotion", "decided"),
    EventType.PROMOTION_ROLLED_BACK: ("promotion", "rolled_back"),
    EventType.AB_TEST_COMPLETED: ("ab_test", "completed"),
    EventType.SCHEDULER_JOB_COMPLETED: ("scheduler", "job_completed"),
    EventType.SCHEDULER_JOB_FAILED: ("scheduler", "job_failed"),
    EventType.SNAPSHOT_AGGREGATED: ("snapshot", "aggregated"),
    EventType.MODEL_EXPORTED: ("model", "exported"),
    EventType.ONLINE_LEARNING_TRIGGERED: ("online_learning", "triggered"),
    EventType.ONLINE_LEARNING_COMPLETED: ("online_learning", "completed"),
    EventType.ONLINE_LEARNING_DRIFT_DETECTED: ("online_learning", "drift_detected"),
    EventType.FEATURE_REGISTERED: ("feature", "registered"),
    EventType.FEATURE_UPDATED: ("feature", "updated"),
    EventType.FEATURE_DEPRECATED: ("feature", "deprecated"),
    EventType.FEATURE_COMPUTED: ("feature", "computed"),
    EventType.FEATURE_SLA_BREACH: ("feature", "sla_breach"),
    # Crank-sourced events
    EventType.CRANK_ORDER_FILL: ("order", "fill"),
    EventType.CRANK_ORDER_REJECT: ("order", "reject"),
    EventType.CRANK_ORDER_SETTLEMENT: ("order", "settlement"),
    EventType.CRANK_REGIME_CHANGED: ("regime", "changed"),
    EventType.CRANK_RISK_CHANGED: ("risk", "changed"),
    EventType.CRANK_STRATEGY_EVENT: ("strategy", "event"),
    EventType.CRANK_WALLET_INTEL: ("wallet_intel", "received"),
    EventType.CRANK_MARKET_DISCOVERY: ("market", "discovered"),
    # Copy trading events
    EventType.LEADER_DISCOVERED: ("leader", "discovered"),
    EventType.REBALANCE_TRIGGERED: ("rebalance", "triggered"),
    EventType.REBALANCE_COMPLETED: ("rebalance", "completed"),
    # Research module events
    EventType.RESEARCH_INDEXER_COMPLETED: ("research_indexer", "completed"),
    EventType.RESEARCH_INDEXER_FAILED: ("research_indexer", "failed"),
    EventType.RESEARCH_ANALYSIS_COMPLETED: ("research_analysis", "completed"),
    EventType.RESEARCH_ANALYSIS_FAILED: ("research_analysis", "failed"),
    # System
    EventType.HEARTBEAT: ("system", "heartbeat"),
}


class GovernanceEventBridge:
    """Subscribes to the EventBus and writes each event as an audit log entry.

    Runs a background daemon thread that drains the subscription queue.
    """

    def __init__(self, bus: EventBus, governance: GovernanceService) -> None:
        self._bus = bus
        self._governance = governance
        self._sub = bus.subscribe(source="governance")
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._processed = 0

    def start(self) -> None:
        """Start the bridge background thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._drain_loop,
            name="governance-event-bridge",
            daemon=True,
        )
        self._thread.start()
        logger.info("governance event bridge started")

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the bridge and drain remaining events."""
        self._stop.set()
        if self._sub:
            self._sub.close()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        self._bus.unsubscribe(self._sub)
        logger.info("governance event bridge stopped (processed=%d)", self._processed)

    @property
    def processed_count(self) -> int:
        return self._processed

    def _drain_loop(self) -> None:
        """Background loop: get events from subscription, write to audit log."""
        while not self._stop.is_set():
            event = self._sub.get(timeout=1.0)
            if event is None:
                continue
            self._write_audit_entry(event)

    def _write_audit_entry(self, event: Event) -> None:
        """Map an event to an audit log entry and write it."""
        mapping = EVENT_AUDIT_MAP.get(event.event_type, ("unknown", "unknown"))
        entity_type, action = mapping

        # Extract entity_id from payload
        entity_id = (
            event.payload.get("model_id", "")
            or event.payload.get("trade_id", "")
            or event.payload.get("request_id", "")
            or event.payload.get("decision_id", "")
            or event.payload.get("job_id", "")
        )

        try:
            self._governance.log_event(
                event_type=event.event_type.value,
                actor="system",
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                details=event.payload,
                correlation_id=event.correlation_id,
            )
            self._processed += 1
        except Exception as e:
            logger.warning("event bridge failed to write audit entry: %s", e)
