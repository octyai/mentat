"""Live PostgreSQL + TimescaleDB integration tests.

Skipped unless DATABASE_URL points to a real PostgreSQL instance.
Run with:
    docker compose -f deploy/docker-compose.test.yml up -d
    DATABASE_URL=postgresql://mentat:mentat@localhost:5433/mentat_test \
        pytest tests/test_db_integration.py -v
"""

from __future__ import annotations

import os
import threading
from uuid import uuid4

import pytest

_DATABASE_URL = os.environ.get("DATABASE_URL", "")
_SKIP_REASON = "DATABASE_URL not set to a PostgreSQL instance"
_is_pg = _DATABASE_URL.startswith("postgres")

pytestmark = pytest.mark.skipif(not _is_pg, reason=_SKIP_REASON)


def _get_pg_backend():
    """Create a fresh PgBackend from DATABASE_URL."""
    from mentat.db.config import parse_database_url
    from mentat.db.pg_backend import PgBackend

    cfg = parse_database_url(_DATABASE_URL)
    conninfo = cfg.url
    if conninfo.startswith("postgres://"):
        conninfo = "postgresql://" + conninfo[len("postgres://"):]

    backend = PgBackend(conninfo=conninfo, max_connections=5, min_connections=1)
    backend.ensure_schemas(["mentat", "timeseries"])
    return backend


# ---------------------------------------------------------------------------
# 1. PgBackend protocol compliance (live)
# ---------------------------------------------------------------------------


class TestPgBackendLive:
    """Basic protocol operations against a real PostgreSQL instance."""

    def setup_method(self):
        self.backend = _get_pg_backend()
        self._table = f"test_{uuid4().hex[:8]}"
        self.backend.execute_script(f"""
            CREATE TABLE IF NOT EXISTS {self._table} (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                value DOUBLE PRECISION NOT NULL DEFAULT 0
            );
        """)

    def teardown_method(self):
        try:
            self.backend.execute_script(f"DROP TABLE IF EXISTS {self._table};")
        finally:
            self.backend.close()

    def test_dialect(self):
        assert self.backend.dialect == "postgresql"

    def test_insert_and_fetch_one(self):
        self.backend.execute(
            f"INSERT INTO {self._table} (id, name, value) VALUES (%s, %s, %s)",
            ("r1", "alpha", 10.5),
        )
        row = self.backend.fetch_one(
            f"SELECT * FROM {self._table} WHERE id=%s", ("r1",)
        )
        assert row is not None
        assert row["id"] == "r1"
        assert row["name"] == "alpha"
        assert float(row["value"]) == 10.5

    def test_fetch_one_not_found(self):
        row = self.backend.fetch_one(
            f"SELECT * FROM {self._table} WHERE id=%s", ("missing",)
        )
        assert row is None

    def test_fetch_all(self):
        for i in range(5):
            self.backend.execute(
                f"INSERT INTO {self._table} (id, name, value) VALUES (%s, %s, %s)",
                (f"r{i}", f"name_{i}", float(i)),
            )
        rows = self.backend.fetch_all(
            f"SELECT * FROM {self._table} ORDER BY value"
        )
        assert len(rows) == 5
        assert rows[0]["name"] == "name_0"
        assert rows[4]["name"] == "name_4"

    def test_fetch_all_empty(self):
        rows = self.backend.fetch_all(f"SELECT * FROM {self._table}")
        assert rows == []

    def test_update(self):
        self.backend.execute(
            f"INSERT INTO {self._table} (id, name, value) VALUES (%s, %s, %s)",
            ("u1", "orig", 0.0),
        )
        affected = self.backend.execute(
            f"UPDATE {self._table} SET value=%s WHERE id=%s", (42.0, "u1")
        )
        assert affected == 1
        row = self.backend.fetch_one(
            f"SELECT * FROM {self._table} WHERE id=%s", ("u1",)
        )
        assert float(row["value"]) == 42.0

    def test_delete(self):
        self.backend.execute(
            f"INSERT INTO {self._table} (id, name, value) VALUES (%s, %s, %s)",
            ("d1", "gone", 0.0),
        )
        affected = self.backend.execute(
            f"DELETE FROM {self._table} WHERE id=%s", ("d1",)
        )
        assert affected == 1
        rows = self.backend.fetch_all(f"SELECT * FROM {self._table}")
        assert rows == []

    def test_executemany(self):
        params = [(f"m{i}", f"item_{i}", float(i)) for i in range(10)]
        self.backend.executemany(
            f"INSERT INTO {self._table} (id, name, value) VALUES (%s, %s, %s)",
            params,
        )
        rows = self.backend.fetch_all(f"SELECT * FROM {self._table}")
        assert len(rows) == 10

    def test_close_lifecycle(self):
        assert not self.backend.is_closed
        self.backend.close()
        assert self.backend.is_closed


# ---------------------------------------------------------------------------
# 2. Schema bootstrap — all 8 modules
# ---------------------------------------------------------------------------


class TestSchemaBootstrapPg:
    """Every module's PG schema creates tables without error."""

    MODULES = [
        "execution", "governance", "monitor", "reputation",
        "feature_store", "retraining", "portfolio_tracker", "rebalancing",
    ]

    @pytest.mark.parametrize("module_name", MODULES)
    def test_pg_schema_creates_tables(self, module_name):
        from mentat.db.schema import get_schema

        backend = _get_pg_backend()
        ddl = get_schema(module_name, "postgresql")
        try:
            backend.execute_script(ddl)

            # Verify tables exist across mentat/timeseries schemas
            rows = backend.fetch_all(
                "SELECT schemaname, tablename FROM pg_tables "
                "WHERE schemaname IN ('mentat', 'timeseries')"
            )
            table_names = [f"{r['schemaname']}.{r['tablename']}" for r in rows]
            assert len(table_names) > 0, f"No tables created for {module_name}"
        finally:
            backend.close()


# ---------------------------------------------------------------------------
# 3. Concurrent writes
# ---------------------------------------------------------------------------


class TestConcurrentWritesPg:
    """Verify PgBackend handles concurrent writes correctly."""

    def setup_method(self):
        self.backend = _get_pg_backend()
        self._table = f"concurrent_{uuid4().hex[:8]}"
        self.backend.execute_script(f"""
            CREATE TABLE IF NOT EXISTS {self._table} (
                id TEXT PRIMARY KEY,
                val INTEGER NOT NULL
            );
        """)

    def teardown_method(self):
        try:
            self.backend.execute_script(f"DROP TABLE IF EXISTS {self._table};")
        finally:
            self.backend.close()

    def test_200_concurrent_inserts(self):
        errors: list[str] = []

        def writer(start: int):
            try:
                for i in range(start, start + 50):
                    self.backend.execute(
                        f"INSERT INTO {self._table} (id, val) VALUES (%s, %s)",
                        (f"w{i}", i),
                    )
            except Exception as e:
                errors.append(f"w{start}: {e}")

        threads = [threading.Thread(target=writer, args=(i * 50,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        assert errors == [], f"Thread errors: {errors}"
        rows = self.backend.fetch_all(f"SELECT * FROM {self._table}")
        assert len(rows) == 200


# ---------------------------------------------------------------------------
# 4. TimescaleDB hypertable verification
# ---------------------------------------------------------------------------


class TestHypertables:
    """Verify TimescaleDB hypertables are created for time-series tables."""

    def setup_method(self):
        self.backend = _get_pg_backend()

    def teardown_method(self):
        self.backend.close()

    def test_execution_results_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("execution", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'execution_results'"
        )
        assert len(rows) == 1, "execution_results should be a hypertable"

    def test_audit_log_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("governance", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'audit_log'"
        )
        assert len(rows) == 1, "audit_log should be a hypertable"

    def test_quality_history_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("monitor", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'quality_history'"
        )
        assert len(rows) == 1, "quality_history should be a hypertable"

    def test_feature_values_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("feature_store", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'feature_values'"
        )
        assert len(rows) == 1, "feature_values should be a hypertable"

    def test_reputation_history_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("reputation", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'reputation_history'"
        )
        assert len(rows) == 1, "reputation_history should be a hypertable"

    def test_portfolio_snapshots_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("portfolio_tracker", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'portfolio_snapshots'"
        )
        assert len(rows) == 1, "portfolio_snapshots should be a hypertable"

    def test_rebalance_history_is_hypertable(self):
        from mentat.db.schema import get_schema

        self.backend.execute_script(get_schema("rebalancing", "postgresql"))
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = 'timeseries' "
            "AND hypertable_name = 'rebalance_history'"
        )
        assert len(rows) == 1, "rebalance_history should be a hypertable"


# ---------------------------------------------------------------------------
# 5. Factory integration — get_backend() returns PgBackend
# ---------------------------------------------------------------------------


class TestFactoryIntegration:
    """Verify the factory + config correctly creates PgBackend when DATABASE_URL is set."""

    def test_get_backend_returns_pg(self):
        from mentat.db.config import reset_config
        from mentat.db.factory import get_backend, reset_backend

        reset_backend()
        reset_config()
        try:
            backend = get_backend()
            assert backend.dialect == "postgresql"
            assert not backend.is_closed
        finally:
            reset_backend()
            reset_config()

    def test_get_backend_is_singleton(self):
        from mentat.db.config import reset_config
        from mentat.db.factory import get_backend, reset_backend

        reset_backend()
        reset_config()
        try:
            b1 = get_backend()
            b2 = get_backend()
            assert b1 is b2
        finally:
            reset_backend()
            reset_config()


# ---------------------------------------------------------------------------
# 6. Module-level DB wiring (ExecutionDB, FeatureStoreDB with shared backend)
# ---------------------------------------------------------------------------


class TestModuleWiringPg:
    """Verify DB modules work end-to-end against real PostgreSQL."""

    def test_execution_db_crud(self):
        from mentat.execution.db import ExecutionDB
        from mentat.execution.schema import ExecutionResult

        backend = _get_pg_backend()
        db = ExecutionDB(backend=backend)
        try:
            trade_id = f"integ_{uuid4().hex[:8]}"
            er = ExecutionResult(
                trade_id=trade_id,
                strategy_id="strat_integ",
                model_id="model_integ",
                venue="test",
                side="buy",
                price=0.65,
                size=10.0,
                fee=0.20,
                timestamp_ms=1700000000000,
            )
            db.insert_execution(er)
            row = db.get_execution(trade_id)
            assert row is not None
            assert row["trade_id"] == trade_id
            assert float(row["price"]) == 0.65
        finally:
            backend.close()

    def test_feature_store_db_crud(self):
        from mentat.feature_store.db import FeatureStoreDB

        backend = _get_pg_backend()
        db = FeatureStoreDB(backend=backend)
        try:
            fid = f"feat_{uuid4().hex[:8]}"
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc).isoformat()
            db.execute_write(
                "INSERT INTO feature_definitions "
                "(feature_id, name, version, data_type, status, created_at, updated_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (fid, f"test_feature_{fid}", 1, "float64", "active", now, now),
            )
            rows = db.execute(
                "SELECT * FROM feature_definitions WHERE feature_id=%s",
                (fid,),
            )
            assert len(rows) == 1
            assert rows[0]["feature_id"] == fid
        finally:
            backend.close()


# ---------------------------------------------------------------------------
# 7. Continuous aggregates
# ---------------------------------------------------------------------------


class TestContinuousAggregates:
    """Verify continuous aggregates and policies are created successfully."""

    def setup_method(self):
        self.backend = _get_pg_backend()
        # Bootstrap all base tables first (aggregates depend on hypertables)
        from mentat.db.schema import get_schema
        for module in [
            "execution", "governance", "monitor", "reputation",
            "feature_store", "retraining", "portfolio_tracker", "rebalancing",
        ]:
            self.backend.execute_script(get_schema(module, "postgresql"))

    def teardown_method(self):
        self.backend.close()

    def test_continuous_aggregates_create(self):
        from mentat.db.schema import get_schema

        ddl = get_schema("continuous_aggregates", "postgresql")
        self.backend.execute_script(ddl)

        # Verify materialized views exist
        rows = self.backend.fetch_all(
            "SELECT view_name FROM timescaledb_information.continuous_aggregates "
            "WHERE view_schema = 'timeseries'"
        )
        view_names = {r["view_name"] for r in rows}
        expected = {
            "execution_pnl_hourly",
            "feature_drift_hourly",
            "leader_quality_daily",
            "audit_summary_daily",
            "reputation_trend_daily",
        }
        assert expected.issubset(view_names), (
            f"Missing aggregates: {expected - view_names}"
        )

    def test_compression_policies_apply(self):
        from mentat.db.schema import get_schema

        ddl = get_schema("compression_retention", "postgresql")
        self.backend.execute_script(ddl)

        # Verify at least some compression policies exist
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.jobs "
            "WHERE proc_name = 'policy_compression' "
            "AND hypertable_schema = 'timeseries'"
        )
        compressed = {r["hypertable_name"] for r in rows}
        assert len(compressed) > 0, "No compression policies found"

    def test_retention_policies_apply(self):
        from mentat.db.schema import get_schema

        ddl = get_schema("compression_retention", "postgresql")
        self.backend.execute_script(ddl)

        # Verify at least some retention policies exist
        rows = self.backend.fetch_all(
            "SELECT hypertable_name FROM timescaledb_information.jobs "
            "WHERE proc_name = 'policy_retention' "
            "AND hypertable_schema = 'timeseries'"
        )
        retained = {r["hypertable_name"] for r in rows}
        assert len(retained) > 0, "No retention policies found"
