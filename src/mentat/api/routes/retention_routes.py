from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from mentat.api.singletons import (
    _get_execution_db,
    _get_monitor_db,
    _get_retention_manager,
    _get_retraining_queue,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["retention"])


@router.get("/api/retention/policies")
def list_retention_policies() -> dict[str, Any]:
    """List all data retention policies with current TTL and status."""
    mgr = _get_retention_manager()
    return {"policies": mgr.get_policies()}


@router.put("/api/retention/policies/{policy_name}")
def update_retention_policy(
    policy_name: str,
    ttl_days: int | None = Query(None, ge=1, description="New TTL in days"),
    enabled: bool | None = Query(None, description="Enable or disable policy"),
) -> dict[str, Any]:
    """Update a retention policy's TTL or enabled status."""
    mgr = _get_retention_manager()
    result = mgr.update_policy(policy_name, ttl_days=ttl_days, enabled=enabled)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Policy not found: {policy_name}")
    return result


@router.post("/api/retention/purge")
def trigger_retention_purge() -> dict[str, Any]:
    """Manually trigger retention purge across all data stores."""
    mgr = _get_retention_manager()
    # Gather available resources
    job_stores: list[Any] = []
    # We can add job stores here when they're wired

    execution_db = None
    try:
        execution_db = _get_execution_db()
    except Exception:
        pass

    monitor_db = None
    try:
        monitor_db = _get_monitor_db()
    except Exception:
        pass

    retraining_queue = None
    try:
        retraining_queue = _get_retraining_queue()
    except Exception:
        pass

    results = mgr.purge_all(
        job_stores=job_stores,
        execution_db=execution_db,
        monitor_db=monitor_db,
        retraining_queue=retraining_queue,
    )
    return {"results": results, "total_purged": sum(r["records_purged"] for r in results)}


@router.get("/api/retention/history")
def get_retention_history(
    limit: int = Query(50, ge=1, le=500, description="Max results to return"),
) -> dict[str, Any]:
    """Get recent retention purge history."""
    mgr = _get_retention_manager()
    return {"history": mgr.get_history(limit=limit)}
