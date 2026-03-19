"""Integration tests for cross-module governance flows (M-PRD-060 / Phase 9).

Each test exercises a multi-step flow spanning promotion decisions, lineage,
model cards, and the event bridge — all wired through GovernanceService with
an isolated GovernanceMockBackend for test hermicity (no live PG required).
"""

from __future__ import annotations

import threading
import time
from typing import Any

from mentat.api.event_bus import EventBus, EventType
from mentat.governance.db import GovernanceDB
from mentat.governance.event_bridge import GovernanceEventBridge
from mentat.governance.service import GovernanceService


# ---------------------------------------------------------------------------
# GovernanceMockBackend (self-contained copy for integration tests)
# ---------------------------------------------------------------------------


class _GovernanceMockBackend:
    """Full-fidelity in-memory mock backend for GovernanceDB integration tests."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        self._audit: list[dict[str, Any]] = []
        self._lineage: list[dict[str, Any]] = []
        self._decisions: dict[str, dict[str, Any]] = {}
        self._cards: dict[str, dict[str, Any]] = {}

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()
        with self._lock:
            if "timeseries.audit_log" in s and s.startswith("insert"):
                (log_id, timestamp, event_type, actor, correlation_id,
                 entity_type, entity_id, action, details,
                 previous_state, new_state) = params
                for row in self._audit:
                    if row["log_id"] == log_id:
                        raise Exception(f"duplicate log_id {log_id}")
                self._audit.append({
                    "log_id": log_id, "timestamp": timestamp,
                    "event_type": event_type, "actor": actor,
                    "correlation_id": correlation_id, "entity_type": entity_type,
                    "entity_id": entity_id, "action": action,
                    "details": details, "previous_state": previous_state,
                    "new_state": new_state,
                })
                return 1
            if "mentat.model_lineage" in s and s.startswith("insert"):
                (lineage_id, model_id, parent_model_id, dataset_hash,
                 feature_hash, config_hash, training_request_id,
                 promotion_decision_id, created_at, metadata) = params
                self._lineage.append({
                    "lineage_id": lineage_id, "model_id": model_id,
                    "parent_model_id": parent_model_id, "dataset_hash": dataset_hash,
                    "feature_hash": feature_hash, "config_hash": config_hash,
                    "training_request_id": training_request_id,
                    "promotion_decision_id": promotion_decision_id,
                    "created_at": created_at, "metadata": metadata,
                })
                return 1
            if "mentat.promotion_decisions" in s and s.startswith("insert"):
                (decision_id, champion_id, challenger_id, action, reason,
                 metrics, auto_promoted, rolled_back, rolled_back_at, created_at) = params
                self._decisions[decision_id] = {
                    "decision_id": decision_id, "champion_id": champion_id,
                    "challenger_id": challenger_id, "action": action,
                    "reason": reason, "metrics": metrics,
                    "auto_promoted": bool(auto_promoted),
                    "rolled_back": bool(rolled_back),
                    "rolled_back_at": rolled_back_at,
                    "created_at": created_at,
                }
                return 1
            if "mentat.promotion_decisions" in s and "set rolled_back" in s:
                rolled_back_at, decision_id = params
                if decision_id in self._decisions:
                    self._decisions[decision_id]["rolled_back"] = True
                    self._decisions[decision_id]["rolled_back_at"] = rolled_back_at
                    return 1
                return 0
            if "mentat.model_cards" in s and s.startswith("insert"):
                (card_id, model_id, model_name, model_type, created_at, updated_at,
                 training_data_summary, performance_metrics,
                 feature_names, hyperparameters, lineage_id, notes) = params
                self._cards[model_id] = {
                    "card_id": card_id, "model_id": model_id,
                    "model_name": model_name, "model_type": model_type,
                    "created_at": created_at, "updated_at": updated_at,
                    "training_data_summary": training_data_summary,
                    "performance_metrics": performance_metrics,
                    "feature_names": feature_names,
                    "hyperparameters": hyperparameters,
                    "lineage_id": lineage_id, "notes": notes,
                }
                return 1
        return 0

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("backend is closed")
        s = sql.strip().lower()
        with self._lock:
            if "timeseries.audit_log" in s:
                rows = list(self._audit)
                params_list = list(params)
                idx = 0
                if "and entity_id=%s" in s:
                    rows = [r for r in rows if r["entity_id"] == params_list[idx]]
                    idx += 1
                if "and event_type=%s" in s:
                    rows = [r for r in rows if r["event_type"] == params_list[idx]]
                    idx += 1
                if "and timestamp>=%s" in s:
                    rows = [r for r in rows if r["timestamp"] >= params_list[idx]]
                    idx += 1
                limit = int(params_list[idx]) if idx < len(params_list) else 100
                rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
                return rows[:limit]
            if "mentat.model_lineage" in s and "where model_id=%s" in s:
                model_id = params[0]
                rows = [r for r in self._lineage if r["model_id"] == model_id]
                rows = sorted(rows, key=lambda r: r["created_at"], reverse=True)
                return rows[:1] if "limit 1" in s else rows
            if "mentat.model_lineage" in s and "where lineage_id=%s" in s:
                return [r for r in self._lineage if r["lineage_id"] == params[0]]
            if "mentat.promotion_decisions" in s and "where decision_id=%s" in s:
                row = self._decisions.get(params[0])
                return [row] if row else []
            if "mentat.promotion_decisions" in s and "order by created_at" in s:
                limit = int(params[0]) if params else 100
                rows = sorted(self._decisions.values(), key=lambda r: r["created_at"], reverse=True)
                return list(rows[:limit])
            if "mentat.model_cards" in s and "where model_id=%s" in s:
                row = self._cards.get(params[0])
                return [row] if row else []
            if "mentat.model_cards" in s and "order by updated_at" in s:
                limit = int(params[0]) if params else 100
                rows = sorted(self._cards.values(), key=lambda r: r["updated_at"], reverse=True)
                return list(rows[:limit])
        return []

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        total = 0
        for p in params_list:
            total += self.execute(sql, p)
        return total

    def execute_script(self, sql: str) -> None:
        pass

    def close(self) -> None:
        self._closed = True

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed


def _make_service() -> GovernanceService:
    """Create an isolated GovernanceService backed by an in-memory mock backend."""
    db = GovernanceDB(_GovernanceMockBackend())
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
