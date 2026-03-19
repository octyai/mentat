"""Governance database — PostgreSQL persistence for audit log, lineage, decisions, model cards."""

from __future__ import annotations

import json
import logging
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)


class GovernanceDB:
    """Governance database backed by PostgreSQL.

    Uses DatabaseBackend from mentat.db for thread-safe, dialect-agnostic access.
    Separate from ExecutionDB to keep different access patterns isolated.
    """

    def __init__(self, backend: DatabaseBackend) -> None:
        self._backend = backend
        self._init_schema()

    def _init_schema(self) -> None:
        self._backend.execute_script(get_schema("governance", self._backend.dialect))

    def close(self) -> None:
        pass  # Backend lifecycle is managed by the caller

    # -- Audit Log --

    def insert_audit_entry(self, entry: dict[str, Any]) -> None:
        """Insert an immutable audit log entry."""
        self._backend.execute(
            """INSERT INTO timeseries.audit_log
               (log_id, timestamp, event_type, actor, correlation_id,
                entity_type, entity_id, action, details,
                previous_state, new_state)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                entry["log_id"],
                entry["timestamp"],
                entry["event_type"],
                entry.get("actor", ""),
                entry.get("correlation_id", ""),
                entry.get("entity_type", ""),
                entry.get("entity_id", ""),
                entry.get("action", ""),
                json.dumps(entry.get("details", {}), default=str),
                json.dumps(entry.get("previous_state", {}), default=str),
                json.dumps(entry.get("new_state", {}), default=str),
            ),
        )

    def query_audit_log(
        self,
        entity_id: str | None = None,
        event_type: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query the audit log with optional filters."""
        query = "SELECT * FROM timeseries.audit_log WHERE 1=1"
        params: list[Any] = []
        if entity_id:
            query += " AND entity_id=%s"
            params.append(entity_id)
        if event_type:
            query += " AND event_type=%s"
            params.append(event_type)
        if since:
            query += " AND timestamp>=%s"
            params.append(since)
        query += " ORDER BY timestamp DESC LIMIT %s"
        params.append(limit)
        rows = self._backend.fetch_all(query, tuple(params))
        results = []
        for r in rows:
            d = dict(r)
            for jf in ("details", "previous_state", "new_state"):
                val = d.get(jf, "{}")
                if isinstance(val, str):
                    try:
                        d[jf] = json.loads(val)
                    except (json.JSONDecodeError, TypeError):
                        d[jf] = {}
            results.append(d)
        return results

    # -- Model Lineage --

    def insert_lineage(self, lineage: dict[str, Any]) -> None:
        """Insert a lineage record."""
        self._backend.execute(
            """INSERT INTO mentat.model_lineage
               (lineage_id, model_id, parent_model_id, dataset_hash,
                feature_hash, config_hash, training_request_id,
                promotion_decision_id, created_at, metadata)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                lineage["lineage_id"],
                lineage["model_id"],
                lineage.get("parent_model_id", ""),
                lineage.get("dataset_hash", ""),
                lineage.get("feature_hash", ""),
                lineage.get("config_hash", ""),
                lineage.get("training_request_id", ""),
                lineage.get("promotion_decision_id", ""),
                lineage["created_at"],
                json.dumps(lineage.get("metadata", {}), default=str),
            ),
        )

    def get_lineage(self, model_id: str) -> list[dict[str, Any]]:
        """Get all lineage records for a model."""
        rows = self._backend.fetch_all(
            "SELECT * FROM mentat.model_lineage WHERE model_id=%s ORDER BY created_at DESC",
            (model_id,),
        )
        return [self._parse_lineage_row(r) for r in rows]

    def get_lineage_by_id(self, lineage_id: str) -> dict[str, Any] | None:
        """Get a single lineage record by its ID."""
        row = self._backend.fetch_one(
            "SELECT * FROM mentat.model_lineage WHERE lineage_id=%s", (lineage_id,)
        )
        return self._parse_lineage_row(row) if row else None

    def get_lineage_chain(self, model_id: str) -> list[dict[str, Any]]:
        """Walk parent_model_id upward to build full lineage chain."""
        chain: list[dict[str, Any]] = []
        current = model_id
        visited: set[str] = set()
        while current and current not in visited:
            visited.add(current)
            row = self._backend.fetch_one(
                "SELECT * FROM mentat.model_lineage WHERE model_id=%s ORDER BY created_at DESC LIMIT 1",
                (current,),
            )
            if row is None:
                break
            entry = self._parse_lineage_row(row)
            chain.append(entry)
            current = entry.get("parent_model_id", "")
        return chain

    @staticmethod
    def _parse_lineage_row(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        val = d.get("metadata", "{}")
        if isinstance(val, str):
            try:
                d["metadata"] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                d["metadata"] = {}
        return d

    # -- Promotion Decisions --

    def insert_decision(self, decision: dict[str, Any]) -> None:
        """Insert a promotion decision."""
        self._backend.execute(
            """INSERT INTO mentat.promotion_decisions
               (decision_id, champion_id, challenger_id, action, reason,
                metrics, auto_promoted, rolled_back, rolled_back_at, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT(decision_id) DO UPDATE SET
                champion_id = EXCLUDED.champion_id,
                challenger_id = EXCLUDED.challenger_id,
                action = EXCLUDED.action,
                reason = EXCLUDED.reason,
                metrics = EXCLUDED.metrics,
                auto_promoted = EXCLUDED.auto_promoted,
                rolled_back = EXCLUDED.rolled_back,
                rolled_back_at = EXCLUDED.rolled_back_at""",
            (
                decision["decision_id"],
                decision["champion_id"],
                decision["challenger_id"],
                decision["action"],
                decision.get("reason", ""),
                json.dumps(decision.get("metrics_comparison", {}), default=str),
                decision.get("auto_promoted", False),
                decision.get("rolled_back", False),
                decision.get("rolled_back_at"),
                decision["created_at"],
            ),
        )

    def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        """Get a single promotion decision."""
        row = self._backend.fetch_one(
            "SELECT * FROM mentat.promotion_decisions WHERE decision_id=%s", (decision_id,)
        )
        return self._parse_decision_row(row) if row else None

    def list_decisions(self, limit: int = 100) -> list[dict[str, Any]]:
        """List promotion decisions (newest first)."""
        rows = self._backend.fetch_all(
            "SELECT * FROM mentat.promotion_decisions ORDER BY created_at DESC LIMIT %s",
            (limit,),
        )
        return [self._parse_decision_row(r) for r in rows]

    def update_rollback(self, decision_id: str, rolled_back_at: str) -> bool:
        """Mark a decision as rolled back."""
        rows_affected = self._backend.execute(
            "UPDATE mentat.promotion_decisions SET rolled_back=TRUE, rolled_back_at=%s WHERE decision_id=%s",
            (rolled_back_at, decision_id),
        )
        return rows_affected > 0

    @staticmethod
    def _parse_decision_row(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        val = d.pop("metrics", "{}")
        if isinstance(val, str):
            try:
                d["metrics_comparison"] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                d["metrics_comparison"] = {}
        else:
            d["metrics_comparison"] = val if isinstance(val, dict) else {}
        d["auto_promoted"] = bool(d.get("auto_promoted", False))
        d["rolled_back"] = bool(d.get("rolled_back", False))
        return d

    # -- Model Cards --

    def upsert_model_card(self, card: dict[str, Any]) -> None:
        """Insert or update a model card (keyed by model_id)."""
        self._backend.execute(
            """INSERT INTO mentat.model_cards
               (card_id, model_id, model_name, model_type, created_at, updated_at,
                training_data_summary, performance_metrics,
                feature_names, hyperparameters, lineage_id, notes)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT(model_id) DO UPDATE SET
                model_name=excluded.model_name,
                model_type=excluded.model_type,
                updated_at=excluded.updated_at,
                training_data_summary=excluded.training_data_summary,
                performance_metrics=excluded.performance_metrics,
                feature_names=excluded.feature_names,
                hyperparameters=excluded.hyperparameters,
                lineage_id=excluded.lineage_id,
                notes=excluded.notes""",
            (
                card["card_id"],
                card["model_id"],
                card.get("model_name", ""),
                card.get("model_type", ""),
                card["created_at"],
                card["updated_at"],
                json.dumps(card.get("training_data_summary", {}), default=str),
                json.dumps(card.get("performance_metrics", {}), default=str),
                json.dumps(card.get("feature_names", []), default=str),
                json.dumps(card.get("hyperparameters", {}), default=str),
                card.get("lineage_id", ""),
                card.get("notes", ""),
            ),
        )

    def get_model_card(self, model_id: str) -> dict[str, Any] | None:
        """Get a model card by model_id."""
        row = self._backend.fetch_one(
            "SELECT * FROM mentat.model_cards WHERE model_id=%s", (model_id,)
        )
        return self._parse_card_row(row) if row else None

    def list_model_cards(self, limit: int = 100) -> list[dict[str, Any]]:
        """List model cards (newest first by updated_at)."""
        rows = self._backend.fetch_all(
            "SELECT * FROM mentat.model_cards ORDER BY updated_at DESC LIMIT %s",
            (limit,),
        )
        return [self._parse_card_row(r) for r in rows]

    @staticmethod
    def _parse_card_row(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        for jf, key in [
            ("training_data_summary", "training_data_summary"),
            ("performance_metrics", "performance_metrics"),
            ("feature_names", "feature_names"),
            ("hyperparameters", "hyperparameters"),
        ]:
            val = d.get(jf, "{}")
            if isinstance(val, str):
                try:
                    d[key] = json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    d[key] = {} if key != "feature_names" else []
        return d
