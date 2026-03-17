# Retraining queue: human-approved retraining triggers.

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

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
    """SQLite-backed retraining request queue with human approval gate.

    Uses lock-based serialization for thread-safe concurrent access.
    """

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._conn: sqlite3.Connection | None = None
        self._lock = __import__("threading").Lock()
        self._ensure_tables()

    def _get_conn(self) -> sqlite3.Connection:
        self._lock.acquire()
        if self._conn is None:
            self._conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=5.0,
            )
            self._conn.row_factory = sqlite3.Row
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA busy_timeout=5000")
        return self._conn

    def _return_conn(self, conn: sqlite3.Connection) -> None:
        self._lock.release()

    def _ensure_tables(self) -> None:
        conn = self._get_conn()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS retraining_requests (
                    request_id TEXT PRIMARY KEY,
                    model_id TEXT NOT NULL,
                    strategy_id TEXT DEFAULT '',
                    reason TEXT NOT NULL,
                    status TEXT DEFAULT 'pending_approval',
                    priority TEXT DEFAULT 'normal',
                    created_at TEXT NOT NULL,
                    approved_at TEXT,
                    approved_by TEXT,
                    completed_at TEXT,
                    details_json TEXT DEFAULT '{}'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_retrain_status
                ON retraining_requests(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_retrain_model
                ON retraining_requests(model_id)
            """)
            conn.commit()
        finally:
            self._return_conn(conn)

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def submit(self, request: RetrainingRequest) -> str:
        """Submit a retraining request. Always starts as pending_approval."""
        request.status = "pending_approval"
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO retraining_requests
                   (request_id, model_id, strategy_id, reason, status, priority,
                    created_at, approved_at, approved_by, completed_at, details_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (request.request_id, request.model_id, request.strategy_id,
                 request.reason, request.status, request.priority,
                 request.created_at, request.approved_at, request.approved_by,
                 request.completed_at, json.dumps(request.details, default=str)),
            )
            conn.commit()
            logger.info("retraining request submitted id=%s model=%s reason=%s",
                         request.request_id, request.model_id, request.reason)
            return request.request_id
        finally:
            self._return_conn(conn)

    def approve(self, request_id: str, approved_by: str = "human") -> bool:
        """Approve a retraining request. Only pending_approval can be approved."""
        conn = self._get_conn()
        try:
            now = _now_iso()
            cursor = conn.execute(
                """UPDATE retraining_requests SET status='approved', approved_at=?, approved_by=?
                   WHERE request_id=? AND status='pending_approval'""",
                (now, approved_by, request_id),
            )
            conn.commit()
            approved = cursor.rowcount > 0
            if approved:
                _try_emit("retrain.approved", {"request_id": request_id, "approved_by": approved_by})
                logger.info("retraining request approved id=%s by=%s", request_id, approved_by)
            return approved
        finally:
            self._return_conn(conn)

    def reject(self, request_id: str, rejected_by: str = "human") -> bool:
        """Reject a retraining request."""
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                """UPDATE retraining_requests SET status='rejected', approved_by=?
                   WHERE request_id=? AND status='pending_approval'""",
                (rejected_by, request_id),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            self._return_conn(conn)

    def complete(self, request_id: str) -> bool:
        """Mark an approved request as completed."""
        conn = self._get_conn()
        try:
            now = _now_iso()
            cursor = conn.execute(
                """UPDATE retraining_requests SET status='completed', completed_at=?
                   WHERE request_id=? AND status='approved'""",
                (now, request_id),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            self._return_conn(conn)

    def fail(self, request_id: str) -> bool:
        """Mark a request as failed."""
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                """UPDATE retraining_requests SET status='failed'
                   WHERE request_id=? AND status IN ('approved', 'pending_approval')""",
                (request_id,),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            self._return_conn(conn)

    def get(self, request_id: str) -> dict[str, Any] | None:
        """Get a retraining request by ID."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM retraining_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["details"] = json.loads(d.pop("details_json", "{}"))
            return d
        finally:
            self._return_conn(conn)

    def list_requests(
        self,
        status: str | None = None,
        model_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List retraining requests with optional filters."""
        conn = self._get_conn()
        try:
            query = "SELECT * FROM retraining_requests WHERE 1=1"
            params: list[Any] = []
            if status:
                query += " AND status=?"
                params.append(status)
            if model_id:
                query += " AND model_id=?"
                params.append(model_id)
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                d["details"] = json.loads(d.pop("details_json", "{}"))
                results.append(d)
            return results
        finally:
            self._return_conn(conn)


def maybe_trigger_retraining(
    model_id: str,
    strategy_id: str,
    alerts: list[Any],
    queue: RetrainingQueue,
) -> RetrainingRequest | None:
    """Maybe create a retraining request based on alerts.

    IMPORTANT: This function NEVER auto-runs training. It creates a
    pending_approval request that requires human approval.

    Args:
        model_id: Model that triggered alerts.
        strategy_id: Associated strategy.
        alerts: List of Alert objects from drift detection.
        queue: RetrainingQueue to submit to.

    Returns:
        RetrainingRequest if created, None if no action needed.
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
