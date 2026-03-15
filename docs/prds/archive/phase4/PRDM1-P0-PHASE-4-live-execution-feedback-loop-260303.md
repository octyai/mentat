# PRDM1 — Live Execution Feedback Loop: Ingestion & Prediction Tracking

**PRD:** `PRD-P0-PHASE-4-live-execution-feedback-loop-260303.md`
**Doc ID:** M-PRD-037 / M1
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Completed
**Last updated:** 2026-03-03

> PRDM1 covers the **execution ingestion layer** (`ExecutionDB`), the `ExecutionResult`, `PredictionRecord`, and `PerformanceSnapshot` dataclasses, the live-vs-backtest comparison logic (`compare_live_vs_backtest()`), performance snapshot building (`build_performance_snapshot()`), and the first 5 API endpoints for trades and metrics. No drift detection, no retraining queue, no approval gates in this milestone.

---

## Tasks

- [x] T1: `src/mentat/execution/schema.py` — `ExecutionResult`, `PredictionRecord`, `PerformanceSnapshot` dataclasses; all fields per PRD spec; `PerformanceSnapshot.snapshot_id` generated as `uuid4()` on construction
- [x] T2: `src/mentat/execution/db.py` — `ExecutionDB` class; `__init__(db_path)` creates SQLite DB with WAL mode and schema migrations for all 3 tables: `execution_results`, `prediction_records`, `model_performance_snapshots`
- [x] T3: `ExecutionDB` CRUD methods — `upsert_execution`, `get_execution`, `list_executions`, `insert_prediction_record`, `get_prediction_record`, `upsert_performance_snapshot`, `get_performance_snapshots`, `get_unsettled_trades`, `settle_trade`
- [x] T4: `src/mentat/execution/tracker.py` — `ExecutionTracker` class with `compare_live_vs_backtest(leader_address, backtest_pnl, backtest_sharpe, backtest_win_rate, days_lookback=7)` method returning `LiveVsBacktestComparison` with computed `performance_ratio` and `degradation_severity`; logic per PRD spec (none/mild/moderate/severe thresholds at 0.9/0.6/0.3)
- [x] T5: `src/mentat/execution/tracker.py` — `build_performance_snapshot(leader_address, backtest_pnl, backtest_sharpe, backtest_win_rate, note="")` method; computes live metrics from settled trades over default 7-day window; returns `PerformanceSnapshot` and persists via `db.upsert_performance_snapshot()`
- [x] T6: `src/mentat/execution/__init__.py` — export `ExecutionDB`, `ExecutionResult`, `PredictionRecord`, `PerformanceSnapshot`, `ExecutionTracker`, `LiveVsBacktestComparison`
- [x] T7: `src/mentat/api/app.py` — POST /api/execution/trades endpoint; validates ExecutionResult payload; calls `db.upsert_execution()` and `db.insert_prediction_record()`; returns 201 with trade_id and ingested_at
- [x] T8: `src/mentat/api/app.py` — PATCH /api/execution/{trade_id}/settle endpoint; updates realized_pnl and settlement_ts_ms; returns 200 with updated ExecutionResult; 404 if trade_id not found
- [x] T9: `src/mentat/api/app.py` — GET /api/execution/metrics endpoint; query params leader_address, days_lookback, limit; returns execution metrics including live_pnl, live_sharpe, live_win_rate, avg_prediction_score, recent_prediction_accuracy, consecutive_losses
- [x] T10: `src/mentat/api/app.py` — GET /api/execution/comparison endpoint; query param leader_address, days_lookback; calls `ExecutionTracker.compare_live_vs_backtest()` and returns `LiveVsBacktestComparison` JSON with all fields
- [x] T11: `tests/test_execution_schema.py` — 6 tests covering T1 scope
- [x] T12: `tests/test_execution_db.py` — 18 tests covering T2 and T3 scope
- [x] T13: `tests/test_execution_tracker.py` — 14 tests covering T4 and T5 scope
- [x] T14: `tests/test_execution_api.py` — 6 tests covering T7–T10 scope (API endpoints)

---

## Tests (44 tests in test suite)

### ExecutionSchema (T1)

- [x] test_execution_result_dataclass — ExecutionResult instantiation with required fields succeeds
- [x] test_execution_result_optional_fields — realized_pnl and settlement_ts_ms are optional, default to None
- [x] test_prediction_record_dataclass — PredictionRecord instantiation with all fields succeeds
- [x] test_performance_snapshot_dataclass — PerformanceSnapshot instantiation succeeds; snapshot_id is non-empty string
- [x] test_live_vs_backtest_comparison_dataclass — LiveVsBacktestComparison with degradation_severity enum

### ExecutionDB (T2 + T3)

- [x] test_execution_db_creates_tables — all 3 tables exist after `ExecutionDB.__init__`
- [x] test_execution_db_wal_mode — `PRAGMA journal_mode` returns "wal"
- [x] test_upsert_execution_insert — new execution persisted and retrievable via `get_execution`
- [x] test_upsert_execution_update — second upsert overwrites first; realized_pnl updated correctly
- [x] test_get_execution_none_when_missing — returns None for unknown trade_id
- [x] test_list_executions_returns_leader_trades — all trades for leader_address returned
- [x] test_list_executions_filters_by_since_ts — trades before since_ts excluded
- [x] test_list_executions_respects_limit — returns at most `limit` rows
- [x] test_insert_prediction_record — record persisted and retrievable via `get_prediction_record`
- [x] test_get_prediction_record_none_when_missing — returns None for unknown trade_id
- [x] test_upsert_performance_snapshot — snapshot persisted and retrievable
- [x] test_get_performance_snapshots_ordered — snapshots ordered by timestamp descending
- [x] test_get_unsettled_trades — returns only ExecutionResult rows where realized_pnl is NULL
- [x] test_settle_trade_updates_pnl — `settle_trade()` updates realized_pnl and settlement_ts_ms; retrievable via `get_execution`
- [x] test_settle_trade_404_on_missing — `settle_trade()` raises on unknown trade_id

### ExecutionTracker (T4 + T5)

- [x] test_compare_live_vs_backtest_calculates_performance_ratio — live_pnl / backtest_pnl computed correctly
- [x] test_degradation_severity_none — performance_ratio >= 0.9 returns "none"
- [x] test_degradation_severity_mild — 0.6 <= performance_ratio < 0.9 returns "mild"
- [x] test_degradation_severity_moderate — 0.3 <= performance_ratio < 0.6 returns "moderate"
- [x] test_degradation_severity_severe — performance_ratio < 0.3 returns "severe"
- [x] test_compare_live_vs_backtest_with_no_settled_trades — live_pnl defaults to 0 when no settled trades
- [x] test_compare_live_vs_backtest_sharpe_calculation — live_sharpe computed from trade PnLs; matches expected formula
- [x] test_compare_live_vs_backtest_win_rate — win_rate = count(pnl > 0) / count(settled)
- [x] test_build_performance_snapshot_creates_snapshot — returns PerformanceSnapshot with all fields populated
- [x] test_build_performance_snapshot_persists_to_db — after `build_performance_snapshot()`, queryable via `get_performance_snapshots()`
- [x] test_build_performance_snapshot_note_included — optional note field included in snapshot
- [x] test_tracker_respects_days_lookback — trades outside days_lookback window excluded from metrics
- [x] test_tracker_safe_division_zero_backtest_pnl — performance_ratio clamped when backtest_pnl is 0 or negative

### API Endpoints (T7–T10)

- [x] test_post_execution_trades_201_created — POST /api/execution/trades returns 201 with trade_id and ingested_at
- [x] test_post_execution_trades_validates_required_fields — missing field returns 400
- [x] test_post_execution_trades_409_conflict — POST same trade_id twice returns 409
- [x] test_patch_settle_trade_200_ok — PATCH /api/execution/{trade_id}/settle returns 200 with updated fields
- [x] test_patch_settle_trade_404_not_found — PATCH unknown trade_id returns 404
- [x] test_patch_settle_missing_fields — PATCH without realized_pnl or settlement_ts_ms returns 400
- [x] test_get_execution_metrics_returns_json — GET /api/execution/metrics returns 200 with metrics object
- [x] test_get_execution_metrics_query_params — leader_address required; days_lookback and limit optional
- [x] test_get_execution_metrics_consecutive_losses — consecutive_losses count includes unbroken losing streak
- [x] test_get_execution_metrics_prediction_accuracy — recent_prediction_accuracy computed from directional match
- [x] test_get_execution_comparison_returns_json — GET /api/execution/comparison returns 200 with LiveVsBacktestComparison fields
- [x] test_get_execution_comparison_query_params — leader_address required; days_lookback optional
- [x] test_get_execution_comparison_404_insufficient_data — returns 404 if no trades for leader

---

## Definition of Done

- [x] dataset contract changes: new SQLite schema (not a Parquet or feature contract change; no parity test update required)
- [x] feature contract changes: none (ExecutionResult and PredictionRecord are ingestion inputs, not feature outputs)
- [x] export + ingestion validation: N/A (no bundle output in PRDM1)
- [x] parity test pass/fail: all 44 new tests pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/execution/__init__.py` | Module init and exports |
| `src/mentat/execution/schema.py` | ExecutionResult, PredictionRecord, PerformanceSnapshot, LiveVsBacktestComparison dataclasses |
| `src/mentat/execution/db.py` | ExecutionDB class with SQLite schema and full CRUD methods |
| `src/mentat/execution/tracker.py` | ExecutionTracker class with compare_live_vs_backtest and build_performance_snapshot methods |
| `src/mentat/api/app.py` | 4 new endpoints: POST /api/execution/trades, PATCH /api/execution/{trade_id}/settle, GET /api/execution/metrics, GET /api/execution/comparison |
| `tests/test_execution_schema.py` | 6 tests covering dataclass instantiation and validation |
| `tests/test_execution_db.py` | 18 tests covering ExecutionDB CRUD and schema |
| `tests/test_execution_tracker.py` | 14 tests covering comparison logic and snapshot building |
| `tests/test_execution_api.py` | 6 tests covering API endpoint contracts and error handling |
