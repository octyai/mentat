"""Governance database — SQLite persistence for audit log, lineage, decisions, model cards."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from mentat.execution.pool import ConnectionPool

logger = logging.getLogger(__name__)

_SCHEMA = """\
CREATE TABLE IF NOT EXISTS audit_log (
    log_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    correlation_id TEXT NOT NULL DEFAULT '',
    entity_type TEXT NOT NULL DEFAULT '',
    entity_id TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL DEFAULT '',
    details_json TEXT DEFAULT '{}',
    previous_state_json TEXT DEFAULT '{}',
    new_state_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS model_lineage (
    lineage_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    parent_model_id TEXT DEFAULT '',
    dataset_hash TEXT DEFAULT '',
    feature_hash TEXT DEFAULT '',
    config_hash TEXT DEFAULT '',
    training_request_id TEXT DEFAULT '',
    promotion_decision_id TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    metadata_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS promotion_decisions (
    decision_id TEXT PRIMARY KEY,
    champion_id TEXT NOT NULL,
    challenger_id TEXT NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    metrics_json TEXT DEFAULT '{}',
    auto_promoted INTEGER DEFAULT 0,
    rolled_back INTEGER DEFAULT 0,
    rolled_back_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_cards (
    card_id TEXT PRIMARY KEY,
    model_id TEXT UNIQUE NOT NULL,
    model_name TEXT NOT NULL DEFAULT '',
    model_type TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    training_data_summary_json TEXT DEFAULT '{}',
    performance_metrics_json TEXT DEFAULT '{}',
    feature_names_json TEXT DEFAULT '[]',
    hyperparameters_json TEXT DEFAULT '{}',
    lineage_id TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity_id);
CREATE INDEX IF NOT EXISTS idx_audit_event_type ON audit_log(event_type);
CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_lineage_model ON model_lineage(model_id);
CREATE INDEX IF NOT EXISTS idx_lineage_parent ON model_lineage(parent_model_id);
CREATE INDEX IF NOT EXISTS idx_decisions_created ON promotion_decisions(created_at);
CREATE INDEX IF NOT EXISTS idx_cards_model ON model_cards(model_id);
"""


class GovernanceDB:
    """SQLite-backed governance database.

    Uses ConnectionPool from execution.pool for thread-safe access.
    Separate from ExecutionDB to keep different access patterns isolated.
    """

    def __init__(self, db_path: str | Path | None = None, *, pool: ConnectionPool | None = None):
        if db_path is None:
            db_path = os.environ.get("MENTAT_GOVERNANCE_DB_PATH", "governance.db")
        self.db_path = str(db_path)
        self._pool = pool
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._ensure_tables()

    def _get_conn(self) -> sqlite3.Connection:
        if self._pool is not None:
            return self._pool.get_connection()
        # Serialize access to the shared connection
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
        if self._pool is not None:
            self._pool.return_connection(conn)
        else:
            self._lock.release()

    def _ensure_tables(self) -> None:
        conn = self._get_conn()
        try:
            conn.executescript(_SCHEMA)
            conn.commit()
        finally:
            self._return_conn(conn)

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Audit Log ──

    def insert_audit_entry(self, entry: dict[str, Any]) -> None:
        """Insert an immutable audit log entry."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT INTO audit_log
                   (log_id, timestamp, event_type, actor, correlation_id,
                    entity_type, entity_id, action, details_json,
                    previous_state_json, new_state_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
            conn.commit()
        finally:
            self._return_conn(conn)

    def query_audit_log(
        self,
        entity_id: str | None = None,
        event_type: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query the audit log with optional filters."""
        conn = self._get_conn()
        try:
            query = "SELECT * FROM audit_log WHERE 1=1"
            params: list[Any] = []
            if entity_id:
                query += " AND entity_id=?"
                params.append(entity_id)
            if event_type:
                query += " AND event_type=?"
                params.append(event_type)
            if since:
                query += " AND timestamp>=?"
                params.append(since)
            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                for jf in ("details_json", "previous_state_json", "new_state_json"):
                    key = jf.replace("_json", "")
                    try:
                        d[key] = json.loads(d.pop(jf, "{}"))
                    except (json.JSONDecodeError, TypeError):
                        d[key] = {}
                results.append(d)
            return results
        finally:
            self._return_conn(conn)

    # ── Model Lineage ──

    def insert_lineage(self, lineage: dict[str, Any]) -> None:
        """Insert a lineage record."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT INTO model_lineage
                   (lineage_id, model_id, parent_model_id, dataset_hash,
                    feature_hash, config_hash, training_request_id,
                    promotion_decision_id, created_at, metadata_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_lineage(self, model_id: str) -> list[dict[str, Any]]:
        """Get all lineage records for a model."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT * FROM model_lineage WHERE model_id=? ORDER BY created_at DESC",
                (model_id,),
            ).fetchall()
            return [self._parse_lineage_row(r) for r in rows]
        finally:
            self._return_conn(conn)

    def get_lineage_by_id(self, lineage_id: str) -> dict[str, Any] | None:
        """Get a single lineage record by its ID."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM model_lineage WHERE lineage_id=?", (lineage_id,)
            ).fetchone()
            return self._parse_lineage_row(row) if row else None
        finally:
            self._return_conn(conn)

    def get_lineage_chain(self, model_id: str) -> list[dict[str, Any]]:
        """Walk parent_model_id upward to build full lineage chain."""
        conn = self._get_conn()
        try:
            chain: list[dict[str, Any]] = []
            current = model_id
            visited: set[str] = set()
            while current and current not in visited:
                visited.add(current)
                row = conn.execute(
                    "SELECT * FROM model_lineage WHERE model_id=? ORDER BY created_at DESC LIMIT 1",
                    (current,),
                ).fetchone()
                if row is None:
                    break
                entry = self._parse_lineage_row(row)
                chain.append(entry)
                current = entry.get("parent_model_id", "")
            return chain
        finally:
            self._return_conn(conn)

    @staticmethod
    def _parse_lineage_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        try:
            d["metadata"] = json.loads(d.pop("metadata_json", "{}"))
        except (json.JSONDecodeError, TypeError):
            d["metadata"] = {}
        return d

    # ── Promotion Decisions ──

    def insert_decision(self, decision: dict[str, Any]) -> None:
        """Insert a promotion decision."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO promotion_decisions
                   (decision_id, champion_id, challenger_id, action, reason,
                    metrics_json, auto_promoted, rolled_back, rolled_back_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    decision["decision_id"],
                    decision["champion_id"],
                    decision["challenger_id"],
                    decision["action"],
                    decision.get("reason", ""),
                    json.dumps(decision.get("metrics_comparison", {}), default=str),
                    int(decision.get("auto_promoted", False)),
                    int(decision.get("rolled_back", False)),
                    decision.get("rolled_back_at"),
                    decision["created_at"],
                ),
            )
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        """Get a single promotion decision."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM promotion_decisions WHERE decision_id=?", (decision_id,)
            ).fetchone()
            return self._parse_decision_row(row) if row else None
        finally:
            self._return_conn(conn)

    def list_decisions(self, limit: int = 100) -> list[dict[str, Any]]:
        """List promotion decisions (newest first)."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT * FROM promotion_decisions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._parse_decision_row(r) for r in rows]
        finally:
            self._return_conn(conn)

    def update_rollback(self, decision_id: str, rolled_back_at: str) -> bool:
        """Mark a decision as rolled back."""
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                "UPDATE promotion_decisions SET rolled_back=1, rolled_back_at=? WHERE decision_id=?",
                (rolled_back_at, decision_id),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            self._return_conn(conn)

    @staticmethod
    def _parse_decision_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        try:
            d["metrics_comparison"] = json.loads(d.pop("metrics_json", "{}"))
        except (json.JSONDecodeError, TypeError):
            d["metrics_comparison"] = {}
        d["auto_promoted"] = bool(d.get("auto_promoted", 0))
        d["rolled_back"] = bool(d.get("rolled_back", 0))
        return d

    # ── Model Cards ──

    def upsert_model_card(self, card: dict[str, Any]) -> None:
        """Insert or update a model card (keyed by model_id)."""
        conn = self._get_conn()
        try:
            conn.execute(
                """INSERT INTO model_cards
                   (card_id, model_id, model_name, model_type, created_at, updated_at,
                    training_data_summary_json, performance_metrics_json,
                    feature_names_json, hyperparameters_json, lineage_id, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(model_id) DO UPDATE SET
                    model_name=excluded.model_name,
                    model_type=excluded.model_type,
                    updated_at=excluded.updated_at,
                    training_data_summary_json=excluded.training_data_summary_json,
                    performance_metrics_json=excluded.performance_metrics_json,
                    feature_names_json=excluded.feature_names_json,
                    hyperparameters_json=excluded.hyperparameters_json,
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
            conn.commit()
        finally:
            self._return_conn(conn)

    def get_model_card(self, model_id: str) -> dict[str, Any] | None:
        """Get a model card by model_id."""
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM model_cards WHERE model_id=?", (model_id,)
            ).fetchone()
            return self._parse_card_row(row) if row else None
        finally:
            self._return_conn(conn)

    def list_model_cards(self, limit: int = 100) -> list[dict[str, Any]]:
        """List model cards (newest first by updated_at)."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT * FROM model_cards ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._parse_card_row(r) for r in rows]
        finally:
            self._return_conn(conn)

    @staticmethod
    def _parse_card_row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for jf, key in [
            ("training_data_summary_json", "training_data_summary"),
            ("performance_metrics_json", "performance_metrics"),
            ("feature_names_json", "feature_names"),
            ("hyperparameters_json", "hyperparameters"),
        ]:
            try:
                d[key] = json.loads(d.pop(jf, "{}"))
            except (json.JSONDecodeError, TypeError):
                d[key] = {} if key != "feature_names" else []
        return d
