#!/usr/bin/env python3
"""Migrate all Mentat SQLite databases to PostgreSQL + TimescaleDB.

Usage:
    # 1. Start PostgreSQL + TimescaleDB
    docker compose -f deploy/docker-compose.test.yml up -d

    # 2. Run migration
    DATABASE_URL=postgresql://mentat:mentat@localhost:5433/mentat_test \
        python scripts/migrate_sqlite_to_pg.py \
        --execution-db execution.db \
        --governance-db governance.db \
        --monitor-db monitor.db \
        --reputation-db reputation.db \
        --feature-store-db feature_store.db \
        --retraining-db retraining.db

    # 3. Verify (the script prints row count comparisons)

Each table is migrated in batches with row-count verification. Financial
columns are verified via checksum comparison (SUM of price/size/fee/pnl).

Requirements:
    uv sync --extra postgres
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BATCH_SIZE = 1000

# Maps (module_name, sqlite_db_path_arg) for each module
MODULE_MAP = {
    "execution": "execution_db",
    "governance": "governance_db",
    "monitor": "monitor_db",
    "reputation": "reputation_db",
    "feature_store": "feature_store_db",
    "retraining": "retraining_db",
}

# Tables per module with their column lists (for INSERT ordering)
MODULE_TABLES: dict[str, list[str]] = {
    "execution": [
        "execution_results",
        "prediction_records",
        "model_performance_snapshots",
        "trade_attributions",
    ],
    "governance": [
        "audit_log",
        "model_lineage",
        "promotion_decisions",
        "model_cards",
    ],
    "monitor": [
        "quality_history",
        "alerts",
        "analysis_meta",
    ],
    "reputation": [
        "leader_reputation",
        "reputation_history",
    ],
    "feature_store": [
        "feature_definitions",
        "feature_values",
        "feature_sets",
        "feature_lineage",
    ],
    "retraining": [
        "retraining_requests",
    ],
}

# PG schema prefix for each table
TABLE_SCHEMA_MAP: dict[str, str] = {
    # timeseries.* hypertables
    "execution_results": "timeseries",
    "prediction_records": "timeseries",
    "model_performance_snapshots": "timeseries",  # model_snapshots in PG
    "trade_attributions": "timeseries",
    "audit_log": "timeseries",
    "quality_history": "timeseries",
    "alerts": "timeseries",
    "reputation_history": "timeseries",
    "feature_values": "timeseries",
    "portfolio_snapshots": "timeseries",
    "rebalance_history": "timeseries",
    # mentat.* regular tables
    "model_lineage": "mentat",
    "promotion_decisions": "mentat",
    "model_cards": "mentat",
    "analysis_meta": "mentat",
    "leader_reputation": "mentat",
    "feature_definitions": "mentat",
    "feature_sets": "mentat",
    "feature_lineage": "mentat",
    "retraining_requests": "mentat",
}

# SQLite table -> PG table name mapping (for renamed tables)
TABLE_NAME_MAP: dict[str, str] = {
    "model_performance_snapshots": "model_snapshots",
}

# Financial checksum columns per table (sum these for verification)
FINANCIAL_CHECKSUMS: dict[str, list[str]] = {
    "execution_results": ["price", "size", "fee", "realized_pnl"],
    "trade_attributions": ["realized_pnl", "leader_alpha", "timing_slippage", "fee_drag"],
}


def get_sqlite_conn(db_path: str) -> sqlite3.Connection:
    """Open a read-only SQLite connection."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_pg_backend():
    """Create a PgBackend from DATABASE_URL."""
    from mentat.db.config import get_config
    from mentat.db.pg_backend import PgBackend

    config = get_config()
    if config.backend != "postgresql":
        logger.error("DATABASE_URL must be set to a PostgreSQL URL")
        sys.exit(1)

    conninfo = config.url
    if conninfo.startswith("postgres://"):
        conninfo = "postgresql://" + conninfo[len("postgres://"):]

    backend = PgBackend(conninfo=conninfo, max_connections=5, min_connections=1)
    backend.ensure_schemas(["mentat", "timeseries"])
    return backend


def get_sqlite_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    """Get column names for a SQLite table."""
    cursor = conn.execute(f"PRAGMA table_info({table})")
    return [row[1] for row in cursor.fetchall()]


def get_sqlite_row_count(conn: sqlite3.Connection, table: str) -> int:
    """Count rows in a SQLite table."""
    cursor = conn.execute(f"SELECT COUNT(*) FROM {table}")
    return cursor.fetchone()[0]


def get_pg_row_count(backend: Any, schema: str, table: str) -> int:
    """Count rows in a PG table."""
    row = backend.fetch_one(f"SELECT COUNT(*) AS cnt FROM {schema}.{table}")
    return row["cnt"] if row else 0


def compute_sqlite_checksum(conn: sqlite3.Connection, table: str, columns: list[str]) -> str:
    """Compute a checksum by summing financial columns."""
    sums = []
    for col in columns:
        cursor = conn.execute(f"SELECT COALESCE(SUM({col}), 0) FROM {table}")
        sums.append(str(cursor.fetchone()[0]))
    return hashlib.sha256("|".join(sums).encode()).hexdigest()[:16]


def compute_pg_checksum(backend: Any, schema: str, table: str, columns: list[str]) -> str:
    """Compute the same checksum on PG side."""
    sums = []
    for col in columns:
        row = backend.fetch_one(
            f"SELECT COALESCE(SUM({col}::double precision), 0) AS s FROM {schema}.{table}"
        )
        sums.append(str(row["s"]))
    return hashlib.sha256("|".join(sums).encode()).hexdigest()[:16]


def migrate_table(
    sqlite_conn: sqlite3.Connection,
    pg_backend: Any,
    sqlite_table: str,
    pg_schema: str,
    pg_table: str,
) -> int:
    """Migrate a single table from SQLite to PostgreSQL. Returns rows migrated."""
    columns = get_sqlite_columns(sqlite_conn, sqlite_table)
    if not columns:
        logger.warning("  Table %s has no columns, skipping", sqlite_table)
        return 0

    total = get_sqlite_row_count(sqlite_conn, sqlite_table)
    if total == 0:
        logger.info("  %s: 0 rows (empty)", sqlite_table)
        return 0

    # Build INSERT with %s placeholders
    col_list = ", ".join(columns)
    placeholders = ", ".join(["%s"] * len(columns))
    insert_sql = f"INSERT INTO {pg_schema}.{pg_table} ({col_list}) VALUES ({placeholders})"

    # SQLite boolean -> PG boolean conversion
    bool_columns = {"settled", "acknowledged", "auto_promoted", "rolled_back", "correct", "executed"}

    migrated = 0
    cursor = sqlite_conn.execute(f"SELECT * FROM {sqlite_table}")

    while True:
        rows = cursor.fetchmany(BATCH_SIZE)
        if not rows:
            break

        params_list = []
        for row in rows:
            values = []
            for i, col in enumerate(columns):
                val = row[i]
                # Convert SQLite integer booleans to Python booleans for PG
                if col in bool_columns and isinstance(val, int):
                    val = bool(val)
                values.append(val)
            params_list.append(tuple(values))

        try:
            pg_backend.executemany(insert_sql, params_list)
        except Exception as e:
            logger.error("  Error inserting batch into %s.%s: %s", pg_schema, pg_table, e)
            raise

        migrated += len(params_list)

    logger.info("  %s -> %s.%s: %d rows", sqlite_table, pg_schema, pg_table, migrated)
    return migrated


def verify_table(
    sqlite_conn: sqlite3.Connection,
    pg_backend: Any,
    sqlite_table: str,
    pg_schema: str,
    pg_table: str,
) -> bool:
    """Verify row counts and financial checksums match."""
    sqlite_count = get_sqlite_row_count(sqlite_conn, sqlite_table)
    pg_count = get_pg_row_count(pg_backend, pg_schema, pg_table)

    if sqlite_count != pg_count:
        logger.error(
            "  ROW COUNT MISMATCH %s: sqlite=%d pg=%d",
            sqlite_table, sqlite_count, pg_count,
        )
        return False

    # Financial checksum verification
    if sqlite_table in FINANCIAL_CHECKSUMS:
        cols = FINANCIAL_CHECKSUMS[sqlite_table]
        sqlite_hash = compute_sqlite_checksum(sqlite_conn, sqlite_table, cols)
        pg_hash = compute_pg_checksum(pg_backend, pg_schema, pg_table, cols)
        if sqlite_hash != pg_hash:
            logger.error(
                "  CHECKSUM MISMATCH %s: sqlite=%s pg=%s (cols=%s)",
                sqlite_table, sqlite_hash, pg_hash, cols,
            )
            return False
        logger.info("  %s: checksum OK (%s)", sqlite_table, sqlite_hash)

    logger.info("  %s: %d rows verified", sqlite_table, sqlite_count)
    return True


def bootstrap_pg_schemas(pg_backend: Any) -> None:
    """Create all PG tables and hypertables."""
    from mentat.db.schema import get_schema

    for module in MODULE_MAP:
        logger.info("Bootstrapping PG schema: %s", module)
        ddl = get_schema(module, "postgresql")
        pg_backend.execute_script(ddl)


def apply_continuous_aggregates(pg_backend: Any) -> None:
    """Create continuous aggregates and compression/retention policies."""
    from mentat.db.schema import get_schema

    logger.info("Creating continuous aggregates...")
    ddl = get_schema("continuous_aggregates", "postgresql")
    pg_backend.execute_script(ddl)

    logger.info("Applying compression and retention policies...")
    ddl = get_schema("compression_retention", "postgresql")
    pg_backend.execute_script(ddl)


def main():
    parser = argparse.ArgumentParser(description="Migrate Mentat SQLite databases to PostgreSQL")
    for module, arg_name in MODULE_MAP.items():
        parser.add_argument(
            f"--{arg_name.replace('_', '-')}",
            type=str,
            default=None,
            help=f"Path to {module} SQLite database",
        )
    parser.add_argument(
        "--skip-aggregates",
        action="store_true",
        help="Skip continuous aggregates and compression policies",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify existing migration (no data transfer)",
    )

    args = parser.parse_args()

    pg_backend = get_pg_backend()

    # Bootstrap PG schemas
    if not args.verify_only:
        bootstrap_pg_schemas(pg_backend)

    all_ok = True
    total_rows = 0

    for module, arg_name in MODULE_MAP.items():
        db_path = getattr(args, arg_name)
        if db_path is None:
            continue

        db_path = Path(db_path)
        if not db_path.exists():
            logger.warning("Skipping %s: %s not found", module, db_path)
            continue

        logger.info("\n=== Migrating module: %s (from %s) ===", module, db_path)
        sqlite_conn = get_sqlite_conn(str(db_path))

        for sqlite_table in MODULE_TABLES.get(module, []):
            pg_table = TABLE_NAME_MAP.get(sqlite_table, sqlite_table)
            pg_schema = TABLE_SCHEMA_MAP.get(sqlite_table, "mentat")

            # Check if table exists in SQLite
            cursor = sqlite_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (sqlite_table,),
            )
            if cursor.fetchone() is None:
                logger.info("  Table %s does not exist in SQLite, skipping", sqlite_table)
                continue

            if not args.verify_only:
                rows = migrate_table(sqlite_conn, pg_backend, sqlite_table, pg_schema, pg_table)
                total_rows += rows

            ok = verify_table(sqlite_conn, pg_backend, sqlite_table, pg_schema, pg_table)
            if not ok:
                all_ok = False

        sqlite_conn.close()

    # Continuous aggregates
    if not args.skip_aggregates and not args.verify_only:
        try:
            apply_continuous_aggregates(pg_backend)
            logger.info("Continuous aggregates and policies applied.")
        except Exception as e:
            logger.warning("Continuous aggregates failed (non-fatal): %s", e)

    pg_backend.close()

    logger.info("\n=== Migration Summary ===")
    logger.info("Total rows migrated: %d", total_rows)
    if all_ok:
        logger.info("Verification: ALL PASSED")
    else:
        logger.error("Verification: SOME CHECKS FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
