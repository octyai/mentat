from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from mentat.api.singletons import _get_shared_backend

logger = logging.getLogger(__name__)

router = APIRouter(tags=["governance"])


@router.get("/api/governance/audit-log")
def governance_audit_log(
    entity_id: str | None = Query(None),
    event_type: str | None = Query(None),
    since: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """Query the immutable audit log."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    entries = svc.query_audit_log(entity_id=entity_id, event_type=event_type, since=since, limit=limit)
    return {"entries": entries, "count": len(entries)}


@router.get("/api/governance/lineage/{model_id}")
def governance_lineage(model_id: str) -> dict[str, Any]:
    """Get the lineage chain for a model."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    chain = svc.get_lineage_chain(model_id)
    return {"model_id": model_id, "chain": chain, "depth": len(chain)}


@router.get("/api/governance/lineage/{model_id}/graph")
def governance_lineage_graph(model_id: str) -> dict[str, Any]:
    """Get the lineage DAG for a model."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    return svc.get_lineage_graph(model_id)


@router.get("/api/governance/model-cards")
def governance_model_cards(
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """List all model cards."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    cards = svc.list_model_cards(limit=limit)
    return {"cards": cards, "count": len(cards)}


@router.get("/api/governance/model-cards/{model_id}")
def governance_model_card_get(model_id: str) -> dict[str, Any]:
    """Get a model card by model ID."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    card = svc.get_model_card(model_id)
    if card is None:
        raise HTTPException(status_code=404, detail=f"No model card for {model_id}")
    return card


@router.post("/api/governance/model-cards/{model_id}")
def governance_model_card_upsert(model_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create or update a model card."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    if body is None:
        body = {}
    card_id = svc.upsert_model_card(
        model_id=model_id,
        model_name=body.get("model_name", ""),
        model_type=body.get("model_type", ""),
        training_data_summary=body.get("training_data_summary"),
        performance_metrics=body.get("performance_metrics"),
        feature_names=body.get("feature_names"),
        hyperparameters=body.get("hyperparameters"),
        lineage_id=body.get("lineage_id", ""),
        notes=body.get("notes", ""),
    )
    return {"card_id": card_id, "model_id": model_id}


@router.get("/api/governance/promotion-decisions")
def governance_promotion_decisions(
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """List promotion decisions from governance DB."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    decisions = svc.list_decisions(limit=limit)
    return {"decisions": decisions, "count": len(decisions)}


@router.get("/api/governance/promotion-decisions/{decision_id}")
def governance_promotion_decision_get(decision_id: str) -> dict[str, Any]:
    """Get a single promotion decision."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    d = svc.get_decision(decision_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_id} not found")
    return d


@router.get("/api/migrations/status")
def migrations_status() -> dict[str, Any]:
    """Get migration status for all databases."""
    from mentat.migrations.runner import get_all_runners

    shared = _get_shared_backend()
    statuses = {}
    runners = get_all_runners()

    for name, runner in runners.items():
        try:
            statuses[name] = runner.get_status(shared)
        except Exception as e:
            statuses[name] = {"error": str(e)}

    return {"databases": statuses}
