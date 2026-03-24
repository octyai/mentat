from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from mentat.api.singletons import _get_scheduler

logger = logging.getLogger(__name__)

router = APIRouter(tags=["scheduler"])


@router.get("/api/scheduler/status")
def scheduler_status() -> dict[str, Any]:
    """Get scheduler status and all job statuses."""
    sched = _get_scheduler()
    return sched.get_status()


@router.post("/api/scheduler/start")
def scheduler_start() -> dict[str, Any]:
    """Start the background scheduler."""
    sched = _get_scheduler()
    sched.start()
    return sched.get_status()


@router.post("/api/scheduler/stop")
def scheduler_stop() -> dict[str, Any]:
    """Stop the background scheduler."""
    sched = _get_scheduler()
    sched.stop()
    return sched.get_status()


@router.post("/api/scheduler/jobs/{job_id}/trigger")
def scheduler_trigger_job(job_id: str) -> dict[str, Any]:
    """Manually trigger a scheduled job to run immediately."""
    sched = _get_scheduler()
    result = sched.trigger_job(job_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return result


@router.put("/api/scheduler/jobs/{job_id}")
def scheduler_configure_job(
    job_id: str,
    interval_seconds: int | None = Query(None, ge=10, description="Job interval in seconds"),
    enabled: bool | None = Query(None, description="Enable or disable job"),
) -> dict[str, Any]:
    """Configure a scheduled job's interval or enabled status."""
    sched = _get_scheduler()
    result = sched.configure_job(job_id, interval_seconds=interval_seconds, enabled=enabled)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return result
