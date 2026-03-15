"""Migration runner with versioning and checksum validation."""

from __future__ import annotations

import hashlib
import importlib
import logging
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass
class Migration:
    """A single migration step."""
    version: int
    name: str
    checksum: str
    apply_fn: Callable[[sqlite3.Connection], None]


class MigrationRunner:
    """Run versioned migrations against a SQLite database.

    Creates a `_schema_versions` table to track applied migrations.
    Validates checksums of previously applied migrations.
    """

    def __init__(self, db_name: str) -> None:
        self.db_name = db_name
        self._migrations: list[Migration] = []

    def add_migration(
        self,
        version: int,
        name: str,
        sql: str | None = None,
        apply_fn: Callable[[sqlite3.Connection], None] | None = None,
    ) -> None:
        """Register a migration."""
        if sql is not None:
            checksum = hashlib.md5(sql.encode()).hexdigest()

            def _apply(conn: sqlite3.Connection, _sql: str = sql) -> None:
                conn.executescript(_sql)

            self._migrations.append(Migration(version=version, name=name, checksum=checksum, apply_fn=_apply))
        elif apply_fn is not None:
            # Use function source as checksum basis
            import inspect
            src = inspect.getsource(apply_fn)
            checksum = hashlib.md5(src.encode()).hexdigest()
            self._migrations.append(Migration(version=version, name=name, checksum=checksum, apply_fn=apply_fn))

    def run(self, conn: sqlite3.Connection) -> list[dict[str, Any]]:
        """Apply pending migrations. Returns list of applied migrations."""
        self._ensure_schema_versions(conn)
        applied = self._get_applied(conn)
        results: list[dict[str, Any]] = []

        # Validate checksums of already-applied migrations
        for m in self._migrations:
            if m.version in applied:
                stored_checksum = applied[m.version]
                if stored_checksum != m.checksum:
                    logger.warning(
                        "migration %s v%d checksum mismatch: stored=%s current=%s",
                        self.db_name, m.version, stored_checksum, m.checksum,
                    )

        # Apply pending
        for m in sorted(self._migrations, key=lambda x: x.version):
            if m.version in applied:
                continue
            start = time.monotonic()
            try:
                m.apply_fn(conn)
                conn.commit()
                duration_ms = (time.monotonic() - start) * 1000
                conn.execute(
                    "INSERT INTO _schema_versions (version, name, checksum, applied_at, duration_ms) VALUES (?, ?, ?, datetime('now'), ?)",
                    (m.version, m.name, m.checksum, round(duration_ms, 2)),
                )
                conn.commit()
                results.append({
                    "version": m.version,
                    "name": m.name,
                    "status": "applied",
                    "duration_ms": round(duration_ms, 2),
                })
                logger.info("migration %s v%d '%s' applied in %.1fms", self.db_name, m.version, m.name, duration_ms)
            except Exception as e:
                logger.error("migration %s v%d '%s' failed: %s", self.db_name, m.version, m.name, e)
                results.append({
                    "version": m.version,
                    "name": m.name,
                    "status": "failed",
                    "error": str(e),
                })
                raise

        return results

    def get_status(self, conn: sqlite3.Connection) -> dict[str, Any]:
        """Get migration status for this database."""
        self._ensure_schema_versions(conn)
        applied = self._get_applied(conn)
        pending = [m.version for m in self._migrations if m.version not in applied]
        return {
            "db_name": self.db_name,
            "applied_count": len(applied),
            "pending_count": len(pending),
            "pending_versions": sorted(pending),
            "latest_version": max(applied.keys()) if applied else 0,
            "total_migrations": len(self._migrations),
        }

    def _ensure_schema_versions(self, conn: sqlite3.Connection) -> None:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS _schema_versions (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL,
                duration_ms REAL DEFAULT 0
            )
        """)
        conn.commit()

    def _get_applied(self, conn: sqlite3.Connection) -> dict[int, str]:
        """Get dict of version -> checksum for applied migrations."""
        try:
            rows = conn.execute("SELECT version, checksum FROM _schema_versions ORDER BY version").fetchall()
            return {row[0]: row[1] for row in rows}
        except sqlite3.OperationalError:
            return {}


# ---------------------------------------------------------------------------
# Migration registries for each database
# ---------------------------------------------------------------------------

def _governance_migrations() -> MigrationRunner:
    """Create migration runner for governance database."""
    runner = MigrationRunner("governance")
    runner.add_migration(1, "initial_schema", sql="""\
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
""")
    runner.add_migration(2, "add_audit_severity", sql="""\
ALTER TABLE audit_log ADD COLUMN severity TEXT NOT NULL DEFAULT 'info';
""")
    return runner


def _execution_migrations() -> MigrationRunner:
    """Create migration runner for execution database."""
    runner = MigrationRunner("execution")
    runner.add_migration(1, "initial_schema", sql="""\
CREATE TABLE IF NOT EXISTS execution_results (
    result_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    strategy_id TEXT DEFAULT '',
    market_id TEXT DEFAULT '',
    timestamp_ms INTEGER NOT NULL,
    signal INTEGER NOT NULL,
    predicted_prob REAL,
    fill_price REAL,
    fill_qty REAL,
    pnl REAL DEFAULT 0.0,
    fees REAL DEFAULT 0.0,
    slippage REAL DEFAULT 0.0,
    metadata_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS predictions (
    pred_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    predicted_label INTEGER,
    predicted_prob REAL,
    actual_label INTEGER,
    resolved_at_ms INTEGER,
    metadata_json TEXT DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_exec_model ON execution_results(model_id);
CREATE INDEX IF NOT EXISTS idx_exec_ts ON execution_results(timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_pred_model ON predictions(model_id);
CREATE INDEX IF NOT EXISTS idx_pred_ts ON predictions(timestamp_ms);
""")
    return runner


def _retraining_migrations() -> MigrationRunner:
    """Create migration runner for retraining database."""
    runner = MigrationRunner("retraining")
    runner.add_migration(1, "initial_schema", sql="""\
CREATE TABLE IF NOT EXISTS retraining_requests (
    request_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    strategy_id TEXT DEFAULT '',
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_approval',
    priority TEXT DEFAULT 'normal',
    created_at TEXT NOT NULL,
    approved_at TEXT,
    approved_by TEXT,
    completed_at TEXT,
    details_json TEXT DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_retrain_model ON retraining_requests(model_id);
CREATE INDEX IF NOT EXISTS idx_retrain_status ON retraining_requests(status);
""")
    return runner


def _monitor_migrations() -> MigrationRunner:
    """Create migration runner for monitor database."""
    runner = MigrationRunner("monitor")
    runner.add_migration(1, "initial_schema", sql="""\
CREATE TABLE IF NOT EXISTS quality_history (
    address TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    score REAL NOT NULL,
    grade TEXT NOT NULL,
    components_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    address TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS analysis_meta (
    address TEXT PRIMARY KEY,
    last_analyzed_at TEXT NOT NULL,
    primary_family TEXT,
    primary_confidence REAL,
    mean_edge REAL,
    n_trades INTEGER
);
""")
    return runner


def get_all_runners() -> dict[str, MigrationRunner]:
    """Get migration runners for all databases."""
    return {
        "governance": _governance_migrations(),
        "execution": _execution_migrations(),
        "retraining": _retraining_migrations(),
        "monitor": _monitor_migrations(),
    }
