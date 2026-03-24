from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from mentat.api.singletons import _get_discovery_pipeline, _get_migration_tracker

router = APIRouter(tags=["discovery"])


@router.post("/api/discovery/scan")
def discovery_scan() -> dict[str, Any]:
    """Trigger a manual leader discovery scan."""
    pipeline = _get_discovery_pipeline()
    status = pipeline.run_scan()
    return status.to_dict()


@router.get("/api/discovery/status")
def discovery_status() -> dict[str, Any]:
    """Get current discovery pipeline status."""
    pipeline = _get_discovery_pipeline()
    return pipeline.status.to_dict()


@router.get("/api/discovery/candidates")
def discovery_candidates(
    min_quality: float = Query(0.0, ge=0.0),
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """List discovered leader candidates."""
    pipeline = _get_discovery_pipeline()
    candidates = pipeline.candidates
    if min_quality > 0:
        candidates = [c for c in candidates if c.quality_score >= min_quality]
    return [c.to_dict() for c in candidates[:limit]]


# ---------------------------------------------------------------------------
# Migration tracker
# ---------------------------------------------------------------------------


@router.post("/api/migration/scan")
def migration_scan(
    address: str = Query(..., description="Leader wallet address to scan"),
    portfolio_usd: float | None = Query(None, description="Known portfolio value in USD"),
    fleet: bool = Query(False, description="Enable recursive fleet detection"),
) -> dict[str, Any]:
    """Scan a leader wallet for fund migrations and alias detection."""
    tracker = _get_migration_tracker()
    if fleet:
        result = tracker.scan_fleet(address, portfolio_usd=portfolio_usd)
        return result.to_dict()
    result = tracker.scan_leader(address, portfolio_usd=portfolio_usd)
    return result.to_dict()


@router.get("/api/migration/aliases")
def migration_aliases(
    address: str = Query(..., description="Leader address to look up aliases for"),
) -> list[dict[str, Any]]:
    """Get known aliases for a leader address."""
    tracker = _get_migration_tracker()
    if tracker._db is None:
        return []
    aliases = tracker._db.get_aliases(address)
    return [a.to_dict() for a in aliases]
