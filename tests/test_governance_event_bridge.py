"""Tests for the governance event bridge (M-PRD-064)."""

from __future__ import annotations

import time

from mentat.api.event_bus import EventBus, EventType
from mentat.governance.db import GovernanceDB
from mentat.governance.event_bridge import EVENT_AUDIT_MAP, GovernanceEventBridge
from mentat.governance.service import GovernanceService
from tests.test_governance_db import GovernanceMockBackend


def _make_bridge() -> tuple[GovernanceEventBridge, EventBus, GovernanceService]:
    bus = EventBus()
    db = GovernanceDB(GovernanceMockBackend())
    svc = GovernanceService(db)
    bridge = GovernanceEventBridge(bus, svc)
    return bridge, bus, svc


def _wait_processed(bridge: GovernanceEventBridge, count: int, timeout: float = 5.0) -> None:
    """Wait until bridge.processed_count reaches count, or timeout."""
    deadline = time.monotonic() + timeout
    while bridge.processed_count < count and time.monotonic() < deadline:
        time.sleep(0.01)


# ---------------------------------------------------------------------------
# Event mapping
# ---------------------------------------------------------------------------


def test_all_event_types_mapped() -> None:
    for et in EventType:
        assert et in EVENT_AUDIT_MAP, f"{et} not mapped"


# ---------------------------------------------------------------------------
# Bridge writes audit entries
# ---------------------------------------------------------------------------


def test_bridge_writes_audit_entries() -> None:
    bridge, bus, svc = _make_bridge()
    bridge.start()
    bus.publish(EventType.DRIFT_ALERT, {"model_id": "m1", "severity": "critical"})
    bus.publish(EventType.PROMOTION_DECIDED, {"decision_id": "d1", "action": "promoted"})
    _wait_processed(bridge, 2)
    bridge.stop()

    entries = svc.query_audit_log()
    assert len(entries) == 2
    types = {e["event_type"] for e in entries}
    assert "drift.alert" in types
    assert "promotion.decided" in types


def test_bridge_extracts_entity_id() -> None:
    bridge, bus, svc = _make_bridge()
    bridge.start()
    bus.publish(EventType.TRADE_INGESTED, {"trade_id": "t99"})
    _wait_processed(bridge, 1)
    bridge.stop()

    entries = svc.query_audit_log()
    assert len(entries) == 1
    assert entries[0]["entity_id"] == "t99"


def test_bridge_maps_entity_type_and_action() -> None:
    bridge, bus, svc = _make_bridge()
    bridge.start()
    bus.publish(EventType.RETRAIN_COMPLETED, {"request_id": "r1", "model_id": "m1"})
    _wait_processed(bridge, 1)
    bridge.stop()

    entries = svc.query_audit_log()
    assert len(entries) == 1
    assert entries[0]["entity_type"] == "retraining"
    assert entries[0]["action"] == "completed"


def test_bridge_processed_count() -> None:
    bridge, bus, svc = _make_bridge()
    bridge.start()
    for i in range(5):
        bus.publish(EventType.TRADE_INGESTED, {"trade_id": f"t{i}"})
    _wait_processed(bridge, 5)
    bridge.stop()
    assert bridge.processed_count == 5


def test_bridge_survives_governance_error() -> None:
    """Bridge should not crash if governance write fails."""
    bus = EventBus()
    db = GovernanceDB(GovernanceMockBackend())
    svc = GovernanceService(db)
    bridge = GovernanceEventBridge(bus, svc)
    bridge.start()

    # Close the DB to force an error
    db.close()

    bus.publish(EventType.TRADE_INGESTED, {"trade_id": "t1"})
    # Can't wait for processed_count since writes fail — just give it a moment
    time.sleep(0.2)
    bridge.stop()
    # Should not crash; processed count may be 0 due to error


def test_bridge_stop_is_idempotent() -> None:
    bridge, bus, svc = _make_bridge()
    bridge.start()
    bridge.stop()
    bridge.stop()  # Should not raise


def test_bridge_start_is_idempotent() -> None:
    bridge, bus, svc = _make_bridge()
    bridge.start()
    bridge.start()  # Should not start a second thread
    bridge.stop()


def test_bridge_handles_all_event_types() -> None:
    """Publish one of each event type and verify all are written."""
    bridge, bus, svc = _make_bridge()
    bridge.start()
    for et in EventType:
        bus.publish(et, {"test": True})
    _wait_processed(bridge, len(EventType))
    bridge.stop()

    entries = svc.query_audit_log(limit=100)
    assert len(entries) == len(EventType)
