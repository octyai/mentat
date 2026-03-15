"""Integration tests for cross-module governance flows (M-PRD-060 / Phase 9).

Each test exercises a multi-step flow spanning promotion decisions, lineage,
model cards, and the event bridge — all wired through GovernanceService with
an isolated in-memory database for test hermicity.
"""

from __future__ import annotations

import time

from mentat.api.event_bus import EventBus, EventType
from mentat.governance.db import GovernanceDB
from mentat.governance.event_bridge import GovernanceEventBridge
from mentat.governance.service import GovernanceService


def _make_service() -> GovernanceService:
    """Create an isolated GovernanceService backed by an in-memory SQLite DB."""
    db = GovernanceDB(":memory:")
    return GovernanceService(db)


# ---------------------------------------------------------------------------
# 1. Promotion decision -> audit log round-trip
# ---------------------------------------------------------------------------


def test_promotion_creates_audit_log() -> None:
    """When a promotion decision is persisted, an audit entry for that decision
    should be writable and retrievable from the same governance service."""
    svc = _make_service()

    # Persist a promotion decision
    decision = {
        "decision_id": "dec-001",
        "champion_id": "model-champion",
        "challenger_id": "model-challenger",
        "action": "promoted",
        "reason": "challenger sharpe 2.1 > champion 1.8",
        "metrics_comparison": {"sharpe_delta": 0.3, "drawdown_delta": -0.05},
        "auto_promoted": True,
        "rolled_back": False,
        "created_at": "2026-03-04T10:00:00+00:00",
    }
    svc.persist_decision(decision)

    # Verify the decision is retrievable
    stored = svc.get_decision("dec-001")
    assert stored is not None
    assert stored["action"] == "promoted"
    assert stored["auto_promoted"] is True
    assert stored["metrics_comparison"]["sharpe_delta"] == 0.3

    # Write an audit log entry referencing the decision
    log_id = svc.log_event(
        event_type="promotion.decided",
        actor="promotion-poller",
        entity_type="promotion",
        entity_id="dec-001",
        action="decided",
        details={
            "decision_id": "dec-001",
            "champion_id": "model-champion",
            "challenger_id": "model-challenger",
            "reason": decision["reason"],
        },
    )
    assert log_id

    # Query the audit log back by entity_id
    entries = svc.query_audit_log(entity_id="dec-001")
    assert len(entries) == 1
    assert entries[0]["log_id"] == log_id
    assert entries[0]["event_type"] == "promotion.decided"
    assert entries[0]["actor"] == "promotion-poller"
    assert entries[0]["details"]["decision_id"] == "dec-001"

    # Query by event_type too to confirm filter works
    by_type = svc.query_audit_log(event_type="promotion.decided")
    assert any(e["log_id"] == log_id for e in by_type)


# ---------------------------------------------------------------------------
# 2. Lineage chain traversal across 3 generations
# ---------------------------------------------------------------------------


def test_lineage_chain_traversal() -> None:
    """A chain of 3 models linked via parent_model_id should be fully traversable
    from the leaf back to the root, preserving all per-node metadata."""
    svc = _make_service()

    # Generation 0 — root (no parent)
    svc.record_lineage(
        model_id="gen0",
        parent_model_id="",
        dataset_hash="d-hash-gen0",
        feature_hash="f-hash-gen0",
        config_hash="c-hash-gen0",
        metadata={"generation": 0, "notes": "initial training run"},
    )

    # Generation 1 — child of gen0
    svc.record_lineage(
        model_id="gen1",
        parent_model_id="gen0",
        dataset_hash="d-hash-gen1",
        feature_hash="f-hash-gen0",   # same feature schema
        config_hash="c-hash-gen1",
        training_request_id="req-gen1",
        metadata={"generation": 1, "notes": "retrained on extended dataset"},
    )

    # Generation 2 — child of gen1 (leaf)
    svc.record_lineage(
        model_id="gen2",
        parent_model_id="gen1",
        dataset_hash="d-hash-gen2",
        feature_hash="f-hash-gen2",
        config_hash="c-hash-gen2",
        training_request_id="req-gen2",
        promotion_decision_id="dec-001",
        metadata={"generation": 2, "notes": "feature contract bump"},
    )

    # Traverse chain from leaf
    chain = svc.get_lineage_chain("gen2")

    # Chain is returned from leaf -> root
    model_ids = [c["model_id"] for c in chain]
    assert model_ids == ["gen2", "gen1", "gen0"], f"unexpected chain order: {model_ids}"

    # Verify metadata is preserved on each node
    gen2_node = chain[0]
    assert gen2_node["dataset_hash"] == "d-hash-gen2"
    assert gen2_node["feature_hash"] == "f-hash-gen2"
    assert gen2_node["metadata"]["generation"] == 2
    assert gen2_node["promotion_decision_id"] == "dec-001"

    gen1_node = chain[1]
    assert gen1_node["parent_model_id"] == "gen0"
    assert gen1_node["training_request_id"] == "req-gen1"

    gen0_node = chain[2]
    assert gen0_node["parent_model_id"] == ""   # root has no parent
    assert gen0_node["dataset_hash"] == "d-hash-gen0"

    # Cross-check with lineage graph
    graph = svc.get_lineage_graph("gen2")
    assert graph["root"] == "gen0"
    assert len(graph["nodes"]) == 3
    assert len(graph["edges"]) == 2

    edge_pairs = {(e["from"], e["to"]) for e in graph["edges"]}
    assert ("gen0", "gen1") in edge_pairs
    assert ("gen1", "gen2") in edge_pairs


# ---------------------------------------------------------------------------
# 3. Model card lifecycle — create, update, list
# ---------------------------------------------------------------------------


def test_model_card_lifecycle() -> None:
    """Model cards should support create, update (upsert), and listing with
    the latest data visible after each write."""
    svc = _make_service()

    # --- Create initial card for model-alpha ---
    card_id_v1 = svc.upsert_model_card(
        model_id="model-alpha",
        model_name="Alpha v1",
        model_type="lgbm_classifier",
        performance_metrics={"sharpe": 1.4, "max_drawdown": 0.12},
        feature_names=["f1", "f2", "f3"],
        hyperparameters={"n_estimators": 200, "learning_rate": 0.05},
        notes="initial card",
    )
    assert card_id_v1

    card = svc.get_model_card("model-alpha")
    assert card is not None
    assert card["model_name"] == "Alpha v1"
    assert card["performance_metrics"]["sharpe"] == 1.4
    assert card["feature_names"] == ["f1", "f2", "f3"]
    assert card["hyperparameters"]["n_estimators"] == 200
    assert card["notes"] == "initial card"

    # --- Update card for model-alpha (upsert by model_id) ---
    card_id_v2 = svc.upsert_model_card(
        model_id="model-alpha",
        model_name="Alpha v2",
        model_type="lgbm_classifier",
        performance_metrics={"sharpe": 1.7, "max_drawdown": 0.09},
        feature_names=["f1", "f2", "f3", "f4"],
        hyperparameters={"n_estimators": 300, "learning_rate": 0.03},
        notes="updated after retraining with f4",
    )
    assert card_id_v2  # new card_id generated even on update path

    updated = svc.get_model_card("model-alpha")
    assert updated is not None
    assert updated["model_name"] == "Alpha v2"
    assert updated["performance_metrics"]["sharpe"] == 1.7
    assert updated["feature_names"] == ["f1", "f2", "f3", "f4"]
    assert updated["notes"] == "updated after retraining with f4"

    # --- Create a second model card ---
    svc.upsert_model_card(
        model_id="model-beta",
        model_name="Beta v1",
        model_type="onnx_logistic",
        performance_metrics={"sharpe": 0.9},
        feature_names=["f1", "f2"],
    )

    # --- List all cards ---
    cards = svc.list_model_cards()
    assert len(cards) == 2
    model_ids_in_list = {c["model_id"] for c in cards}
    assert "model-alpha" in model_ids_in_list
    assert "model-beta" in model_ids_in_list

    # --- Verify only one record per model_id (upsert semantics) ---
    alpha_cards = [c for c in cards if c["model_id"] == "model-alpha"]
    assert len(alpha_cards) == 1
    assert alpha_cards[0]["model_name"] == "Alpha v2"


# ---------------------------------------------------------------------------
# 4. Event bridge -> audit log round-trip
# ---------------------------------------------------------------------------


def test_event_bridge_logging() -> None:
    """Events published to an EventBus should be forwarded by GovernanceEventBridge
    and appear in the audit log queryable via GovernanceService."""
    svc = _make_service()
    bus = EventBus()

    bridge = GovernanceEventBridge(bus=bus, governance=svc)
    bridge.start()

    try:
        # Publish a DRIFT_ALERT event carrying a model_id payload
        bus.publish(
            EventType.DRIFT_ALERT,
            payload={"model_id": "model-xyz", "drift_score": 0.42, "threshold": 0.30},
        )

        # Publish a PROMOTION_DECIDED event
        bus.publish(
            EventType.PROMOTION_DECIDED,
            payload={"decision_id": "dec-bridge-001", "action": "promoted"},
        )

        # Give the background thread time to drain the queue
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if bridge.processed_count >= 2:
                break
            time.sleep(0.05)

        assert bridge.processed_count >= 2, (
            f"bridge only processed {bridge.processed_count} events within timeout"
        )

        # Verify DRIFT_ALERT landed in audit log under entity_id "model-xyz"
        drift_entries = svc.query_audit_log(entity_id="model-xyz")
        assert len(drift_entries) >= 1
        drift_entry = drift_entries[0]
        assert drift_entry["event_type"] == EventType.DRIFT_ALERT.value
        assert drift_entry["entity_type"] == "model"
        assert drift_entry["action"] == "drift_detected"
        assert drift_entry["details"]["drift_score"] == 0.42

        # Verify PROMOTION_DECIDED landed under entity_id "dec-bridge-001"
        promo_entries = svc.query_audit_log(entity_id="dec-bridge-001")
        assert len(promo_entries) >= 1
        promo_entry = promo_entries[0]
        assert promo_entry["event_type"] == EventType.PROMOTION_DECIDED.value
        assert promo_entry["entity_type"] == "promotion"
        assert promo_entry["action"] == "decided"

        # Confirm both event types appear when filtering by event_type
        all_drift = svc.query_audit_log(event_type=EventType.DRIFT_ALERT.value)
        assert len(all_drift) >= 1

    finally:
        bridge.stop()
