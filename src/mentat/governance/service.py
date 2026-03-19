"""Governance service — audit log, lineage, promotion persistence, model cards."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from mentat.governance.db import GovernanceDB

logger = logging.getLogger(__name__)


class GovernanceService:
    """Facade over GovernanceDB providing higher-level governance operations."""

    def __init__(self, db: GovernanceDB) -> None:
        self._db = db

    @property
    def db(self) -> GovernanceDB:
        return self._db

    # ── Audit Log ──

    def log_event(
        self,
        event_type: str,
        actor: str = "",
        entity_type: str = "",
        entity_id: str = "",
        action: str = "",
        details: dict | None = None,
        previous_state: dict | None = None,
        new_state: dict | None = None,
        correlation_id: str = "",
    ) -> str:
        """Write an immutable audit log entry. Returns log_id."""
        log_id = str(uuid4())
        self._db.insert_audit_entry({
            "log_id": log_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "actor": actor,
            "correlation_id": correlation_id,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "action": action,
            "details": details or {},
            "previous_state": previous_state or {},
            "new_state": new_state or {},
        })
        return log_id

    def query_audit_log(
        self,
        entity_id: str | None = None,
        event_type: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self._db.query_audit_log(
            entity_id=entity_id,
            event_type=event_type,
            since=since,
            limit=limit,
        )

    # ── Model Lineage ──

    def record_lineage(
        self,
        model_id: str,
        parent_model_id: str = "",
        dataset_hash: str = "",
        feature_hash: str = "",
        config_hash: str = "",
        training_request_id: str = "",
        promotion_decision_id: str = "",
        metadata: dict | None = None,
    ) -> str:
        """Record a model lineage entry. Returns lineage_id."""
        lineage_id = str(uuid4())
        self._db.insert_lineage({
            "lineage_id": lineage_id,
            "model_id": model_id,
            "parent_model_id": parent_model_id,
            "dataset_hash": dataset_hash,
            "feature_hash": feature_hash,
            "config_hash": config_hash,
            "training_request_id": training_request_id,
            "promotion_decision_id": promotion_decision_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata or {},
        })
        return lineage_id

    def get_lineage_chain(self, model_id: str) -> list[dict[str, Any]]:
        """Walk parent_model_id upward to build full lineage chain."""
        return self._db.get_lineage_chain(model_id)

    def get_lineage_graph(self, model_id: str) -> dict[str, Any]:
        """Build a DAG representation of model lineage."""
        chain = self._db.get_lineage_chain(model_id)
        if not chain:
            return {"root": model_id, "nodes": [], "edges": []}
        nodes = []
        edges = []
        for entry in chain:
            nodes.append({
                "model_id": entry["model_id"],
                "lineage_id": entry["lineage_id"],
                "dataset_hash": entry.get("dataset_hash", ""),
                "feature_hash": entry.get("feature_hash", ""),
                "created_at": entry.get("created_at", ""),
            })
            parent = entry.get("parent_model_id", "")
            if parent:
                edges.append({
                    "from": parent,
                    "to": entry["model_id"],
                })
        root = chain[-1]["model_id"] if chain else model_id
        return {"root": root, "nodes": nodes, "edges": edges}

    # ── Promotion Decisions ──

    def persist_decision(self, decision: dict[str, Any]) -> None:
        """Persist a promotion decision to the governance DB."""
        self._db.insert_decision(decision)

    def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        return self._db.get_decision(decision_id)

    def list_decisions(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._db.list_decisions(limit=limit)

    def update_rollback(self, decision_id: str, rolled_back_at: str) -> bool:
        return self._db.update_rollback(decision_id, rolled_back_at)

    # ── Model Cards ──

    def upsert_model_card(
        self,
        model_id: str,
        model_name: str = "",
        model_type: str = "",
        training_data_summary: dict | None = None,
        performance_metrics: dict | None = None,
        feature_names: list[str] | None = None,
        hyperparameters: dict | None = None,
        lineage_id: str = "",
        notes: str = "",
    ) -> str:
        """Create or update a model card. Returns card_id."""
        now = datetime.now(timezone.utc).isoformat()
        card_id = str(uuid4())
        self._db.upsert_model_card({
            "card_id": card_id,
            "model_id": model_id,
            "model_name": model_name,
            "model_type": model_type,
            "created_at": now,
            "updated_at": now,
            "training_data_summary": training_data_summary or {},
            "performance_metrics": performance_metrics or {},
            "feature_names": feature_names or [],
            "hyperparameters": hyperparameters or {},
            "lineage_id": lineage_id,
            "notes": notes,
        })
        return card_id

    def get_model_card(self, model_id: str) -> dict[str, Any] | None:
        return self._db.get_model_card(model_id)

    def list_model_cards(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._db.list_model_cards(limit=limit)


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_governance_service: GovernanceService | None = None
_gov_lock = threading.Lock()


def get_governance_service() -> GovernanceService | None:
    """Return the global governance service, or None if not initialized."""
    return _governance_service


def init_governance_service(db: GovernanceDB | None = None) -> GovernanceService:
    """Initialize the global governance service (idempotent).

    If no GovernanceDB is provided, one is created using the shared
    backend from the global database factory.
    """
    global _governance_service
    with _gov_lock:
        if _governance_service is None:
            if db is None:
                from mentat.db.factory import get_backend
                db = GovernanceDB(get_backend())
            _governance_service = GovernanceService(db)
            logger.info("governance service initialized")
        return _governance_service


def reset_governance_service() -> None:
    """Reset the global governance service (for tests)."""
    global _governance_service
    with _gov_lock:
        _governance_service = None
