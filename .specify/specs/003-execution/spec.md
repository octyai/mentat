# Feature Specification: Execution Module

**Feature Branch**: `003-execution`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation via `speckit.sync.backfill`

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

---

## Overview

The execution module is Mentat's central subsystem for ingesting live trade data from Crank, tracking model performance, detecting drift, managing human-approved retraining, and attributing PnL to orthogonal factors. It is the bridge between "model says trade" and "did the trade actually make money, and why?"

The module enforces a strict principle: **no automated action on real capital without human approval**. Drift detection raises alerts; retraining requests require explicit approval; model promotion evaluates champion vs challenger evidence.

---

## User Scenarios & Testing

### User Story 1 - Trade Ingestion & Settlement (Priority: P0)

As a platform operator, I want Crank's trade executions to be ingested and settled in Mentat
so that I have a complete, auditable record of every trade with realized PnL.

**Acceptance Scenarios**:

1. **Given** Crank sends a trade execution via POST `/api/execution/trades`, **When** the payload contains valid fields (trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms), **Then** the trade is persisted with UPSERT semantics on `(trade_id, timestamp_ms)` and an `EXECUTION_INGESTED` event is emitted.
2. **Given** a trade exists in the DB, **When** PATCH `/api/execution/trades/{trade_id}/settle` is called with settlement_price and realized_pnl, **Then** the trade is marked settled, an `EXECUTION_SETTLED` event is emitted, and attribution is auto-computed.
3. **Given** the trade has a `leader_address`, **When** settlement triggers auto-attribution, **Then** the 5-factor decomposition sums to `realized_pnl` within 1e-6 tolerance.

### User Story 2 - Execution Metrics & Timeline (Priority: P0)

As a platform operator, I want aggregate execution metrics per model
so that I can monitor win rate, total PnL, latency, slippage, and fees at a glance.

**Acceptance Scenarios**:

1. **Given** 10 settled trades for model "m1", **When** GET `/api/execution/metrics/m1` is called, **Then** the response contains n_trades, n_settled, total_pnl, win_rate, avg_latency_ms, avg_slippage_ticks, and total_fees.
2. **Given** periodic snapshots have been recorded, **When** GET `/api/execution/timeline/m1` is called, **Then** a time-ordered list of performance snapshots is returned.

### User Story 3 - Live vs Backtest Comparison (Priority: P1)

As a platform operator, I want to compare live performance against backtest predictions
so that I can detect when a model is underperforming expectations.

**Acceptance Scenarios**:

1. **Given** live trades and backtest metrics exist for model "m1", **When** GET `/api/execution/comparison/m1` is called, **Then** the response includes performance_ratio and degradation_severity (none/mild/moderate/severe).
2. **Given** live PnL is < 20% of backtest PnL, **When** comparison is computed, **Then** degradation_severity is "severe" (threshold: 0.2).
3. **Given** both live and backtest PnL are zero, **When** comparison is computed, **Then** performance_ratio is 1.0 (no degradation).

### User Story 4 - Drift Detection & Alerting (Priority: P0)

As a platform operator, I want automated drift detection to alert me when models degrade
so that I can take corrective action before losses compound.

**Acceptance Scenarios**:

1. **Given** a model has 25 settled trades all with negative PnL, **When** drift detection runs, **Then** a critical-severity alert is raised for performance drift.
2. **Given** a model's live/backtest ratio < 0.6, **When** drift detection runs, **Then** a warning-severity alert is raised.
3. **Given** a model's prediction accuracy drops below the configured threshold, **When** the PredictionAccuracyDriftDetector runs, **Then** an accuracy drift alert is raised.
4. **Given** 25 consecutive losing trades, **When** drift detection runs, **Then** a consecutive-loss alert is raised.
5. **Given** no settled trades or predictions for a model, **When** drift detection runs, **Then** no alerts are raised (no false positives on empty data).

### User Story 5 - 5-Factor PnL Attribution (Priority: P0)

As a platform operator, I want every settled trade decomposed into 5 orthogonal PnL factors
so that I can understand *why* a trade made or lost money.

**Acceptance Scenarios**:

1. **Given** a settled trade with realized_pnl, **When** `compute_trade_attribution()` is called, **Then** `leader_alpha + timing_slippage + fee_drag + regime_mismatch + correlation_cost == realized_pnl` (balance invariant, tolerance < 1e-6).
2. **Given** fee > 0, **When** attribution is computed, **Then** fee_drag <= 0 (fees are always a drag).
3. **Given** same regime at trade and training, **When** attribution is computed, **Then** regime_mismatch == 0.
4. **Given** different regimes and a loss, **When** attribution is computed, **Then** regime_mismatch < 0 (penalty).
5. **Given** no fair_value_at_signal provided, **When** attribution is computed, **Then** alpha absorbs PnL minus fees (graceful degradation).
6. **Given** on-chain fee enrichment via attribution_bridge, **When** attribution is computed, **Then** fee_drag uses the on-chain fee (not the estimated fee).

### User Story 6 - Leader & Portfolio Attribution Aggregation (Priority: P1)

As a platform operator, I want per-leader and portfolio-level attribution rollups
so that I can identify which leaders generate alpha and which are fee/slippage drains.

**Acceptance Scenarios**:

1. **Given** 3 trade attributions for leader "0x1", **When** GET `/api/execution/attribution/leader/0x1` is called, **Then** n_trades=3, totals are summed, and alpha_pct/slippage_pct/fee_drag_pct are computed.
2. **Given** attributions across 2 leaders, **When** GET `/api/execution/attribution/portfolio` is called, **Then** n_leaders=2, n_trades and totals aggregate across leaders.
3. **Given** no attributions exist for a leader, **When** the endpoint is called, **Then** 404 is returned.

### User Story 7 - Human-Approved Retraining (Priority: P0)

As a platform operator, I want drift alerts to create retraining requests that require my explicit approval
so that no model retrains automatically without my consent.

**Acceptance Scenarios**:

1. **Given** drift alerts for model "m1", **When** `maybe_trigger_retraining()` is called, **Then** a RetrainingRequest with status `pending_approval` is created.
2. **Given** a pending request already exists for "m1", **When** `maybe_trigger_retraining()` is called again, **Then** no duplicate request is created (deduplication).
3. **Given** a pending request, **When** `approve()` is called, **Then** status transitions to `approved`.
4. **Given** a pending request, **When** `reject()` is called, **Then** status transitions to `rejected`.
5. **Given** an approved request, **When** execution begins, **Then** status transitions through `completed` or `failed`.

### User Story 8 - Auto-Execute Approved Retraining (Priority: P1)

As a platform operator, I want approved retraining requests to auto-execute through a validated pipeline
so that approved retraining runs without manual intervention while meeting quality gates.

**Acceptance Scenarios**:

1. **Given** an approved retraining request, **When** `poll_and_execute()` runs, **Then** the request progresses through 6 stages: pending -> preparing -> training -> backtesting -> validating -> exporting -> completed.
2. **Given** validation thresholds (min_sharpe=0.5, max_drawdown=25%, min_win_rate=0.45, min_trades=10), **When** a retrained model fails validation, **Then** the request status is `failed` with a reason.
3. **Given** max_concurrent=1, **When** two requests are approved simultaneously, **Then** only one executes at a time.
4. **Given** environment variables `MENTAT_RETRAIN_MIN_SHARPE` etc, **When** the executor starts, **Then** validation thresholds are overridden accordingly.

### User Story 9 - Model Promotion (Priority: P1)

As a platform operator, I want champion/challenger model evaluation
so that only demonstrably better models get promoted to production.

**Acceptance Scenarios**:

1. **Given** A/B test results for champion and challenger, **When** `evaluate()` is called, **Then** a PromotionDecision (promote/keep/inconclusive) is returned with evidence.
2. **Given** `MENTAT_AUTO_PROMOTE=true`, **When** the challenger wins, **Then** promotion executes automatically.
3. **Given** a promoted model, **When** rollback is triggered, **Then** the previous champion is restored.

### User Story 10 - Snapshot Aggregation & Rolling Stats (Priority: P2)

As a platform operator, I want rolling-window statistics (7d/30d/90d) over performance snapshots
so that I can detect trends and significant metric changes.

**Acceptance Scenarios**:

1. **Given** snapshots spanning 90 days, **When** `compute_rolling_stats()` is called, **Then** mean, std, min, max, and trend are returned for each window.
2. **Given** two snapshots, **When** `diff()` is called, **Then** metric deltas are computed with significance flagged at 15% threshold.

---

## Requirements

### Functional Requirements

#### Data Model

- **FR-001**: System MUST define `ExecutionResult` with 17+ fields: trade_id, strategy_id, model_id, venue, side, price, size, fee, timestamp_ms, market_id, slippage_ticks, latency_ms, settled, settlement_price, realized_pnl, model_predicted_score, signal_ts_ms, leader_address, regime_label.
- **FR-002**: System MUST define `PredictionRecord` with 10 fields: prediction_id, trade_id, strategy_id, model_id, predicted_score, predicted_direction, actual_direction, actual_pnl, correct, created_at.
- **FR-003**: Both dataclasses MUST support `to_dict()` and `from_dict()` round-trip serialization.
- **FR-004**: All financial fields (price, size, fee, realized_pnl, slippage) MUST use `NUMERIC(18,9)` in PostgreSQL.

#### Database Layer

- **FR-010**: `ExecutionDB` MUST accept a `DatabaseBackend` (PostgreSQL) — no fallback, no SQLite.
- **FR-011**: `insert_execution()` MUST use UPSERT on `(trade_id, timestamp_ms)`.
- **FR-012**: `settle_execution()` MUST update settled, settlement_price, realized_pnl.
- **FR-013**: `get_execution_metrics()` MUST return n_trades, n_settled, total_pnl, win_rate, avg_latency_ms, avg_slippage_ticks, total_fees.
- **FR-014**: `insert_prediction()` / `settle_prediction()` / `get_prediction_accuracy()` MUST track per-model prediction correctness.
- **FR-015**: `insert_snapshot()` / `get_timeline()` MUST support performance timeline tracking.
- **FR-016**: `insert_attribution()` / `get_attribution()` / `list_attributions()` MUST support trade attribution persistence with leader_address filtering.
- **FR-017**: All DB operations MUST emit events via `_try_emit()` on trade ingest and settlement.

#### Attribution Engine

- **FR-020**: `compute_trade_attribution()` MUST decompose realized_pnl into exactly 5 factors: leader_alpha, timing_slippage, fee_drag, regime_mismatch, correlation_cost.
- **FR-021**: **Balance invariant**: sum of 5 factors MUST equal realized_pnl within 1e-6 tolerance.
- **FR-022**: fee_drag MUST always be <= 0 (fees are cost, never profit).
- **FR-023**: regime_mismatch MUST be 0 when regime_at_trade == regime_at_training.
- **FR-024**: correlation_cost is the residual that guarantees the balance invariant.
- **FR-025**: `compute_leader_attribution()` MUST aggregate per-trade attributions with alpha_pct, slippage_pct, fee_drag_pct percentages.
- **FR-026**: `compute_portfolio_attribution()` MUST aggregate leader-level attributions with n_leaders, n_trades, total breakdowns.
- **FR-027**: Attribution computation MUST increment the `ATTRIBUTION_COMPUTED` Prometheus counter.

#### On-Chain Fee Bridge

- **FR-030**: `enrich_trade_with_onchain_fee()` MUST match trades to blockchain data by transaction_hash.
- **FR-031**: Matched trades MUST have fee_source="on_chain"; unmatched MUST have fee_source="estimated".
- **FR-032**: USDC conversion MUST use 6-decimal scale (1e6).
- **FR-033**: Zero on-chain fees MUST NOT replace estimated fees.
- **FR-034**: Enrichment MUST NOT mutate the original trade dict (returns a copy).
- **FR-035**: `compute_fee_accuracy()` MUST compute mean_absolute_error and mean_relative_error between estimated and on-chain fees.

#### Drift Detection

- **FR-040**: `LivePerformanceDriftDetector` MUST check live/backtest ratio against critical (0.3) and warning (0.6) thresholds.
- **FR-041**: `LivePerformanceDriftDetector` MUST detect consecutive losses.
- **FR-042**: `PredictionAccuracyDriftDetector` MUST check accuracy against `min_prediction_accuracy` from MonitorConfig.
- **FR-043**: `run_execution_monitor_check()` MUST run all detectors, record alerts, and emit drift events.
- **FR-044**: Drift detection MUST NOT produce false positives on empty data.

#### Live vs Backtest Tracker

- **FR-050**: `compare_live_vs_backtest()` MUST compute performance_ratio as live_pnl / backtest_pnl.
- **FR-051**: Degradation severity thresholds: severe < 0.2, moderate < 0.5, mild < 0.8, none >= 0.8.
- **FR-052**: Zero backtest PnL MUST return performance_ratio = 1.0 (not division-by-zero).
- **FR-053**: `build_performance_snapshot()` MUST create and persist periodic snapshots.

#### Retraining Pipeline

- **FR-060**: `RetrainingRequest` MUST follow state machine: pending_approval -> approved -> completed/failed, OR pending_approval -> rejected.
- **FR-061**: `maybe_trigger_retraining()` MUST create `pending_approval` requests — NEVER auto-run training.
- **FR-062**: `maybe_trigger_retraining()` MUST deduplicate pending requests per model.
- **FR-063**: `RetrainExecutor` MUST enforce max_concurrent=1 for retraining runs.
- **FR-064**: Validation thresholds MUST be configurable via env vars: MENTAT_RETRAIN_MIN_SHARPE, MENTAT_RETRAIN_MAX_DRAWDOWN, MENTAT_RETRAIN_MIN_WIN_RATE, MENTAT_RETRAIN_MIN_TRADES.
- **FR-065**: `RetrainProgress` MUST track 6 stages: pending, preparing, training, backtesting, validating, exporting.
- **FR-066**: `poll_and_execute()` MUST be scheduler-friendly (idempotent, callable on interval).

#### Model Promotion

- **FR-070**: `ModelPromoter.evaluate()` MUST return PromotionDecision: promote, keep, or inconclusive.
- **FR-071**: Optional auto-promote via `MENTAT_AUTO_PROMOTE` env var.
- **FR-072**: Rollback MUST restore previous champion model.
- **FR-073**: Promotion decisions MUST be persisted to governance DB for audit.

#### Snapshot Aggregation

- **FR-080**: `SnapshotAggregator` MUST compute rolling stats for 7d, 30d, 90d windows.
- **FR-081**: `RollingStats` MUST include mean, std, min, max, trend.
- **FR-082**: `SnapshotDiff` MUST flag changes exceeding 15% significance threshold.

### API Endpoints

- **FR-090**: POST `/api/execution/trades` — ingest trade from Crank (field reconciliation).
- **FR-091**: PATCH `/api/execution/trades/{trade_id}/settle` — settle trade, auto-compute attribution.
- **FR-092**: GET `/api/execution/metrics/{model_id}` — aggregate metrics.
- **FR-093**: GET `/api/execution/timeline/{model_id}` — performance timeline.
- **FR-094**: GET `/api/execution/comparison/{model_id}` — live vs backtest.
- **FR-095**: POST `/api/execution/check-drift/{model_id}` — trigger drift check + optional retraining.
- **FR-096**: GET `/api/execution/attribution/portfolio` — portfolio-level attribution.
- **FR-097**: GET `/api/execution/attribution/leader/{address}` — per-leader attribution with optional `window_days` parameter.
- **FR-098**: GET `/api/execution/attribution/{trade_id}` — single trade attribution (compute on-demand if missing, cache result).

### Non-Functional Requirements

- **NFR-001**: All SQL MUST use `%s` parameterized placeholders (PostgreSQL native).
- **NFR-002**: TimescaleDB hypertables MUST be used for time-series tables (execution_results, trade_attributions, model_performance_snapshots, prediction_records).
- **NFR-003**: Execution events MUST be emitted to the EventBus for SSE consumption by Crank-Control.
- **NFR-004**: Prometheus metrics: `ATTRIBUTION_COMPUTED` counter.
- **NFR-005**: No mock/fallback values for financial fields — raise errors on missing data.

---

## Key Entities

- **ExecutionResult**: Canonical trade record ingested from Crank. 17+ fields covering trade identity, execution quality (latency, slippage), and settlement.
- **PredictionRecord**: Model's predicted vs actual outcome. Links to ExecutionResult via trade_id.
- **TradeAttribution**: 5-factor PnL decomposition for a single settled trade. Balance invariant guaranteed.
- **LeaderAttribution**: Per-leader aggregation of trade attributions with percentage breakdowns.
- **PortfolioAttribution**: Portfolio-level aggregation across all leaders.
- **LiveVsBacktestComparison**: Performance ratio with severity classification.
- **RetrainingRequest**: Human-gated request with state machine (pending_approval -> approved -> completed/rejected/failed).
- **RetrainProgress**: 6-stage progress tracker for active retraining runs.
- **PromotionDecision**: Champion vs challenger evaluation result.
- **RollingStats / SnapshotDiff**: Statistical aggregations over performance windows.

---

## Dependencies

- **Spec 001 (Leader Discovery)**: Discovery feeds leader_address into ExecutionResult; attribution uses leader_address for per-leader aggregation.
- **Spec 002 (API Layer)**: Execution routes live in `src/mentat/api/routes/execution.py`, included by the decomposed app.py.
- **Crank (cross-repo)**: ExecutionResult schema is the Crank -> Mentat contract. Field names and types MUST match.
- **DatabaseBackend protocol**: `src/mentat/db/backend.py` — all DB access goes through this.
- **EventBus**: `src/mentat/api/event_bus.py` — drift and settlement events emitted here.
- **MonitorConfig**: `src/mentat/polymarket/monitor.py` — drift thresholds sourced from here.
- **Prometheus**: `src/mentat/api/prometheus.py` — ATTRIBUTION_COMPUTED counter.
- **Research Attribution Bridge**: `src/mentat/research/attribution_bridge.py` — on-chain fee enrichment.

---

## Success Criteria

- **SC-001**: All 5-factor attribution decompositions pass balance invariant (sum == realized_pnl, tolerance < 1e-6).
- **SC-002**: No retraining request executes without explicit human approval.
- **SC-003**: Drift detection produces zero false positives on empty data.
- **SC-004**: Settlement endpoint auto-computes and persists attribution.
- **SC-005**: On-chain fee enrichment uses actual fees when available, estimated otherwise.
- **SC-006**: All ~180 execution-related tests pass.

---

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- `correlation_cost` is computed as a residual (realized_pnl - alpha - slippage - fees - regime) to guarantee the balance invariant algebraically.
- `_ExecMockBackend` in test_execution_db.py is the canonical mock backend pattern — shared across 4+ test files via import.
- The settle endpoint reconciles field names from Crank's naming convention to Mentat's (e.g., `settlement_price` mapping).
- `RetrainExecutor.poll_and_execute()` is wired into the scheduler as the `retrain_check` job.
- The `execution_check` scheduler job queries recent distinct model_ids with `GROUP BY model_id ORDER BY MAX(timestamp_ms)` to avoid invalid DISTINCT ordering in PostgreSQL.
