from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from mentat.api.singletons import _get_retraining_queue

router = APIRouter(tags=["retraining"])


class CreateRetrainingBody(BaseModel):
    """Body for creating a retraining request manually."""

    model_id: str = Field(..., description="Model ID to retrain")
    strategy_id: str = Field("", description="Associated strategy ID")
    reason: str = Field("manual", description="Reason: performance_degradation, prediction_drift, consecutive_losses, manual")
    priority: str = Field("normal", description="Priority: low, normal, high, critical")
    details: dict[str, Any] = Field(default_factory=dict, description="Additional details/context")


@router.post("/api/retraining/requests")
def create_retraining_request(body: CreateRetrainingBody) -> dict[str, Any]:
    """Create a retraining request (pending human approval).

    This is the standalone create endpoint for external callers (e.g. Crank)
    to request retraining when local drift is detected.
    """
    from mentat.execution.retraining import RetrainingRequest

    queue = _get_retraining_queue()
    request = RetrainingRequest(
        request_id=str(uuid4()),
        model_id=body.model_id,
        strategy_id=body.strategy_id,
        reason=body.reason,
        priority=body.priority,
        details=body.details,
    )
    queue.submit(request)
    return request.to_dict()


@router.get("/api/retraining/requests")
def list_retraining_requests(
    status: str | None = Query(None, description="Filter by status: pending_approval, approved, rejected, completed, failed"),
    model_id: str | None = Query(None, description="Filter by model_id"),
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """List retraining requests, optionally filtered by status and model_id."""
    queue = _get_retraining_queue()
    return queue.list_requests(status=status, model_id=model_id, limit=limit)


class ApproveRetrainingBody(BaseModel):
    """Optional body for approving a retraining request."""

    approved_by: str = "human"


@router.post("/api/retraining/requests/{request_id}/approve")
def approve_retraining_request(request_id: str, body: ApproveRetrainingBody | None = None) -> dict[str, Any]:
    """Approve a pending retraining request. Only pending_approval requests can be approved."""
    queue = _get_retraining_queue()
    approved_by = (body.approved_by if body else None) or "human"
    approved = queue.approve(request_id, approved_by=approved_by)
    if not approved:
        raise HTTPException(
            status_code=404,
            detail=f"Retraining request not found or not in pending_approval state: {request_id}",
        )
    entry = queue.get(request_id)
    return entry or {"request_id": request_id, "status": "approved"}


@router.post("/api/retraining/requests/{request_id}/reject")
def reject_retraining_request(request_id: str) -> dict[str, Any]:
    """Reject a pending retraining request."""
    queue = _get_retraining_queue()
    rejected = queue.reject(request_id)
    if not rejected:
        raise HTTPException(
            status_code=404,
            detail=f"Retraining request not found or not in pending_approval state: {request_id}",
        )
    entry = queue.get(request_id)
    return entry or {"request_id": request_id, "status": "rejected"}
