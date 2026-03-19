"""Tests for the governance service (M-PRD-060)."""

from __future__ import annotations

from mentat.governance.db import GovernanceDB
from mentat.governance.service import (
    GovernanceService,
    get_governance_service,
    init_governance_service,
    reset_governance_service,
)
from tests.test_governance_db import GovernanceMockBackend


def _make_service() -> GovernanceService:
    db = GovernanceDB(GovernanceMockBackend())
    return GovernanceService(db)


# ---------------------------------------------------------------------------
# Audit Log
# ---------------------------------------------------------------------------


def test_log_event_returns_log_id() -> None:
    svc = _make_service()
    log_id = svc.log_event(
        event_type="promotion.decided",
        actor="system",
        entity_type="model",
        entity_id="m1",
        action="promoted",
        details={"reason": "better sharpe"},
    )
    assert log_id
    entries = svc.query_audit_log(entity_id="m1")
    assert len(entries) == 1
    assert entries[0]["log_id"] == log_id
    assert entries[0]["details"]["reason"] == "better sharpe"


def test_query_audit_log_filters() -> None:
    svc = _make_service()
    svc.log_event(event_type="drift.alert", entity_id="m1")
    svc.log_event(event_type="retrain.requested", entity_id="m1")
    svc.log_event(event_type="drift.alert", entity_id="m2")

    by_entity = svc.query_audit_log(entity_id="m1")
    assert len(by_entity) == 2

    by_type = svc.query_audit_log(event_type="drift.alert")
    assert len(by_type) == 2


# ---------------------------------------------------------------------------
# Model Lineage
# ---------------------------------------------------------------------------


def test_record_and_get_lineage_chain() -> None:
    svc = _make_service()
    svc.record_lineage(model_id="m1", parent_model_id="")
    svc.record_lineage(model_id="m2", parent_model_id="m1", dataset_hash="abc")
    svc.record_lineage(model_id="m3", parent_model_id="m2", feature_hash="def")

    chain = svc.get_lineage_chain("m3")
    ids = [c["model_id"] for c in chain]
    assert ids == ["m3", "m2", "m1"]


def test_lineage_graph_structure() -> None:
    svc = _make_service()
    svc.record_lineage(model_id="m1", parent_model_id="")
    svc.record_lineage(model_id="m2", parent_model_id="m1")

    graph = svc.get_lineage_graph("m2")
    assert graph["root"] == "m1"
    assert len(graph["nodes"]) == 2
    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["from"] == "m1"
    assert graph["edges"][0]["to"] == "m2"


def test_lineage_graph_empty() -> None:
    svc = _make_service()
    graph = svc.get_lineage_graph("nonexistent")
    assert graph["root"] == "nonexistent"
    assert graph["nodes"] == []
    assert graph["edges"] == []


def test_record_lineage_with_hashes() -> None:
    svc = _make_service()
    lid = svc.record_lineage(
        model_id="m1",
        dataset_hash="d123",
        feature_hash="f456",
        config_hash="c789",
        metadata={"epochs": 10},
    )
    chain = svc.get_lineage_chain("m1")
    assert len(chain) == 1
    assert chain[0]["dataset_hash"] == "d123"
    assert chain[0]["metadata"]["epochs"] == 10


# ---------------------------------------------------------------------------
# Promotion Decisions
# ---------------------------------------------------------------------------


def test_persist_and_get_decision() -> None:
    svc = _make_service()
    decision = {
        "decision_id": "d1",
        "champion_id": "m1",
        "challenger_id": "m2",
        "action": "promoted",
        "reason": "better sharpe",
        "metrics_comparison": {"sharpe_delta": 0.3},
        "auto_promoted": True,
        "rolled_back": False,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    svc.persist_decision(decision)
    d = svc.get_decision("d1")
    assert d is not None
    assert d["action"] == "promoted"
    assert d["auto_promoted"] is True


def test_list_decisions() -> None:
    svc = _make_service()
    for i in range(5):
        svc.persist_decision({
            "decision_id": f"d{i}",
            "champion_id": "m1",
            "challenger_id": "m2",
            "action": "promoted",
            "created_at": f"2026-01-0{i + 1}T00:00:00+00:00",
        })
    decisions = svc.list_decisions(limit=3)
    assert len(decisions) == 3


def test_update_rollback() -> None:
    svc = _make_service()
    svc.persist_decision({
        "decision_id": "d1",
        "champion_id": "m1",
        "challenger_id": "m2",
        "action": "promoted",
        "rolled_back": False,
        "created_at": "2026-01-01T00:00:00+00:00",
    })
    ok = svc.update_rollback("d1", "2026-01-02T00:00:00+00:00")
    assert ok
    d = svc.get_decision("d1")
    assert d is not None
    assert d["rolled_back"] is True


# ---------------------------------------------------------------------------
# Model Cards
# ---------------------------------------------------------------------------


def test_upsert_and_get_model_card() -> None:
    svc = _make_service()
    card_id = svc.upsert_model_card(
        model_id="m1",
        model_name="TestModel",
        model_type="classifier",
        performance_metrics={"sharpe": 1.2},
        feature_names=["f1", "f2"],
        hyperparameters={"C": 1.0},
    )
    assert card_id
    card = svc.get_model_card("m1")
    assert card is not None
    assert card["model_name"] == "TestModel"
    assert card["feature_names"] == ["f1", "f2"]


def test_list_model_cards() -> None:
    svc = _make_service()
    svc.upsert_model_card(model_id="m1", model_name="A")
    svc.upsert_model_card(model_id="m2", model_name="B")
    cards = svc.list_model_cards()
    assert len(cards) == 2


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------


def test_singleton_init_and_reset() -> None:
    reset_governance_service()
    assert get_governance_service() is None

    db = GovernanceDB(GovernanceMockBackend())
    svc = init_governance_service(db)
    assert get_governance_service() is svc

    svc2 = init_governance_service()  # idempotent
    assert svc2 is svc

    reset_governance_service()
    assert get_governance_service() is None
