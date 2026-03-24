from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from mentat.api.singletons import (
    _get_execution_db,
    _get_model_promoter,
    _get_snapshot_aggregator,
    _get_strategy_registry,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["snapshots"])


# ---------------------------------------------------------------------------
# Snapshot Aggregation
# ---------------------------------------------------------------------------


@router.post("/api/snapshots/aggregate/{model_id}")
def aggregate_model_snapshot(
    model_id: str,
    strategy_id: str = Query("", description="Strategy ID"),
) -> dict[str, Any]:
    """Aggregate a performance snapshot for a model."""
    aggregator = _get_snapshot_aggregator()
    db = _get_execution_db()
    result = aggregator.aggregate_model(db, model_id, strategy_id)
    return result.to_dict()


@router.get("/api/snapshots/summary/{model_id}")
def get_snapshot_summary(model_id: str) -> dict[str, Any]:
    """Get latest aggregation summary for a model."""
    aggregator = _get_snapshot_aggregator()
    summary = aggregator.get_summary(model_id)
    if summary is None:
        raise HTTPException(status_code=404, detail=f"No snapshots for model: {model_id}")
    return summary


@router.get("/api/snapshots/timeline/{model_id}")
def get_snapshot_timeline(
    model_id: str,
    limit: int = Query(50, ge=1, le=500, description="Max snapshots to return"),
) -> dict[str, Any]:
    """Get performance snapshot timeline for a model."""
    db = _get_execution_db()
    timeline = db.get_timeline(model_id, limit=limit)
    return {"model_id": model_id, "snapshots": timeline, "count": len(timeline)}


@router.get("/api/snapshots/history")
def get_aggregation_history(
    limit: int = Query(50, ge=1, le=500, description="Max results"),
) -> dict[str, Any]:
    """Get recent snapshot aggregation history."""
    aggregator = _get_snapshot_aggregator()
    return {"history": aggregator.get_history(limit=limit)}


# ---------------------------------------------------------------------------
# Model Promotion
# ---------------------------------------------------------------------------


class PromotionEvaluateRequest(BaseModel):
    champion_id: str = Field(..., description="Champion model/strategy ID")
    challenger_id: str = Field(..., description="Challenger model/strategy ID")
    ab_test_result: dict[str, Any] = Field(..., description="A/B test result dict with 'recommendation' key")


@router.post("/api/promotion/evaluate")
def evaluate_promotion(req: PromotionEvaluateRequest) -> dict[str, Any]:
    """Evaluate whether to promote challenger over champion based on A/B test results."""
    promoter = _get_model_promoter()
    registry = _get_strategy_registry()
    decision = promoter.evaluate(
        champion_id=req.champion_id,
        challenger_id=req.challenger_id,
        ab_test_result=req.ab_test_result,
        registry=registry,
    )
    return decision.to_dict()


@router.post("/api/promotion/rollback/{decision_id}")
def rollback_promotion(decision_id: str) -> dict[str, Any]:
    """Rollback a promotion decision."""
    promoter = _get_model_promoter()
    registry = _get_strategy_registry()
    decision = promoter.rollback(decision_id, registry=registry)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision not found: {decision_id}")
    return decision.to_dict()


@router.get("/api/promotion/history")
def get_promotion_history(
    limit: int = Query(50, ge=1, le=500, description="Max results"),
) -> dict[str, Any]:
    """Get promotion decision history."""
    promoter = _get_model_promoter()
    return {"history": promoter.get_history(limit=limit)}


@router.get("/api/promotion/decisions/{decision_id}")
def get_promotion_decision(decision_id: str) -> dict[str, Any]:
    """Get a specific promotion decision."""
    promoter = _get_model_promoter()
    decision = promoter.get_decision(decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision not found: {decision_id}")
    return decision
