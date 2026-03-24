"""Migration runner with versioning and checksum validation.

Uses DatabaseBackend protocol — PostgreSQL + TimescaleDB.
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

from mentat.db.backend import DatabaseBackend

logger = logging.getLogger(__name__)


@dataclass
class Migration:
    """A single migration step."""
    version: int
    name: str
    checksum: str
    apply_fn: Callable[[DatabaseBackend], None]


class MigrationRunner:
    """Run versioned migrations against a database backend.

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
        apply_fn: Callable[[DatabaseBackend], None] | None = None,
    ) -> None:
        """Register a migration."""
        if sql is not None:
            checksum = hashlib.md5(sql.encode()).hexdigest()

            def _apply(backend: DatabaseBackend, _sql: str = sql) -> None:
                backend.execute_script(_sql)

            self._migrations.append(Migration(version=version, name=name, checksum=checksum, apply_fn=_apply))
        elif apply_fn is not None:
            import inspect
            src = inspect.getsource(apply_fn)
            checksum = hashlib.md5(src.encode()).hexdigest()
            self._migrations.append(Migration(version=version, name=name, checksum=checksum, apply_fn=apply_fn))

    def run(self, backend: DatabaseBackend) -> list[dict[str, Any]]:
        """Apply pending migrations. Returns list of applied migrations."""
        self._ensure_schema_versions(backend)
        applied = self._get_applied(backend)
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
                m.apply_fn(backend)
                duration_ms = (time.monotonic() - start) * 1000
                backend.execute(
                    "INSERT INTO _schema_versions (version, name, checksum, applied_at, duration_ms) VALUES (%s, %s, %s, %s, %s)",
                    (m.version, m.name, m.checksum, _now_iso(), round(duration_ms, 2)),
                )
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

    def get_status(self, backend: DatabaseBackend) -> dict[str, Any]:
        """Get migration status for this database."""
        self._ensure_schema_versions(backend)
        applied = self._get_applied(backend)
        pending = [m.version for m in self._migrations if m.version not in applied]
        return {
            "db_name": self.db_name,
            "applied_count": len(applied),
            "pending_count": len(pending),
            "pending_versions": sorted(pending),
            "latest_version": max(applied.keys()) if applied else 0,
            "total_migrations": len(self._migrations),
        }

    def _ensure_schema_versions(self, backend: DatabaseBackend) -> None:
        backend.execute_script("""
            CREATE TABLE IF NOT EXISTS _schema_versions (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL,
                duration_ms REAL DEFAULT 0
            );
        """)

    def _get_applied(self, backend: DatabaseBackend) -> dict[int, str]:
        """Get dict of version -> checksum for applied migrations."""
        try:
            rows = backend.fetch_all("SELECT version, checksum FROM _schema_versions ORDER BY version")
            return {row["version"]: row["checksum"] for row in rows}
        except Exception:
            return {}


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Migration registries for each database
# ---------------------------------------------------------------------------

def _governance_migrations() -> MigrationRunner:
    """Create migration runner for governance database."""
    from mentat.db.schema import GOVERNANCE_SCHEMA
    runner = MigrationRunner("governance")
    runner.add_migration(1, "initial_schema", sql=GOVERNANCE_SCHEMA)
    return runner


def _execution_migrations() -> MigrationRunner:
    """Create migration runner for execution database."""
    from mentat.db.schema import EXECUTION_SCHEMA
    runner = MigrationRunner("execution")
    runner.add_migration(1, "initial_schema", sql=EXECUTION_SCHEMA)
    runner.add_migration(
        2,
        "rename_slippage_bps_to_ticks",
        sql=(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT 1 FROM information_schema.columns "
            "WHERE table_schema='timeseries' AND table_name='execution_results' "
            "AND column_name='slippage_bps') THEN "
            "ALTER TABLE timeseries.execution_results "
            "RENAME COLUMN slippage_bps TO slippage_ticks; "
            "END IF; END $$;"
        ),
    )
    runner.add_migration(
        3,
        "ensure_execution_columns",
        sql=(
            "ALTER TABLE timeseries.execution_results "
            "ADD COLUMN IF NOT EXISTS leader_address TEXT NOT NULL DEFAULT '';\n"
            "ALTER TABLE timeseries.execution_results "
            "ADD COLUMN IF NOT EXISTS regime_label TEXT;"
        ),
    )
    runner.add_migration(
        4,
        "ensure_slippage_ticks",
        sql=(
            "DO $$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM information_schema.columns "
            "WHERE table_schema='timeseries' AND table_name='execution_results' "
            "AND column_name='slippage_ticks') THEN "
            "IF EXISTS (SELECT 1 FROM information_schema.columns "
            "WHERE table_schema='timeseries' AND table_name='execution_results' "
            "AND column_name='slippage_bps') THEN "
            "ALTER TABLE timeseries.execution_results "
            "RENAME COLUMN slippage_bps TO slippage_ticks; "
            "ELSE "
            "ALTER TABLE timeseries.execution_results "
            "ADD COLUMN slippage_ticks NUMERIC(18,9) DEFAULT 0; "
            "END IF; END IF; END $$;"
        ),
    )
    return runner


def _retraining_migrations() -> MigrationRunner:
    """Create migration runner for retraining database."""
    from mentat.db.schema import RETRAINING_SCHEMA
    runner = MigrationRunner("retraining")
    runner.add_migration(1, "initial_schema", sql=RETRAINING_SCHEMA)
    return runner


def _monitor_migrations() -> MigrationRunner:
    """Create migration runner for monitor database."""
    from mentat.db.schema import MONITOR_SCHEMA
    runner = MigrationRunner("monitor")
    runner.add_migration(1, "initial_schema", sql=MONITOR_SCHEMA)
    return runner


def _reputation_migrations() -> MigrationRunner:
    """Create migration runner for reputation database."""
    from mentat.db.schema import REPUTATION_SCHEMA
    runner = MigrationRunner("reputation")
    runner.add_migration(1, "initial_schema", sql=REPUTATION_SCHEMA)
    return runner


def _feature_store_migrations() -> MigrationRunner:
    """Create migration runner for feature store database."""
    from mentat.db.schema import FEATURE_STORE_SCHEMA
    runner = MigrationRunner("feature_store")
    runner.add_migration(1, "initial_schema", sql=FEATURE_STORE_SCHEMA)
    return runner


def _portfolio_tracker_migrations() -> MigrationRunner:
    """Create migration runner for portfolio tracker database."""
    from mentat.db.schema import PORTFOLIO_TRACKER_SCHEMA
    runner = MigrationRunner("portfolio_tracker")
    runner.add_migration(1, "initial_schema", sql=PORTFOLIO_TRACKER_SCHEMA)
    return runner


def _rebalancing_migrations() -> MigrationRunner:
    """Create migration runner for rebalancing database."""
    from mentat.db.schema import REBALANCING_SCHEMA
    runner = MigrationRunner("rebalancing")
    runner.add_migration(1, "initial_schema", sql=REBALANCING_SCHEMA)
    return runner


def get_all_runners() -> dict[str, MigrationRunner]:
    """Get migration runners for all databases."""
    return {
        "governance": _governance_migrations(),
        "execution": _execution_migrations(),
        "retraining": _retraining_migrations(),
        "monitor": _monitor_migrations(),
        "reputation": _reputation_migrations(),
        "feature_store": _feature_store_migrations(),
        "portfolio_tracker": _portfolio_tracker_migrations(),
        "rebalancing": _rebalancing_migrations(),
    }
