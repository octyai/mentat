from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from mentat.api.singletons import _get_alerting_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(tags=["alerting"])


@router.get("/api/alerting/rules")
def alerting_list_rules() -> dict[str, Any]:
    """List all alert rules."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        return {"rules": [], "enabled": False}
    return {"rules": pipeline.list_rules(), "enabled": True}


@router.post("/api/alerting/rules")
def alerting_add_rule(body: dict[str, Any]) -> dict[str, Any]:
    """Add or update an alert rule."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Alerting not enabled (set MENTAT_ALERTING_ENABLED=true)")
    from mentat.alerting.rules import AlertRule, AlertDestination
    dests = []
    for d in body.get("destinations", []):
        dests.append(AlertDestination(
            destination_type=d.get("destination_type", "webhook"),
            url=d.get("url", ""),
            headers=d.get("headers", {}),
        ))
    rule = AlertRule(
        rule_id=body.get("rule_id", ""),
        name=body.get("name", ""),
        event_type_pattern=body.get("event_type_pattern", "*"),
        severity_min=body.get("severity_min", "warning"),
        cooldown_seconds=body.get("cooldown_seconds", 300),
        destinations=dests,
        enabled=body.get("enabled", True),
    )
    if not rule.rule_id:
        rule.rule_id = str(uuid4())
    pipeline.add_rule(rule)
    return {"rule_id": rule.rule_id, "status": "added"}


@router.delete("/api/alerting/rules/{rule_id}")
def alerting_delete_rule(rule_id: str) -> dict[str, Any]:
    """Delete an alert rule."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Alerting not enabled")
    removed = pipeline.remove_rule(rule_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found")
    return {"rule_id": rule_id, "status": "removed"}


@router.post("/api/alerting/test")
def alerting_test(body: dict[str, Any]) -> dict[str, Any]:
    """Test alert dispatch by publishing a test event."""
    from mentat.api.event_bus import get_event_bus, EventType
    bus = get_event_bus()
    if bus is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    event_type = body.get("event_type", "drift.alert")
    payload = body.get("payload", {"test": True, "severity": "warning"})
    try:
        bus.publish(EventType(event_type), payload)
        return {"status": "published", "event_type": event_type}
    except ValueError:
        return {"status": "published_raw", "event_type": event_type, "note": "Unknown event type; no bus delivery"}


@router.get("/api/alerting/stats")
def alerting_stats() -> dict[str, Any]:
    """Get alerting pipeline statistics."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        return {"enabled": False, "running": False}
    stats = pipeline.get_stats()
    stats["enabled"] = True
    return stats


# ---------------------------------------------------------------------------
# Dragonfly subscriber status (M-PRD-118)
# ---------------------------------------------------------------------------


@router.get("/api/dragonfly/subscriber/status")
def dragonfly_subscriber_status() -> dict[str, Any]:
    """Get Dragonfly subscriber stats, per-channel counts, and running state."""
    try:
        from mentat.api.dragonfly_subscriber import get_dragonfly_subscriber
        subscriber = get_dragonfly_subscriber()
        if subscriber is None:
            return {"enabled": False, "running": False}
        stats = subscriber.get_stats()
        stats["enabled"] = True
        return stats
    except ImportError:
        return {"enabled": False, "running": False, "error": "redis not installed"}


@router.get("/api/dragonfly/state")
def dragonfly_crank_state() -> dict[str, Any]:
    """Get current CrankStateCache snapshot (regime, risk, markets, etc.)."""
    try:
        from mentat.api.dragonfly_subscriber import get_crank_state_cache
        cache = get_crank_state_cache()
        if cache is None:
            return {"available": False}
        result = cache.to_dict()
        result["available"] = True
        return result
    except ImportError:
        return {"available": False, "error": "redis not installed"}
