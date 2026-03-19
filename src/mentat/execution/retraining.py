# Retraining queue: human-approved retraining triggers.

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    """Emit an event to the bus if available. Never raises."""
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class RetrainingRequest:
    """A retraining request requiring human approval."""
    request_id: str
    model_id: str
    strategy_id: str
    reason: str  # "performance_degradation" | "prediction_drift" | "consecutive_losses" | "manual"
    status: str = "pending_approval"  # "pending_approval" | "approved" | "rejected" | "completed" | "failed"
    priority: str = "normal"  # "low" | "normal" | "high" | "critical"
    created_at: str = field(default_factory=_now_iso)
    approved_at: str | None = None
    approved_by: str | None = None
    completed_at: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "model_id": self.model_id,
            "strategy_id": self.strategy_id,
            "reason": self.reason,
            "status": self.status,
            "priority": self.priority,
            "created_at": self.created_at,
            "approved_at": self.approved_at,
            "approved_by": self.approved_by,
            "completed_at": self.completed_at,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RetrainingRequest:
        return cls(
            request_id=data.get("request_id", str(uuid4())),
            model_id=data.get("model_id", ""),
            strategy_id=data.get("strategy_id", ""),
            reason=data.get("reason", "manual"),
            status=data.get("status", "pending_approval"),
            priority=data.get("priority", "normal"),
            created_at=data.get("created_at", _now_iso()),
            approved_at=data.get("approved_at"),
            approved_by=data.get("approved_by"),
            completed_at=data.get("completed_at"),
            details=data.get("details", {}),
        )


class RetrainingQueue:
    """Database-backed retraining request queue with human approval gate.

    Requires a DatabaseBackend instance (PostgreSQL).
    """

    def __init__(self, backend: DatabaseBackend) -> None:
        self._backend = backend
        self._backend.execute_script(get_schema("retraining", self._backend.dialect))

    def close(self) -> None:
        pass  # Backend lifecycle is managed by the caller

    def submit(self, request: RetrainingRequest) -> str:
        """Submit a retraining request. Always starts as pending_approval."""
        request.status = "pending_approval"
        self._backend.execute(
            """INSERT INTO mentat.retraining_requests
               (request_id, model_id, strategy_id, reason, status, priority,
                created_at, approved_at, approved_by, completed_at, details)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT(request_id) DO UPDATE SET
                model_id = EXCLUDED.model_id,
                strategy_id = EXCLUDED.strategy_id,
                reason = EXCLUDED.reason,
                status = EXCLUDED.status,
                priority = EXCLUDED.priority,
                approved_at = EXCLUDED.approved_at,
                approved_by = EXCLUDED.approved_by,
                completed_at = EXCLUDED.completed_at,
                details = EXCLUDED.details""",
            (request.request_id, request.model_id, request.strategy_id,
             request.reason, request.status, request.priority,
             request.created_at, request.approved_at, request.approved_by,
             request.completed_at, json.dumps(request.details, default=str)),
        )
        logger.info("retraining request submitted id=%s model=%s reason=%s",
                     request.request_id, request.model_id, request.reason)
        return request.request_id

    def approve(self, request_id: str, approved_by: str = "human") -> bool:
        """Approve a retraining request. Only pending_approval can be approved."""
        now = _now_iso()
        rowcount = self._backend.execute(
            """UPDATE mentat.retraining_requests SET status='approved', approved_at=%s, approved_by=%s
               WHERE request_id=%s AND status='pending_approval'""",
            (now, approved_by, request_id),
        )
        approved = rowcount > 0
        if approved:
            _try_emit("retrain.approved", {"request_id": request_id, "approved_by": approved_by})
            logger.info("retraining request approved id=%s by=%s", request_id, approved_by)
        return approved

    def reject(self, request_id: str, rejected_by: str = "human") -> bool:
        """Reject a retraining request."""
        rowcount = self._backend.execute(
            """UPDATE mentat.retraining_requests SET status='rejected', approved_by=%s
               WHERE request_id=%s AND status='pending_approval'""",
            (rejected_by, request_id),
        )
        return rowcount > 0

    def complete(self, request_id: str) -> bool:
        """Mark an approved request as completed."""
        now = _now_iso()
        rowcount = self._backend.execute(
            """UPDATE mentat.retraining_requests SET status='completed', completed_at=%s
               WHERE request_id=%s AND status='approved'""",
            (now, request_id),
        )
        return rowcount > 0

    def fail(self, request_id: str) -> bool:
        """Mark a request as failed."""
        rowcount = self._backend.execute(
            """UPDATE mentat.retraining_requests SET status='failed'
               WHERE request_id=%s AND status IN ('approved', 'pending_approval')""",
            (request_id,),
        )
        return rowcount > 0

    def get(self, request_id: str) -> dict[str, Any] | None:
        """Get a retraining request by ID."""
        row = self._backend.fetch_one(
            "SELECT * FROM mentat.retraining_requests WHERE request_id=%s",
            (request_id,),
        )
        if row is None:
            return None
        d = dict(row)
        val = d.get("details", "{}")
        if isinstance(val, str):
            try:
                d["details"] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                d["details"] = {}
        return d

    def list_requests(
        self,
        status: str | None = None,
        model_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List retraining requests with optional filters."""
        query = "SELECT * FROM mentat.retraining_requests WHERE 1=1"
        params: list[Any] = []
        if status:
            query += " AND status=%s"
            params.append(status)
        if model_id:
            query += " AND model_id=%s"
            params.append(model_id)
        query += " ORDER BY created_at DESC LIMIT %s"
        params.append(limit)
        rows = self._backend.fetch_all(query, tuple(params))
        results = []
        for r in rows:
            d = dict(r)
            val = d.get("details", "{}")
            if isinstance(val, str):
                try:
                    d["details"] = json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    d["details"] = {}
            results.append(d)
        return results


def maybe_trigger_retraining(
    model_id: str,
    strategy_id: str,
    alerts: list[Any],
    queue: RetrainingQueue,
) -> RetrainingRequest | None:
    """Maybe create a retraining request based on alerts.

    IMPORTANT: This function NEVER auto-runs training. It creates a
    pending_approval request that requires human approval.
    """
    if not alerts:
        return None

    # Check if there's already a pending request for this model
    existing = queue.list_requests(status="pending_approval", model_id=model_id)
    if existing:
        logger.info("retraining request already pending for model=%s, skipping", model_id)
        return None

    # Determine reason and priority from alerts
    critical_alerts = [a for a in alerts if getattr(a, "severity", "") == "critical"]
    warning_alerts = [a for a in alerts if getattr(a, "severity", "") == "warning"]

    if critical_alerts:
        reason = "performance_degradation"
        priority = "critical"
    elif warning_alerts:
        reason = "prediction_drift"
        priority = "high"
    else:
        reason = "monitoring_alert"
        priority = "normal"

    # Map alert types to more specific reasons
    alert_types = {getattr(a, "alert_type", "") for a in alerts}
    if "consecutive_losses" in alert_types:
        reason = "consecutive_losses"
    elif "prediction_accuracy_drift" in alert_types:
        reason = "prediction_drift"
    elif "live_performance_drift" in alert_types:
        reason = "performance_degradation"

    request = RetrainingRequest(
        request_id=str(uuid4()),
        model_id=model_id,
        strategy_id=strategy_id,
        reason=reason,
        priority=priority,
        details={
            "n_alerts": len(alerts),
            "alert_types": list(alert_types),
            "alert_messages": [getattr(a, "message", "") for a in alerts[:5]],
        },
    )

    queue.submit(request)
    _try_emit("retrain.requested", {
        "request_id": request.request_id,
        "model_id": model_id,
        "reason": reason,
        "priority": priority,
    })
    logger.info("retraining request created id=%s model=%s reason=%s priority=%s",
                 request.request_id, model_id, reason, priority)
    return request
