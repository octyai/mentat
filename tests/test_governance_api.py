"""Tests for governance API endpoints (M-PRD-061)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from mentat.governance.db import GovernanceDB
from mentat.governance.service import (
    GovernanceService,
    init_governance_service,
    reset_governance_service,
)
from tests.test_governance_db import GovernanceMockBackend


def _get_app():
    reset_governance_service()
    db = GovernanceDB(GovernanceMockBackend())
    svc = init_governance_service(db)
    from mentat.api.app import app
    return app, svc


# ---------------------------------------------------------------------------
# Audit Log
# ---------------------------------------------------------------------------


def test_audit_log_empty() -> None:
    app, svc = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/audit-log")
    assert resp.status_code == 200
    assert resp.json()["entries"] == []
    reset_governance_service()


def test_audit_log_with_entries() -> None:
    app, svc = _get_app()
    svc.log_event("promotion.decided", entity_id="m1", action="promoted")
    svc.log_event("drift.alert", entity_id="m2", action="detected")
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/audit-log")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 2
    reset_governance_service()


def test_audit_log_filter_by_entity() -> None:
    app, svc = _get_app()
    svc.log_event("test", entity_id="m1")
    svc.log_event("test", entity_id="m2")
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/audit-log?entity_id=m1")
    assert resp.json()["count"] == 1
    reset_governance_service()


# ---------------------------------------------------------------------------
# Lineage
# ---------------------------------------------------------------------------


def test_lineage_chain() -> None:
    app, svc = _get_app()
    svc.record_lineage(model_id="m1")
    svc.record_lineage(model_id="m2", parent_model_id="m1")
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/lineage/m2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["depth"] == 2
    assert data["chain"][0]["model_id"] == "m2"
    reset_governance_service()


def test_lineage_graph() -> None:
    app, svc = _get_app()
    svc.record_lineage(model_id="m1")
    svc.record_lineage(model_id="m2", parent_model_id="m1")
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/lineage/m2/graph")
    assert resp.status_code == 200
    data = resp.json()
    assert data["root"] == "m1"
    assert len(data["edges"]) == 1
    reset_governance_service()


def test_lineage_empty() -> None:
    app, svc = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/lineage/nonexistent")
    assert resp.status_code == 200
    assert resp.json()["depth"] == 0
    reset_governance_service()


# ---------------------------------------------------------------------------
# Model Cards
# ---------------------------------------------------------------------------


def test_model_cards_list() -> None:
    app, svc = _get_app()
    svc.upsert_model_card(model_id="m1", model_name="Model A")
    svc.upsert_model_card(model_id="m2", model_name="Model B")
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/model-cards")
    assert resp.status_code == 200
    assert resp.json()["count"] == 2
    reset_governance_service()


def test_model_card_get() -> None:
    app, svc = _get_app()
    svc.upsert_model_card(model_id="m1", model_name="Test", performance_metrics={"sharpe": 1.5})
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/model-cards/m1")
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "Test"
    assert resp.json()["performance_metrics"]["sharpe"] == 1.5
    reset_governance_service()


def test_model_card_not_found() -> None:
    app, svc = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/model-cards/nonexistent")
    assert resp.status_code == 404
    reset_governance_service()


def test_model_card_upsert() -> None:
    app, svc = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post("/api/governance/model-cards/m1", json={
        "model_name": "Created via API",
        "model_type": "classifier",
    })
    assert resp.status_code == 200
    assert resp.json()["model_id"] == "m1"

    # Verify it was created
    resp2 = client.get("/api/governance/model-cards/m1")
    assert resp2.json()["model_name"] == "Created via API"
    reset_governance_service()


# ---------------------------------------------------------------------------
# Promotion Decisions
# ---------------------------------------------------------------------------


def test_promotion_decisions_list() -> None:
    app, svc = _get_app()
    svc.persist_decision({
        "decision_id": "d1", "champion_id": "m1", "challenger_id": "m2",
        "action": "promoted", "created_at": "2026-01-01T00:00:00+00:00",
    })
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/promotion-decisions")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    reset_governance_service()


def test_promotion_decision_get() -> None:
    app, svc = _get_app()
    svc.persist_decision({
        "decision_id": "d1", "champion_id": "m1", "challenger_id": "m2",
        "action": "promoted", "created_at": "2026-01-01T00:00:00+00:00",
    })
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/promotion-decisions/d1")
    assert resp.status_code == 200
    assert resp.json()["action"] == "promoted"
    reset_governance_service()


def test_promotion_decision_not_found() -> None:
    app, svc = _get_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/governance/promotion-decisions/nonexistent")
    assert resp.status_code == 404
    reset_governance_service()
