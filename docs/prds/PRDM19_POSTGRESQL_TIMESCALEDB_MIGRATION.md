# PRDM19: PostgreSQL + TimescaleDB Migration

**Status:** Active
**Created:** 2026-03-17
**Scope:** Mentat (Python) + Crank (Rust) — full database migration from SQLite to PostgreSQL + TimescaleDB

---

## Motivation

SQLite has served as the initial storage layer for both Mentat and Crank but is hitting walls:

1. **Thread safety**: Concurrent writes from uvicorn threads cause heap corruption (sqlite3Insert segfaults). We patched ExecutionDB with a connection pool but MonitorDB, ReputationDB, and FeatureStoreDB still share single connections.
2. **Single-instance**: SQLite prevents multi-instance deployments behind a load balancer.
3. **No time-series optimization**: Execution fills, feature values, probability estimates, and signals are all append-heavy time-series data that SQLite handles poorly at scale.
4. **No cross-DB joins**: 6 separate `.db` files in Mentat, 3 in Crank — queries that span domains require manual stitching.
5. **No continuous aggregates**: Rolling PnL, win rates, feature drift are computed on every query instead of materialized.

## Architecture Decision

**PostgreSQL 16 + TimescaleDB 2.x** as the unified database for both repos.

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Primary DB | PostgreSQL 16 | ACID transactions, JSONB, partitioning, row-level security |
| Time-series | TimescaleDB extension | Hypertables for append-heavy data, continuous aggregates, compression, retention |
| Real-time pub/sub | DragonflyDB (unchanged) | Event streaming between Crank ↔ Mentat |
| Bulk training data | Parquet files (unchanged) | ML pipeline reads; too large for any DB |
| Connection pool (Python) | psycopg pool / asyncpg | Thread-safe async connections |
| Connection pool (Rust) | sqlx + PgPool | Compile-time checked queries, async pool |

## Current State Inventory

### Mentat — 6 SQLite databases

| Database | File | Module | Tables | Thread Safety | Write Pattern |
|----------|------|--------|--------|---------------|---------------|
| execution | execution.db | `execution/db.py` | execution_results, prediction_records, model_performance_snapshots, trade_attributions | ConnectionPool (fixed) | High-freq from Crank POSTs |
| governance | governance.db | `governance/db.py` | audit_log, model_lineage, promotion_decisions, model_cards | Lock-based single conn | High-freq from event bridge |
| monitor | monitor.db | `polymarket/monitor_db.py` | quality_history, alerts, analysis_meta | Shared conn (UNSAFE) | Medium from scheduler |
| reputation | reputation.db | `polymarket/reputation_db.py` | leader_reputation, reputation_history | Shared conn (UNSAFE) | Medium from scheduler |
| feature_store | feature_store.db | `feature_store/db.py` | feature_definitions, feature_values, feature_sets, feature_lineage | Lock-based single conn | Medium from feature pipeline |
| retraining | retraining.db | `migrations/runner.py` | retraining_requests | Unknown | Low |

**Total Mentat tables:** 17
**Total Mentat indexes:** 14

### Crank — 3 SQLite databases

| Database | File | Module | Tables | Thread Safety | Write Pattern |
|----------|------|--------|--------|---------------|---------------|
| prediction execution | data/prediction_execution.db | `prediction/execution_store.rs` | execution_order, execution_fill, execution_position, equity_baseline | Open-per-call | High-freq from order lifecycle |
| exchange execution | data/exchange_execution.db | `exchange/execution_store.rs` | exchange_order, exchange_fill, exchange_position | Open-per-call | High-freq from exchange fills |
| wallet intel | data/polymarket_wallets.sqlite | `prediction/polymarket/wallet_intel/store.rs` | follower_wallet, leader_wallet, leader_metrics_daily, leader_score_snapshot, leader_trade_cursor, leader_event_log, copy_candidate, leader_ingestion_status | Open-per-call | Medium from wallet intel pipeline |
| quant engine | data/quant_engine.sqlite | `quant_engine/store.rs` | binary_contract, probability_estimate, calibration_record, particle_state, quant_signal_log, shadow_pnl_snapshot, shadow_position, shadow_settled | Open-per-call + `conn_for_read()` | High-freq from quant engine |

**Total Crank tables:** 20
**Total Crank indexes:** ~25

---

## Schema Design

### PostgreSQL Schema Namespaces

```sql
CREATE SCHEMA mentat;      -- Mentat-owned tables
CREATE SCHEMA crank;       -- Crank-owned tables
CREATE SCHEMA timeseries;  -- TimescaleDB hypertables (both repos)
```

### Regular Tables (ACID, row-level, low-to-medium write frequency)

```
mentat.model_lineage
mentat.promotion_decisions
mentat.model_cards
mentat.retraining_requests
mentat.feature_definitions
mentat.feature_sets
mentat.feature_lineage
mentat.analysis_meta
mentat.leader_reputation

crank.exchange_order
crank.exchange_position
crank.execution_order
crank.execution_position
crank.equity_baseline
crank.binary_contract
crank.particle_state
crank.shadow_position
crank.follower_wallet
crank.leader_wallet
crank.leader_trade_cursor
crank.leader_ingestion_status
crank.copy_candidate
```

### TimescaleDB Hypertables (append-heavy, time-indexed)

```
timeseries.execution_results      -- Mentat execution tracking (from Crank POSTs)
timeseries.prediction_records     -- Mentat prediction tracking
timeseries.model_snapshots        -- Mentat model performance snapshots
timeseries.trade_attributions     -- Mentat 5-factor PnL attribution
timeseries.audit_log              -- Mentat governance audit trail
timeseries.quality_history        -- Mentat leader quality scores
timeseries.alerts                 -- Mentat leader alerts
timeseries.reputation_history     -- Mentat leader reputation history
timeseries.feature_values         -- Mentat feature store values

timeseries.exchange_fill          -- Crank exchange fills
timeseries.execution_fill         -- Crank prediction fills
timeseries.probability_estimate   -- Crank quant engine estimates
timeseries.calibration_record     -- Crank calibration data
timeseries.quant_signal_log       -- Crank quant signals
timeseries.shadow_pnl_snapshot    -- Crank shadow PnL
timeseries.shadow_settled         -- Crank shadow settlements
timeseries.leader_metrics_daily   -- Crank leader daily metrics
timeseries.leader_score_snapshot  -- Crank leader scores
timeseries.leader_event_log       -- Crank leader events
```

### Continuous Aggregates (materialized rollups)

```sql
-- Rolling PnL by model (1h, 1d, 7d buckets)
CREATE MATERIALIZED VIEW timeseries.execution_pnl_hourly ...;

-- Feature drift metrics (1h buckets)
CREATE MATERIALIZED VIEW timeseries.feature_drift_hourly ...;

-- Leader win rate rolling (1d buckets)
CREATE MATERIALIZED VIEW timeseries.leader_daily_stats ...;

-- Signal accuracy (1d buckets)
CREATE MATERIALIZED VIEW timeseries.signal_accuracy_daily ...;
```

### Compression & Retention Policies

| Hypertable | Compress after | Drop after |
|-----------|---------------|------------|
| audit_log | 30 days | never |
| execution_results | 7 days | 2 years |
| feature_values | 7 days | 1 year |
| exchange_fill / execution_fill | 7 days | 2 years |
| quality_history | 7 days | 1 year |
| reputation_history | 7 days | 1 year |
| probability_estimate | 3 days | 6 months |
| quant_signal_log | 3 days | 6 months |
| shadow_pnl_snapshot | 7 days | 1 year |

---

## Implementation Plan

### Phase A: Database Abstraction Layer (Mentat)

**Goal:** Introduce a `DatabaseBackend` protocol that both SQLite and PostgreSQL implement, allowing incremental migration.

#### A1. Core abstraction

Create `src/mentat/db/` package:

```
src/mentat/db/
  __init__.py          # DatabaseBackend protocol, get_backend()
  config.py            # DATABASE_URL parsing, connection params
  sqlite_backend.py    # Current SQLite logic wrapped in protocol
  pg_backend.py        # PostgreSQL implementation (psycopg3)
  pool.py              # Connection pool management
  migrations.py        # Alembic-style migration runner for PG
```

- `DatabaseBackend` protocol: `execute()`, `execute_write()`, `executemany()`, `fetch_one()`, `fetch_all()`, `close()`
- Config: Parse `DATABASE_URL` env var (postgres://... or sqlite:///...)
- Factory: `get_backend()` returns SQLite or PG based on config

#### A2. Migrate DB modules to use abstraction

Update each module to accept `DatabaseBackend` instead of raw sqlite3:
1. `execution/db.py` → delegates to backend
2. `governance/db.py` → delegates to backend
3. `polymarket/monitor_db.py` → delegates to backend
4. `polymarket/reputation_db.py` → delegates to backend
5. `feature_store/db.py` → delegates to backend
6. `migrations/runner.py` → backend-aware migrations

#### A3. Update app.py singletons

All `_get_*_db()` functions in `api/app.py` use `get_backend()`:
- Single shared connection pool for all modules
- PG: `max_connections=20` via `psycopg_pool.ConnectionPool`
- SQLite: existing pool pattern (backward compat)

### Phase B: PostgreSQL Schema & Migrations (Mentat)

#### B1. Initial migration files

Create Alembic or custom migration system for PostgreSQL:
- All 3 schemas (mentat, crank, timeseries)
- All regular tables with proper PG types (TEXT→VARCHAR, INTEGER→BIGINT for ms timestamps)
- All hypertables with `create_hypertable()` calls
- All indexes

#### B2. Data migration script

```python
# scripts/migrate_sqlite_to_pg.py
# For each SQLite DB:
#   1. Read all rows
#   2. Batch INSERT into PG (COPY for hypertables)
#   3. Verify row counts match
#   4. Verify checksums on critical financial data
```

#### B3. Continuous aggregates

Define materialized views for rollup data.

### Phase C: PostgreSQL Backend (Crank)

#### C1. Add sqlx dependency

```toml
# Cargo.toml
sqlx = { version = "0.8", features = ["runtime-tokio", "tls-rustls", "postgres", "chrono", "uuid"] }
```

#### C2. Database abstraction trait

```rust
// src/db/mod.rs
#[async_trait]
pub trait Store: Send + Sync {
    async fn execute(&self, query: &str, params: &[&(dyn ToSql + Sync)]) -> Result<u64>;
    async fn fetch_one<T: FromRow>(&self, query: &str, params: &[&(dyn ToSql + Sync)]) -> Result<T>;
    async fn fetch_all<T: FromRow>(&self, query: &str, params: &[&(dyn ToSql + Sync)]) -> Result<Vec<T>>;
}
```

#### C3. Migrate stores

Each Crank store gets a PG implementation:
1. `prediction/execution_store.rs` → PG pool
2. `exchange/execution_store.rs` → PG pool
3. `prediction/polymarket/wallet_intel/store.rs` → PG pool
4. `quant_engine/store.rs` → PG pool

#### C4. Config changes

```toml
# config.toml
[database]
url = "postgres://crank:password@localhost:5432/crank"
max_connections = 20
```

Fallback: if `[database]` not present, use existing SQLite paths.

### Phase D: Shared Database

#### D1. Single PostgreSQL instance

Both Mentat and Crank connect to the same PostgreSQL server with different schemas:
- Mentat writes to `mentat.*` and `timeseries.*` (Mentat-owned hypertables)
- Crank writes to `crank.*` and `timeseries.*` (Crank-owned hypertables)
- Cross-schema reads via qualified names

#### D2. Connection config

```bash
# Both repos
DATABASE_URL=postgres://user:pass@localhost:5432/trading
```

### Phase E: Testing & Rollout

#### E1. Dual-write mode

Both SQLite and PG receive writes simultaneously. PG reads are validated against SQLite reads. Financial data checksums must match.

#### E2. Test suite

- All 1839 Mentat tests must pass with PG backend
- All Crank tests must pass with PG backend
- New integration tests: Mentat POST → PG → Crank read
- Stress test: concurrent write throughput comparison

#### E3. Migration runbook

1. Provision PostgreSQL 16 + TimescaleDB
2. Run schema migrations
3. Run data migration script
4. Enable dual-write mode
5. Validate data integrity
6. Switch reads to PG
7. Disable SQLite writes
8. Remove SQLite code

---

## Dependencies

### Mentat (Python)

Add to `pyproject.toml`:
```toml
[project.optional-dependencies]
postgres = [
    "psycopg[binary,pool]>=3.1",
]
```

### Crank (Rust)

Add to `Cargo.toml`:
```toml
sqlx = { version = "0.8", features = ["runtime-tokio", "tls-rustls", "postgres", "chrono", "uuid"], optional = true }
```

New feature flag:
```toml
[features]
postgres = ["dep:sqlx"]
```

---

## Environment Variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `DATABASE_URL` | `sqlite:///` (current behavior) | Connection string |
| `DATABASE_MAX_CONNECTIONS` | `20` | Pool size |
| `DATABASE_SCHEMA_MENTAT` | `mentat` | Mentat schema name |
| `DATABASE_SCHEMA_CRANK` | `crank` | Crank schema name |
| `DATABASE_SCHEMA_TIMESERIES` | `timeseries` | Hypertable schema name |
| `DATABASE_SSL_MODE` | `prefer` | TLS mode for PG |

---

## Risk Assessment

| Risk | Mitigation |
|------|------------|
| Data loss during migration | Dual-write mode; SQLite remains read source until PG validated |
| Financial data corruption | Checksum verification on every batch; no defaults/fallbacks for financial fields |
| Performance regression | Benchmark SQLite vs PG for all hot-path queries before cutover |
| Test suite breakage | SQLite backend remains default; PG activated via env var |
| Deployment complexity | Docker Compose for dev; Helm chart already exists for k8s |

---

## Execution Order

1. **Phase A** (Mentat abstraction) — no production impact, backward compatible
2. **Phase C1-C2** (Crank abstraction) — parallel with Phase A
3. **Phase B** (PG schema + migrations) — requires Phase A
4. **Phase C3-C4** (Crank PG stores) — requires Phase C1-C2
5. **Phase D** (shared database) — requires Phase B + Phase C
6. **Phase E** (testing + rollout) — requires all above

Start with Phase A1 (Mentat abstraction layer).
