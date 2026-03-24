"""Schema definitions for PostgreSQL + TimescaleDB backend.

Provides DDL for all Mentat tables. Each module calls its schema function
during initialization to ensure tables exist.
"""

from __future__ import annotations

from mentat.db.backend import DatabaseBackend


# ---------------------------------------------------------------------------
# Execution tables
# ---------------------------------------------------------------------------

EXECUTION_SCHEMA = """\
-- execution_results is a hypertable (time-series)
-- Financial columns use NUMERIC(18,9) to avoid IEEE 754 rounding errors.
CREATE TABLE IF NOT EXISTS timeseries.execution_results (
    trade_id TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    venue TEXT NOT NULL,
    side TEXT NOT NULL,
    price NUMERIC(18,9) NOT NULL,
    size NUMERIC(18,9) NOT NULL,
    fee NUMERIC(18,9) NOT NULL,
    timestamp_ms BIGINT NOT NULL,
    market_id TEXT DEFAULT '',
    slippage_ticks NUMERIC(18,9) DEFAULT 0,
    latency_ms DOUBLE PRECISION DEFAULT 0,
    settled BOOLEAN DEFAULT FALSE,
    settlement_price NUMERIC(18,9),
    realized_pnl NUMERIC(18,9),
    model_predicted_score DOUBLE PRECISION,
    signal_ts_ms BIGINT,
    leader_address TEXT NOT NULL DEFAULT '',
    regime_label TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (trade_id, timestamp_ms)
);
SELECT create_hypertable('timeseries.execution_results', 'timestamp_ms',
    chunk_time_interval => 86400000,  -- 1 day in ms
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS timeseries.prediction_records (
    prediction_id TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    predicted_score DOUBLE PRECISION NOT NULL,
    predicted_direction TEXT NOT NULL,
    actual_direction TEXT,
    actual_pnl NUMERIC(18,9),
    correct BOOLEAN,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (prediction_id, created_at)
);
SELECT create_hypertable('timeseries.prediction_records', 'created_at',
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS timeseries.model_snapshots (
    snapshot_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    snapshot_at TIMESTAMPTZ NOT NULL,
    n_trades INTEGER DEFAULT 0,
    n_settled INTEGER DEFAULT 0,
    total_pnl NUMERIC(18,9) DEFAULT 0,
    win_rate DOUBLE PRECISION DEFAULT 0,
    avg_latency_ms DOUBLE PRECISION DEFAULT 0,
    prediction_accuracy DOUBLE PRECISION DEFAULT 0,
    data JSONB DEFAULT '{}',
    PRIMARY KEY (snapshot_id, snapshot_at)
);
SELECT create_hypertable('timeseries.model_snapshots', 'snapshot_at',
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS timeseries.trade_attributions (
    trade_id TEXT NOT NULL,
    leader_address TEXT NOT NULL,
    venue TEXT NOT NULL,
    realized_pnl NUMERIC(18,9) NOT NULL,
    leader_alpha NUMERIC(18,9) NOT NULL,
    timing_slippage NUMERIC(18,9) NOT NULL,
    fee_drag NUMERIC(18,9) NOT NULL,
    regime_mismatch NUMERIC(18,9) NOT NULL,
    correlation_cost NUMERIC(18,9) NOT NULL,
    regime_at_trade TEXT,
    regime_at_training TEXT,
    attribution_ts TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (trade_id, attribution_ts)
);
SELECT create_hypertable('timeseries.trade_attributions', 'attribution_ts',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_exec_strategy ON timeseries.execution_results(strategy_id, timestamp_ms DESC);
CREATE INDEX IF NOT EXISTS idx_exec_model ON timeseries.execution_results(model_id, timestamp_ms DESC);
CREATE INDEX IF NOT EXISTS idx_pred_model ON timeseries.prediction_records(model_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_snap_model ON timeseries.model_snapshots(model_id, snapshot_at DESC);
CREATE INDEX IF NOT EXISTS idx_attr_leader ON timeseries.trade_attributions(leader_address, attribution_ts DESC);
"""


# ---------------------------------------------------------------------------
# Governance tables
# ---------------------------------------------------------------------------

GOVERNANCE_SCHEMA = """\
-- audit_log is a hypertable (append-only, time-indexed)
CREATE TABLE IF NOT EXISTS timeseries.audit_log (
    log_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    correlation_id TEXT NOT NULL DEFAULT '',
    entity_type TEXT NOT NULL DEFAULT '',
    entity_id TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL DEFAULT '',
    details JSONB DEFAULT '{}',
    previous_state JSONB DEFAULT '{}',
    new_state JSONB DEFAULT '{}',
    severity TEXT NOT NULL DEFAULT 'info',
    PRIMARY KEY (log_id, timestamp)
);
SELECT create_hypertable('timeseries.audit_log', 'timestamp',
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS mentat.model_lineage (
    lineage_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    parent_model_id TEXT DEFAULT '',
    dataset_hash TEXT DEFAULT '',
    feature_hash TEXT DEFAULT '',
    config_hash TEXT DEFAULT '',
    training_request_id TEXT DEFAULT '',
    promotion_decision_id TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL,
    metadata JSONB DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS mentat.promotion_decisions (
    decision_id TEXT PRIMARY KEY,
    champion_id TEXT NOT NULL,
    challenger_id TEXT NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    metrics JSONB DEFAULT '{}',
    auto_promoted BOOLEAN DEFAULT FALSE,
    rolled_back BOOLEAN DEFAULT FALSE,
    rolled_back_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS mentat.model_cards (
    card_id TEXT PRIMARY KEY,
    model_id TEXT UNIQUE NOT NULL,
    model_name TEXT NOT NULL DEFAULT '',
    model_type TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    training_data_summary JSONB DEFAULT '{}',
    performance_metrics JSONB DEFAULT '{}',
    feature_names JSONB DEFAULT '[]',
    hyperparameters JSONB DEFAULT '{}',
    lineage_id TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_audit_entity ON timeseries.audit_log(entity_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_event_type ON timeseries.audit_log(event_type, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_lineage_model ON mentat.model_lineage(model_id);
CREATE INDEX IF NOT EXISTS idx_lineage_parent ON mentat.model_lineage(parent_model_id);
CREATE INDEX IF NOT EXISTS idx_decisions_created ON mentat.promotion_decisions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_cards_model ON mentat.model_cards(model_id);
"""


# ---------------------------------------------------------------------------
# Monitor tables
# ---------------------------------------------------------------------------

MONITOR_SCHEMA = """\
CREATE TABLE IF NOT EXISTS timeseries.quality_history (
    address TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    score DOUBLE PRECISION NOT NULL,
    grade TEXT NOT NULL,
    components_json JSONB NOT NULL,
    PRIMARY KEY (address, timestamp)
);
SELECT create_hypertable('timeseries.quality_history', 'timestamp',
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS timeseries.alerts (
    id BIGSERIAL,
    address TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (id, timestamp)
);
SELECT create_hypertable('timeseries.alerts', 'timestamp',
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS mentat.analysis_meta (
    address TEXT PRIMARY KEY,
    last_analyzed_at TIMESTAMPTZ NOT NULL,
    primary_family TEXT,
    primary_confidence DOUBLE PRECISION,
    mean_edge NUMERIC(18,9),
    n_trades INTEGER
);
"""


# ---------------------------------------------------------------------------
# Reputation tables
# ---------------------------------------------------------------------------

REPUTATION_SCHEMA = """\
CREATE TABLE IF NOT EXISTS mentat.leader_reputation (
    leader_address TEXT PRIMARY KEY,
    reputation_score DOUBLE PRECISION NOT NULL,
    quality_score DOUBLE PRECISION NOT NULL,
    reputation_grade TEXT NOT NULL,
    trend TEXT NOT NULL DEFAULT 'stable',
    trend_slope DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    decay_rate DOUBLE PRECISION NOT NULL,
    regime_at_update TEXT,
    n_observations INTEGER NOT NULL DEFAULT 1,
    last_updated TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS timeseries.reputation_history (
    id BIGSERIAL,
    leader_address TEXT NOT NULL,
    reputation_score DOUBLE PRECISION NOT NULL,
    quality_score DOUBLE PRECISION NOT NULL,
    observation DOUBLE PRECISION NOT NULL,
    decay_rate DOUBLE PRECISION NOT NULL,
    regime TEXT,
    recorded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (id, recorded_at)
);
SELECT create_hypertable('timeseries.reputation_history', 'recorded_at',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_rep_hist_addr ON timeseries.reputation_history(leader_address, recorded_at DESC);
"""


# ---------------------------------------------------------------------------
# Feature store tables
# ---------------------------------------------------------------------------

FEATURE_STORE_SCHEMA = """\
CREATE TABLE IF NOT EXISTS mentat.feature_definitions (
    feature_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL DEFAULT 1,
    description TEXT DEFAULT '',
    data_type TEXT NOT NULL DEFAULT 'float64',
    source TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    metadata JSONB DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS timeseries.feature_values (
    id BIGSERIAL,
    feature_id TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    timestamp_ms BIGINT NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (id, timestamp_ms)
);
SELECT create_hypertable('timeseries.feature_values', 'timestamp_ms',
    chunk_time_interval => 86400000,
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS mentat.feature_sets (
    set_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    feature_ids JSONB DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS mentat.feature_lineage (
    lineage_id TEXT PRIMARY KEY,
    feature_id TEXT NOT NULL REFERENCES mentat.feature_definitions(feature_id),
    source_type TEXT NOT NULL DEFAULT '',
    source_id TEXT DEFAULT '',
    transformation TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fv_feature_entity_ts ON timeseries.feature_values(feature_id, entity_id, timestamp_ms DESC);
CREATE INDEX IF NOT EXISTS idx_fv_entity_ts ON timeseries.feature_values(entity_id, timestamp_ms DESC);
CREATE INDEX IF NOT EXISTS idx_fd_name ON mentat.feature_definitions(name);
CREATE INDEX IF NOT EXISTS idx_fd_status ON mentat.feature_definitions(status);
CREATE INDEX IF NOT EXISTS idx_fl_feature ON mentat.feature_lineage(feature_id);
"""


# ---------------------------------------------------------------------------
# Retraining tables
# ---------------------------------------------------------------------------

RETRAINING_SCHEMA = """\
CREATE TABLE IF NOT EXISTS mentat.retraining_requests (
    request_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    strategy_id TEXT DEFAULT '',
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_approval',
    priority TEXT DEFAULT 'normal',
    created_at TIMESTAMPTZ NOT NULL,
    approved_at TIMESTAMPTZ,
    approved_by TEXT,
    completed_at TIMESTAMPTZ,
    details JSONB DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_retrain_model ON mentat.retraining_requests(model_id);
CREATE INDEX IF NOT EXISTS idx_retrain_status ON mentat.retraining_requests(status);
"""


# ---------------------------------------------------------------------------
# Portfolio tracker tables
# ---------------------------------------------------------------------------

PORTFOLIO_TRACKER_SCHEMA = """\
CREATE TABLE IF NOT EXISTS timeseries.portfolio_snapshots (
    snapshot_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    weights JSONB NOT NULL,
    expected_edge DOUBLE PRECISION NOT NULL,
    n_leaders INTEGER NOT NULL,
    source TEXT NOT NULL,
    rebalance_record_id TEXT,
    PRIMARY KEY (snapshot_id, timestamp)
);
SELECT create_hypertable('timeseries.portfolio_snapshots', 'timestamp',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_snapshots_source ON timeseries.portfolio_snapshots(source, timestamp DESC);
"""


# ---------------------------------------------------------------------------
# Rebalancing reactor tables
# ---------------------------------------------------------------------------

REBALANCING_SCHEMA = """\
CREATE TABLE IF NOT EXISTS timeseries.rebalance_history (
    record_id TEXT NOT NULL,
    trigger TEXT NOT NULL,
    trigger_event_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    executed BOOLEAN NOT NULL,
    skipped_reason TEXT,
    old_weights JSONB NOT NULL,
    new_weights JSONB NOT NULL,
    weight_shift DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (record_id, timestamp)
);
SELECT create_hypertable('timeseries.rebalance_history', 'timestamp',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_rebalance_trigger ON timeseries.rebalance_history(trigger, timestamp DESC);
"""


# ---------------------------------------------------------------------------
# Continuous aggregates (TimescaleDB)
# ---------------------------------------------------------------------------

CONTINUOUS_AGGREGATES = """\
-- Rolling PnL by model (1-hour buckets)
CREATE MATERIALIZED VIEW IF NOT EXISTS timeseries.execution_pnl_hourly
WITH (timescaledb.continuous) AS
SELECT
    model_id,
    time_bucket('1 hour', to_timestamp(timestamp_ms / 1000.0)) AS bucket,
    COUNT(*) AS n_trades,
    COUNT(*) FILTER (WHERE settled = TRUE) AS n_settled,
    SUM(realized_pnl) FILTER (WHERE settled = TRUE) AS total_pnl,
    AVG(realized_pnl) FILTER (WHERE settled = TRUE) AS avg_pnl,
    SUM(fee) AS total_fees,
    AVG(latency_ms) AS avg_latency_ms
FROM timeseries.execution_results
GROUP BY model_id, bucket
WITH NO DATA;

SELECT add_continuous_aggregate_policy('timeseries.execution_pnl_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- Feature drift monitoring (1-hour buckets)
CREATE MATERIALIZED VIEW IF NOT EXISTS timeseries.feature_drift_hourly
WITH (timescaledb.continuous) AS
SELECT
    feature_id,
    entity_id,
    time_bucket('1 hour', to_timestamp(timestamp_ms / 1000.0)) AS bucket,
    COUNT(*) AS n_values,
    AVG(value) AS mean_value,
    STDDEV(value) AS stddev_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value
FROM timeseries.feature_values
GROUP BY feature_id, entity_id, bucket
WITH NO DATA;

SELECT add_continuous_aggregate_policy('timeseries.feature_drift_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- Leader quality daily stats
CREATE MATERIALIZED VIEW IF NOT EXISTS timeseries.leader_quality_daily
WITH (timescaledb.continuous) AS
SELECT
    address,
    time_bucket('1 day', timestamp) AS bucket,
    COUNT(*) AS n_observations,
    AVG(score) AS avg_score,
    MIN(score) AS min_score,
    MAX(score) AS max_score,
    MAX(grade) AS latest_grade
FROM timeseries.quality_history
GROUP BY address, bucket
WITH NO DATA;

SELECT add_continuous_aggregate_policy('timeseries.leader_quality_daily',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 day',
    schedule_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Audit log daily summary
CREATE MATERIALIZED VIEW IF NOT EXISTS timeseries.audit_summary_daily
WITH (timescaledb.continuous) AS
SELECT
    event_type,
    severity,
    time_bucket('1 day', timestamp) AS bucket,
    COUNT(*) AS n_events
FROM timeseries.audit_log
GROUP BY event_type, severity, bucket
WITH NO DATA;

SELECT add_continuous_aggregate_policy('timeseries.audit_summary_daily',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 day',
    schedule_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Reputation trend daily
CREATE MATERIALIZED VIEW IF NOT EXISTS timeseries.reputation_trend_daily
WITH (timescaledb.continuous) AS
SELECT
    leader_address,
    time_bucket('1 day', recorded_at) AS bucket,
    COUNT(*) AS n_updates,
    AVG(reputation_score) AS avg_reputation,
    AVG(quality_score) AS avg_quality,
    AVG(observation) AS avg_observation
FROM timeseries.reputation_history
GROUP BY leader_address, bucket
WITH NO DATA;

SELECT add_continuous_aggregate_policy('timeseries.reputation_trend_daily',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 day',
    schedule_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);
"""

# Compression and retention policies
COMPRESSION_RETENTION = """\
-- Compression policies (compress old chunks to save storage)
SELECT alter_job(
    (SELECT job_id FROM timescaledb_information.jobs
     WHERE hypertable_name = ht AND proc_name = 'policy_compression' LIMIT 1),
    scheduled => TRUE
)
FROM (VALUES
    ('execution_results'),
    ('prediction_records'),
    ('audit_log'),
    ('quality_history'),
    ('feature_values'),
    ('reputation_history'),
    ('portfolio_snapshots'),
    ('rebalance_history')
) AS t(ht)
WHERE EXISTS (
    SELECT 1 FROM timescaledb_information.jobs
    WHERE hypertable_name = ht AND proc_name = 'policy_compression'
);

-- Add compression if not already set
SELECT add_compression_policy('timeseries.execution_results',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.prediction_records',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.audit_log',
    compress_after => INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.quality_history',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.feature_values',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.reputation_history',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.portfolio_snapshots',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_compression_policy('timeseries.rebalance_history',
    compress_after => INTERVAL '7 days', if_not_exists => TRUE);

-- Retention policies (drop old data)
SELECT add_retention_policy('timeseries.execution_results',
    drop_after => INTERVAL '2 years', if_not_exists => TRUE);
SELECT add_retention_policy('timeseries.feature_values',
    drop_after => INTERVAL '1 year', if_not_exists => TRUE);
SELECT add_retention_policy('timeseries.quality_history',
    drop_after => INTERVAL '1 year', if_not_exists => TRUE);
SELECT add_retention_policy('timeseries.reputation_history',
    drop_after => INTERVAL '1 year', if_not_exists => TRUE);
"""


# ---------------------------------------------------------------------------
# Discovery tables
# ---------------------------------------------------------------------------

DISCOVERY_SCHEMA = """\
CREATE SCHEMA IF NOT EXISTS mentat;
CREATE SCHEMA IF NOT EXISTS timeseries;

-- Discovered leaders audit trail
CREATE TABLE IF NOT EXISTS mentat.discovered_leaders (
    discovery_id TEXT PRIMARY KEY,
    leader_address TEXT NOT NULL,
    venue TEXT NOT NULL,
    quality_score DOUBLE PRECISION NOT NULL,
    win_rate DOUBLE PRECISION,
    n_trades INTEGER,
    total_pnl NUMERIC(18,9),
    avg_trade_size NUMERIC(18,9),
    crawler_source TEXT NOT NULL DEFAULT 'polymarket_leaderboard',
    discovered_at_ms BIGINT NOT NULL,
    discovery_confidence DOUBLE PRECISION,
    reputation_initialized BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(leader_address, venue)
);
CREATE INDEX IF NOT EXISTS idx_discovered_venue ON mentat.discovered_leaders(venue);
CREATE INDEX IF NOT EXISTS idx_discovered_ts ON mentat.discovered_leaders(discovered_at_ms DESC);

-- Discovery run log
CREATE TABLE IF NOT EXISTS timeseries.discovery_run_log (
    run_id TEXT NOT NULL,
    run_at TIMESTAMPTZ NOT NULL,
    duration_ms DOUBLE PRECISION NOT NULL,
    venues_scanned JSONB NOT NULL DEFAULT '[]',
    candidates_found INTEGER NOT NULL DEFAULT 0,
    new_leaders_count INTEGER NOT NULL DEFAULT 0,
    errors_json JSONB,
    PRIMARY KEY (run_id, run_at)
);

SELECT create_hypertable('timeseries.discovery_run_log', 'run_at', if_not_exists => TRUE);
"""


# ---------------------------------------------------------------------------
# Migration tracker tables
# ---------------------------------------------------------------------------

MIGRATION_TRACKER_SCHEMA = """\
CREATE SCHEMA IF NOT EXISTS mentat;
CREATE SCHEMA IF NOT EXISTS timeseries;

-- Leader aliases: links addresses believed to belong to the same trader.
-- Source = known leader, destination = suspected new account.
CREATE TABLE IF NOT EXISTS mentat.leader_aliases (
    alias_id TEXT PRIMARY KEY,
    source_address TEXT NOT NULL,
    destination_address TEXT NOT NULL,
    relation TEXT NOT NULL,           -- migrated | sister | possible | funding_source
    confidence DOUBLE PRECISION NOT NULL,
    total_transferred_usd DOUBLE PRECISION NOT NULL,
    transfer_count INTEGER NOT NULL,
    asset_types JSONB NOT NULL DEFAULT '[]',  -- ["usdc_e", "conditional_token", ...]
    first_transfer_ts BIGINT NOT NULL DEFAULT 0,
    last_transfer_ts BIGINT NOT NULL DEFAULT 0,
    is_polymarket_proxy BOOLEAN,
    destination_has_trades BOOLEAN,
    hop_depth INTEGER NOT NULL DEFAULT 1,
    intermediaries JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(source_address, destination_address)
);
CREATE INDEX IF NOT EXISTS idx_alias_source ON mentat.leader_aliases(source_address);
CREATE INDEX IF NOT EXISTS idx_alias_dest ON mentat.leader_aliases(destination_address);
CREATE INDEX IF NOT EXISTS idx_alias_confidence ON mentat.leader_aliases(confidence DESC);

-- Fund transfer log: on-chain transfers from tracked leader wallets.
-- Covers USDC.e (ERC20), native USDC, conditional tokens (ERC1155), and bridge ops.
CREATE TABLE IF NOT EXISTS timeseries.fund_transfer_log (
    transfer_id TEXT NOT NULL,
    tx_hash TEXT NOT NULL,
    block_number BIGINT NOT NULL,
    transfer_ts TIMESTAMPTZ NOT NULL,
    from_address TEXT NOT NULL,
    to_address TEXT NOT NULL,
    asset_type TEXT NOT NULL,         -- usdc_e | native_usdc | conditional_token | pol | bridge_withdrawal
    token_address TEXT NOT NULL,
    amount_raw TEXT NOT NULL,         -- raw token units (TEXT to avoid int overflow)
    amount_usd DOUBLE PRECISION NOT NULL,
    token_id BIGINT,                  -- ERC1155 token ID (null for ERC20)
    fee_amount_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    PRIMARY KEY (transfer_id, transfer_ts)
);
SELECT create_hypertable('timeseries.fund_transfer_log', 'transfer_ts', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_xfer_from ON timeseries.fund_transfer_log(from_address, transfer_ts DESC);
CREATE INDEX IF NOT EXISTS idx_xfer_to ON timeseries.fund_transfer_log(to_address, transfer_ts DESC);
CREATE INDEX IF NOT EXISTS idx_xfer_tx ON timeseries.fund_transfer_log(tx_hash);

-- Migration scan log: audit trail for migration detection runs.
CREATE TABLE IF NOT EXISTS timeseries.migration_scan_log (
    scan_id TEXT NOT NULL,
    leader_address TEXT NOT NULL,
    scan_ts TIMESTAMPTZ NOT NULL,
    duration_secs DOUBLE PRECISION NOT NULL,
    transfers_found INTEGER NOT NULL DEFAULT 0,
    candidates_found INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    PRIMARY KEY (scan_id, scan_ts)
);
SELECT create_hypertable('timeseries.migration_scan_log', 'scan_ts', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_mscan_leader ON timeseries.migration_scan_log(leader_address, scan_ts DESC);
"""


# ---------------------------------------------------------------------------
# Schema initialization helpers
# ---------------------------------------------------------------------------

# Map of schema names to their DDL constants
_SCHEMAS: dict[str, str] = {
    "execution": EXECUTION_SCHEMA,
    "governance": GOVERNANCE_SCHEMA,
    "monitor": MONITOR_SCHEMA,
    "reputation": REPUTATION_SCHEMA,
    "feature_store": FEATURE_STORE_SCHEMA,
    "retraining": RETRAINING_SCHEMA,
    "portfolio_tracker": PORTFOLIO_TRACKER_SCHEMA,
    "rebalancing": REBALANCING_SCHEMA,
    "discovery": DISCOVERY_SCHEMA,
    "migration_tracker": MIGRATION_TRACKER_SCHEMA,
    "continuous_aggregates": CONTINUOUS_AGGREGATES,
    "compression_retention": COMPRESSION_RETENTION,
}


def get_schema(name: str, dialect: str = "postgresql") -> str:
    """Get DDL for a named schema.

    The dialect parameter is accepted for backward compatibility but only
    'postgresql' is supported.
    """
    if dialect != "postgresql":
        raise ValueError(f"Unsupported dialect: {dialect}. Only 'postgresql' is supported.")
    if name not in _SCHEMAS:
        raise ValueError(f"Unknown schema: {name}")
    return _SCHEMAS[name]


def ensure_schema(backend: DatabaseBackend, name: str) -> None:
    """Create tables for the named schema."""
    ddl = get_schema(name, backend.dialect)
    backend.execute_script(ddl)
