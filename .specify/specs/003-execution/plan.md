# Implementation Plan: Execution Module

**Branch**: `003-execution` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

The execution module is Mentat's closed-loop feedback system for live trading. It ingests trade executions from Crank, tracks per-model performance, detects drift via two detectors, manages human-approved retraining, decomposes PnL into 5 orthogonal factors, and evaluates model promotion decisions. The module is the primary consumer of Crank's execution data and the primary producer of model quality signals.

## Technical Context

**Language/Version**: Python 3.12+, FastAPI, PostgreSQL + TimescaleDB
**Primary Dependencies**:
- `DatabaseBackend` protocol (`mentat.db.backend`) — all persistence
- `EventBus` (`mentat.api.event_bus`) — event emission for SSE
- `MonitorConfig` (`mentat.polymarket.monitor`) — drift thresholds
- `Prometheus REGISTRY` (`mentat.api.prometheus`) — observability
- `attribution_bridge` (`mentat.research.attribution_bridge`) — on-chain fee enrichment

**Performance Goals**: Attribution computation < 1ms per trade. Drift detection batch-friendly (processes 50 models per scheduler tick).

## Architecture

### Module Structure

```
src/mentat/execution/
+-- schema.py              # ExecutionResult, PredictionRecord dataclasses
+-- db.py                  # ExecutionDB — CRUD, metrics, attribution persistence
+-- tracker.py             # LiveVsBacktestComparison, snapshot builder
+-- attribution.py         # 5-factor PnL decomposition + aggregation
+-- drift_detector.py      # LivePerformanceDriftDetector, PredictionAccuracyDriftDetector
+-- retraining.py          # RetrainingQueue — human-gated state machine
+-- retrain_executor.py    # RetrainExecutor — auto-execute approved requests
+-- promoter.py            # ModelPromoter — champion/challenger evaluation
+-- snapshot_aggregator.py # RollingStats, SnapshotDiff — window statistics

src/mentat/api/routes/
+-- execution.py           # 9 API endpoints (router)

src/mentat/research/
+-- attribution_bridge.py  # On-chain fee enrichment (USDC conversion)
```

### Data Flow

```
Crank (Rust)
  |
  | POST /api/execution/trades
  v
ExecutionDB.insert_execution()  -->  EventBus: EXECUTION_INGESTED
  |
  | PATCH /api/execution/trades/{id}/settle
  v
ExecutionDB.settle_execution()  -->  EventBus: EXECUTION_SETTLED
  |
  | (auto-triggered)
  v
compute_trade_attribution()     -->  ExecutionDB.insert_attribution()
  |                                  Prometheus: ATTRIBUTION_COMPUTED++
  v
Scheduler: execution_check (per model)
  |
  +-> LivePerformanceDriftDetector.check()
  +-> PredictionAccuracyDriftDetector.check()
  |
  v (if alerts)
maybe_trigger_retraining()  -->  RetrainingRequest(status=pending_approval)
  |
  | (human approves via API)
  v
Scheduler: retrain_check
  |
  v
RetrainExecutor.poll_and_execute()
  |
  +-> prepare -> train -> backtest -> validate -> export
  |
  v (if passes validation)
ModelPromoter.evaluate()  -->  PromotionDecision
```

### Key Design Decisions

1. **Balance invariant via residual**: `correlation_cost = realized_pnl - alpha - slippage - fees - regime_mismatch`. This algebraically guarantees the 5-factor sum equals realized_pnl. The residual absorbs measurement error and cross-leader correlation effects.

2. **Human-in-the-loop retraining**: `maybe_trigger_retraining()` NEVER auto-executes training. It creates `pending_approval` requests. This is a deliberate design choice per constitution section 4: "Capital preservation outranks feature velocity."

3. **On-demand attribution with caching**: GET `/api/execution/attribution/{trade_id}` computes attribution on first request, persists it, and returns cached on subsequent requests. This avoids pre-computing attribution for unsettled trades.

4. **UPSERT semantics**: `insert_execution()` uses INSERT ... ON CONFLICT to handle duplicate trade ingestion from Crank (idempotent).

5. **Scheduler-friendly polling**: Both `execution_check` and `retrain_check` are designed as idempotent polling functions that can be safely called on any interval without side effects if there's no work to do.

6. **MockBackend pattern**: Tests use `_ExecMockBackend` — a thread-safe in-memory dict-based implementation of DatabaseBackend. This avoids any SQLite or real PostgreSQL dependency in unit tests.

## Project Structure

```text
src/mentat/execution/
    schema.py                   ~100 lines  — dataclasses + serde
    db.py                       ~350 lines  — ExecutionDB CRUD
    tracker.py                  ~120 lines  — live vs backtest
    attribution.py              ~250 lines  — 5-factor decomposition
    drift_detector.py           ~180 lines  — 2 detectors + orchestrator
    retraining.py               ~200 lines  — queue + state machine
    retrain_executor.py         ~250 lines  — execution pipeline
    promoter.py                 ~180 lines  — promotion decisions
    snapshot_aggregator.py      ~200 lines  — rolling stats

src/mentat/api/routes/
    execution.py                ~300 lines  — 9 endpoints

src/mentat/research/
    attribution_bridge.py       ~150 lines  — on-chain fee enrichment

tests/
    test_execution_schema.py    ~90 lines   — serde roundtrip
    test_execution_db.py        ~440 lines  — CRUD + mock backend
    test_execution_tracker.py   ~120 lines  — comparison + snapshots
    test_execution_drift_detector.py  ~144 lines  — detector scenarios
    test_attribution.py         ~357 lines  — balance invariant + aggregation
    test_attribution_bridge.py  ~350 lines  — on-chain fee enrichment
    test_attribution_api.py     ~200 lines  — API endpoint tests
```

## Dependencies

- **Spec 001 (Leader Discovery)**: `leader_address` on ExecutionResult comes from discovery pipeline.
- **Spec 002 (API Layer)**: Routes live in decomposed router pattern.
- **Crank (cross-repo)**: ExecutionResult is the ingest contract. Changes require coordination.

## Testing

- **Unit tests**: ~180 tests across 7 test files
- **Mock pattern**: `_ExecMockBackend` (thread-safe, in-memory)
- **Key invariant tests**: Balance guarantee tested with 7+ trade configurations
- **Integration tests**: TestClient-based API tests with singleton injection

## Scheduler Integration

| Job ID | Interval | Function | Description |
|--------|----------|----------|-------------|
| `execution_check` | 300s (env: `MENTAT_SCHED_EXECUTION_CHECK_SECONDS`) | Queries recent models, runs drift detectors, triggers retraining | Per-model drift scan |
| `retrain_check` | 600s (env: `MENTAT_SCHED_RETRAIN_CHECK_SECONDS`) | `poll_and_execute()` | Executes approved retraining |

## Future Considerations

- The `correlation_cost` residual could be further decomposed into explicit cross-leader correlation and measurement error components.
- On-chain fee enrichment currently matches by `transaction_hash` only; could add fallback matching by `(market_id, timestamp, size)`.
- Snapshot aggregation windows (7d/30d/90d) are hardcoded; could be made configurable.
- Model promotion currently requires explicit API call or env-var auto-promote; could integrate with governance decision gate (Spec 002 Phase 3).
