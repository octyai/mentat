# Mentat Roadmap

This roadmap is the **Research Application** track of the hybrid ML/quant system. The other track (FeaturePipe, inference, StrategyContext) is implemented in [Crank](https://github.com/madmansn0w/crank). Full system spec: Crank's [docs/ML_QUANT_ROADMAP.md](https://github.com/madmansn0w/crank/blob/main/docs/ML_QUANT_ROADMAP.md).

---

## Completed phases (summary)

All items below are **done**. For the full checklist history see git log.

### Phase 1: Research Application

Data/schema (Parquet loader, snapshot schema), feature engineering pipeline, labeling & splits, training & validation, backtesting (PnL/Sharpe/Sortino/drawdown), ONNX export + feature config + short doc.

Reference docs: [DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md), [CRANK_REPLAY.md](docs/CRANK_REPLAY.md), [LABELING_AND_SPLITS.md](docs/LABELING_AND_SPLITS.md).

### Phase 1.5: Polish & Crank parity

Latency snapshots, validate-export script, slippage/equity/min-samples config, parity script, scaler export.

Reference doc: [PARITY_TESTING.md](docs/PARITY_TESTING.md).

### Future v1 & v2 / Backlog (all complete)

- **Data:** multi-symbol, incremental load, data manifest, compression options.
- **Features:** windowed/history, feature importance, pluggable modules, drift stats.
- **Training:** hyperparameter search, multiple model types, cross-validation, calibration.
- **Backtesting:** position sizing, multi-symbol, equity curve export, stress scenarios.
- **Export:** model versioning/registry, bundle artifact, ONNX validation, short doc extensions.
- **APIs:** backtest API, ML service API (CRUD, drift, metrics), health/version endpoint.
- **DX:** notebooks, CLI (`list-models`, `run-backtest-only`, `validate-bundle`, `bundle`), CI parity, structured logging.

### Phase 2 prep & support (Mentat-side, all complete)

Full ML service surface under `/api/ml` — list, get, upload, delete, contract, feature_stats, drift, backtest, health, discovery, pagination, upload limits, error contract, OpenAPI.

Reference docs: [API_CONTRACT.md](docs/API_CONTRACT.md), [PHASE2_READINESS.md](docs/PHASE2_READINESS.md), [CRANK_CONTROL_INTEGRATION.md](docs/CRANK_CONTROL_INTEGRATION.md), [CRANK_INTEGRATION.md](docs/CRANK_INTEGRATION.md).

Archived: [docs/prds/archive/FUTURE_OUTLOOK.md](docs/prds/archive/FUTURE_OUTLOOK.md) (backlog tracker, all items done).

---

## Phase 2: Crank integration (Crank repo)

These items are implemented in Crank, not in Mentat. Kept here for context.

- Crank — FeaturePipe: input `OrderBook` (+ optional history), output feature vector matching this repo's schema.
- Crank — Inference: load ONNX, run inference on feature vector, return score/class.
- Crank — StrategyContext and strategy trait extension for ML-aware strategies.
- Crank — Config (`[ml]` / `[inference]`), live path and backtest integration.
- Testing: parity between Mentat backtest and Crank backtest on same data and model.

---

## Phase 2: Strategy Inference & Bundles (this repo — complete, archived)

PRDs archived to `docs/prds/archive/phase2/`. Rollup: [PRDS-repo-rollup-260302.md](docs/prds/archive/phase2/PRDS-repo-rollup-260302.md).

### P0 — Artifact & bundle infrastructure

| PRD | Description |
|-----|-------------|
| [Artifact registry](docs/prds/archive/phase2/PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md) | Standardized bundle schema, index, writer helpers (base dependency) |
| [Regime analytics](docs/prds/archive/phase2/PRD-P0-PHASE-2-regime-analytics-bundles-260228.md) | Regime labels, episodes, transition matrices |
| [Ruin simulator](docs/prds/archive/phase2/PRD-P0-PHASE-2-ruin-simulator-bundles-260228.md) | Risk-of-ruin curves, scenario comparisons, sizing bands |
| [Convexity validation](docs/prds/archive/phase2/PRD-P0-PHASE-2-convexity-validation-bundles-260228.md) | Gamma proxy, skew, tail metrics, crisis alpha |
| [Feature importance](docs/prds/archive/phase2/PRD-P0-PHASE-2-feature-importance-bundles-260228.md) | Top-k features, stability, per-regime importance |
| [Vol transition forecast](docs/prds/archive/phase2/PRD-P0-PHASE-2-volatility-transition-forecast-bundles-260228.md) | Volatility transition model, calibration, predictions |
| [Cross-venue eval](docs/prds/archive/phase2/PRD-P0-PHASE-2-cross-venue-eval-bundles-260228.md) | Overlay economics, staleness sensitivity |

### P0 — Strategy inference (master)

| PRD | Description |
|-----|-------------|
| [Strategy inference](docs/prds/archive/phase2/PRD-P0-PHASE-2-strategy-inference-260302.md) | Infer decision rules from account trades: hypothesis engine, rule induction, backtesting, artifact builder |

### P1 — Probability modeling

| PRD | Description |
|-----|-------------|
| [Polymarket probability modeling](docs/prds/archive/phase2/PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md) | Fair probability models, edge estimation, leader classification, config recommendations |

---

## Phase 3: Compositional & Temporal Intelligence (this repo — complete, archived)

PRDs archived to `docs/prds/archive/phase3/`. Rollup: [PRDS-repo-rollup-260303.md](docs/prds/archive/phase3/PRDS-repo-rollup-260303.md).

### Phase 3a — P0 (complete)

| PRD | Description |
|-----|-------------|
| [Multi-leader portfolio](docs/prds/archive/phase3/PRD-P0-PHASE-3-multi-leader-portfolio-260303.md) | Correlation matrix, shrinkage covariance, portfolio optimization (SLSQP), equal-weight fallback, rebalance detection |
| [Live drift monitor](docs/prds/archive/phase3/PRD-P0-PHASE-3-live-drift-monitor-260303.md) | SQLite persistence, 4 drift detectors (edge decay, classification drift, quality drop, inactivity), alert system, API endpoints |

Phase 3a: 2 PRDs, 5 milestones, 25 tasks, 48 tests — all passing.

### Phase 3b — Strategy Artifact Consumption + Venue Adapters (complete)

| PRD | Description |
|-----|-------------|
| [Strategy artifact consumption](docs/prds/archive/phase3/PRD-P0-PHASE-3-strategy-artifact-consumption-260303.md) | Strategy versioning lifecycle, registry, feature mapping, dry-run validation, API endpoints |
| [Cross-platform venue adapters](docs/prds/archive/phase3/PRD-P1-PHASE-3-cross-platform-venue-adapters-260303.md) | VenueAdapter ABC, Polymarket refactor, Kalshi adapter, unified pipeline, venue API |

Phase 3b: 2 PRDs, 5 milestones, 28 tasks, 56 tests — all passing.

### Phase 3c — ML Meta-Models (complete)

| PRD | Description |
|-----|-------------|
| [ML meta-models for leader classification](docs/prds/archive/phase3/PRD-P2-PHASE-3-ml-meta-models-leader-classification-260303.md) | LightGBM leader classifier, training pipeline, ONNX export, inference integration |

Phase 3c: 1 PRD, 2 milestones, 13 tasks, 24 tests — all passing.

---

## Phase 4: Model A/B Testing, Deeper Kalshi Integration, Live Execution Feedback Loop (this repo — complete, archived)

PRDs archived to `docs/prds/archive/phase4/`. Rollup: [PRDS-repo-rollup-260303.md](docs/prds/archive/phase3/PRDS-repo-rollup-260303.md).

Phase 4: 3 PRDs, 6 milestones, 30 tasks, 219 tests — all passing.

### P0 — Model A/B Testing (complete)

| PRD | Description |
|-----|-------------|
| [Model A/B testing](docs/prds/archive/phase4/PRD-P0-PHASE-4-model-ab-testing-260303.md) | Statistical comparison engine (paired t-test, bootstrap CI, Cohen's d), A/B orchestrator, registry, API endpoints |

### P0 — Kalshi Integration (Mentat side, complete)

| PRD | Description |
|-----|-------------|
| [Kalshi integration](docs/prds/archive/phase4/PRD-P0-PHASE-4-kalshi-integration-260303.md) | Kalshi-specific loader, features, edge model (flat-fee), fair value, leader analysis, bundle pipeline, cross-venue comparison |

### P0 — Live Execution Feedback Loop (complete)

| PRD | Description |
|-----|-------------|
| [Live execution feedback loop](docs/prds/archive/phase4/PRD-P0-PHASE-4-live-execution-feedback-loop-260303.md) | Execution ingestion (SQLite), prediction tracking, live-vs-backtest comparison, drift detection, human-gated retraining triggers |

---

## Phase 5: Forecasting, Microstructure, Integration & Documentation (this repo — complete)

### Phase 5a — Crank Backend Integration (crank repo, CRITICAL PATH)

These items are implemented in Crank. Tracked here for dependency visibility.

- **M1:** MentatClient — shared HTTP client module (`src/mentat_client.rs`). Blocks all subsequent crank integration.
- **M2:** Portfolio weight consumption — poll `GET /api/polymarket/portfolio/current` for leader sizing.
- **M3:** Execution result posting — `POST /api/execution/trades` after fills. Unblocks live drift detection.
- **M4:** Kalshi WebSocket & order routing — connect to Kalshi API, consume edge bundles from Mentat.

Cross-repo PRDs: `crank/docs/prds/PRD-P0-PHASE-3-portfolio-weight-consumption-260303.md`, `crank/docs/prds/PRD-P0-PHASE-4-execution-result-posting-260303.md`, `crank/docs/prds/PRD-P0-PHASE-4-kalshi-websocket-and-routing-260303.md`.

### Phase 5b — Crank-Control Feature Completion (crank-control repo)

Tracked here for dependency visibility.

- **M5:** Update crank-control roadmap with Phase 4 completion entries.
- **M6:** Execution quality dashboard (`/execution-quality`). Depends on M3 execution data flowing.
- **M7:** Regime phase monitoring page (`/regimes`). Independent.
- **M8:** Reports & artifacts browser (`/artifacts`). Independent, foundational.
- **M9:** Drawdown & kill-switch on `/risk` page. Partially blocked on Crank risk API.

### Phase 5c — Forecasting & Simulation (this repo — complete)

PRDs under `docs/prds/`.

| PRD | Description | Status |
|-----|-------------|--------|
| [Vol regime forecasting API](docs/prds/archive/phase5/PRD-P1-PHASE-5-volatility-regime-forecasting-api-260303.md) | Production API wrapping Phase 2 vol transition models: predict, calibration, status, reload | **Complete** |

**M10 — Volatility Regime Forecasting API:**
- `src/mentat/forecasting/vol_transition_service.py` — model loading, caching, prediction serving
- 4 new API endpoints: `POST /api/forecasting/vol-transition/predict`, `GET /calibration`, `GET /status`, `POST /reload`
- 14 new tests (8 service + 6 API)

**M11 — API Documentation:**
- Document all undocumented endpoints in `docs/API_CONTRACT.md` (Polymarket, execution, A/B testing, strategies, venues, Kalshi, retraining, forecasting, microstructure)

**M12 — Market Microstructure Analysis:**
- `src/mentat/microstructure/kyle_lambda.py` — Kyle's lambda estimation from order flow
- `src/mentat/microstructure/slippage.py` — slippage prediction model calibration
- `src/mentat/microstructure/liquidity.py` — market depth analysis and liquidity scoring
- 3 new API endpoints: `POST /api/microstructure/kyle-lambda`, `/liquidity-score`, `/slippage-predict`
- 14 new tests (11 unit + 3 API)

### Phase 5d — Crank-Control Blocker Removal (this repo — complete)

PRDs archived to `docs/prds/archive/phase5/`. Rollup: [PRDS-repo-rollup-phase5c-260303.md](docs/prds/archive/phase5/PRDS-repo-rollup-phase5c-260303.md).

| PRD | Description | Status |
|-----|-------------|--------|
| [Inference Job API](docs/prds/archive/phase5/PRD-P0-PHASE-5-inference-job-api-260303.md) | M-PRD-041 — Job store + 4 endpoints for strategy inference (unblocks M13) | **Complete** |
| [Ruin Analysis API](docs/prds/archive/phase5/PRD-P0-PHASE-5-ruin-analysis-api-260303.md) | M-PRD-042 — Job store + 4 endpoints for ruin analysis + artifact file serving (unblocks M15) | **Complete** |
| [Microstructure Analysis](docs/prds/archive/phase5/PRD-P0-PHASE-5-microstructure-analysis-260303.md) | M-PRD-043 — PRD + 2 missing endpoints (completes M12 docs) | **Complete** |

Phase 5d: 3 PRDs, 3 milestones, 18 tasks, 38 new tests — all passing.

- **M13:** Strategy inference UI in crank-control — **unblocked** by inference job API.
- **M14:** Meta-controller & allocation UI. Blocked on Crank controller API.
- **M15:** Probability of ruin UI — **unblocked** by ruin analysis API.

---

## Dependency graph (Phase 5)

```
Phase 5a (Crank Backend — CRITICAL PATH)
  M1 MentatClient ──┬──→ M2 Portfolio Weights
                     └──→ M3 Execution Posting ──→ M4 Kalshi

Phase 5b (Crank-Control)
  M6 Execution Quality ──→ needs M3 data flowing
  M7 Regime Monitoring ──→ independent
  M8 Artifacts Browser ──→ independent (foundational)

Phase 5c (Mentat Research — this repo)
  M10 Vol Forecasting ──→ independent (in progress)
  M11 API Docs ──→ independent (in progress)
  M12 Microstructure ──→ independent; slippage calibration benefits from M3

Phase 5d (Future)
  M13-M15 ──→ blocked on various backend APIs
```

---

## Phase 6: Production Hardening, Automation Layer, Advanced Analytics (this repo — complete)

PRDs archived to `docs/prds/archive/phase6/`. Rollup: [PRDS-repo-rollup-phase6-260304.md](docs/prds/archive/phase6/PRDS-repo-rollup-phase6-260304.md).

Phase 6: 12 PRDs, 14 new source modules, 187 new tests — all passing.

### Track A — Production Hardening (P0)

| PRD | Description |
|-----|-------------|
| [Thread-safe job stores](docs/prds/archive/phase6/PRD-P0-PHASE-6-thread-safe-job-stores-260304.md) | M-PRD-044 — Generic `JobStore` with threading.Lock, atomic JSON persistence, capacity eviction |
| [Database hardening](docs/prds/archive/phase6/PRD-P0-PHASE-6-database-hardening-260304.md) | M-PRD-045 — WAL mode, ConnectionPool, graceful shutdown via lifespan |
| [Data retention](docs/prds/archive/phase6/PRD-P0-PHASE-6-data-retention-260304.md) | M-PRD-046 — RetentionManager with 7 configurable policies, purge endpoints |
| [Structured logging](docs/prds/archive/phase6/PRD-P0-PHASE-6-structured-logging-260304.md) | M-PRD-047 — CorrelationIdMiddleware, StructuredFormatter, context vars |

### Track B — Automation Layer (P0–P1)

| PRD | Description |
|-----|-------------|
| [Drift monitor scheduler](docs/prds/archive/phase6/PRD-P0-PHASE-6-drift-monitor-scheduler-260304.md) | M-PRD-048 — Background scheduler with 4 default jobs |
| [Auto-execute retraining](docs/prds/archive/phase6/PRD-P1-PHASE-6-auto-execute-retraining-260304.md) | M-PRD-049 — 6-stage retraining pipeline executor |
| [Model promotion](docs/prds/archive/phase6/PRD-P1-PHASE-6-model-promotion-260304.md) | M-PRD-050 — Promote/rollback with auto-promote toggle |
| [Snapshot aggregation](docs/prds/archive/phase6/PRD-P1-PHASE-6-snapshot-aggregation-260304.md) | M-PRD-051 — Rolling 7d/30d/90d stats, drift severity |

### Track C — Advanced Analytics (P1–P2)

| PRD | Description |
|-----|-------------|
| [Kelly criterion](docs/prds/archive/phase6/PRD-P1-PHASE-6-kelly-criterion-260304.md) | M-PRD-052 — Binary/general/trade-based Kelly, ruin-adjusted sizing |
| [Tail risk & CVaR](docs/prds/archive/phase6/PRD-P2-PHASE-6-tail-risk-cvar-260304.md) | M-PRD-053 — Historical/parametric CVaR, ES decomposition, EVT/GPD |
| [Strategy drift](docs/prds/archive/phase6/PRD-P2-PHASE-6-strategy-drift-260304.md) | M-PRD-054 — Sharpe CUSUM, IC decay, regime mismatch, composite score |
| [Execution algorithms](docs/prds/archive/phase6/PRD-P2-PHASE-6-execution-algorithms-260304.md) | M-PRD-055 — TWAP/VWAP/optimal split simulation and comparison |

---

## Phase 7: Real-Time Streaming, Model Governance, Cross-Repo Contracts (this repo — complete)

PRDs archived to `docs/prds/archive/phase7/`. Rollup: [PRDS-repo-rollup-phase7-260304.md](docs/prds/archive/phase7/PRDS-repo-rollup-phase7-260304.md).

Phase 7: 10 PRDs, 6 new source modules, 11 new API endpoints, 108 new tests — all passing.

### Track B — Real-Time Streaming & Event Architecture

| PRD | Description |
|-----|-------------|
| [In-process event bus](docs/prds/archive/phase7/PRD-P0-PHASE-7-event-bus-260304.md) | M-PRD-056 — EventType enum (15 types), ring buffer, subscriber management |
| [SSE streaming endpoint](docs/prds/archive/phase7/PRD-P0-PHASE-7-sse-endpoint-260304.md) | M-PRD-057 — Server-Sent Events with filtering, replay, keepalive |
| [Event instrumentation](docs/prds/archive/phase7/PRD-P1-PHASE-7-event-instrumentation-260304.md) | M-PRD-058 — Wire 7 modules to emit events via `_try_emit()` pattern |

### Track D — Model Governance & Audit

| PRD | Description |
|-----|-------------|
| [Governance database](docs/prds/archive/phase7/PRD-P0-PHASE-7-governance-db-260304.md) | M-PRD-059 — SQLite schema: audit_log, model_lineage, promotion_decisions, model_cards |
| [Governance service](docs/prds/archive/phase7/PRD-P0-PHASE-7-governance-service-260304.md) | M-PRD-060 — Audit, lineage chain/graph, model cards, promotion persistence |
| [Governance API](docs/prds/archive/phase7/PRD-P1-PHASE-7-governance-api-260304.md) | M-PRD-061 — 8 REST endpoints for audit, lineage, model cards, decisions |
| [Promoter persistence](docs/prds/archive/phase7/PRD-P1-PHASE-7-promoter-persistence-260304.md) | M-PRD-062 — Write-behind promotion decisions to governance DB |
| [Pipeline lineage](docs/prds/archive/phase7/PRD-P1-PHASE-7-pipeline-lineage-260304.md) | M-PRD-063 — Record lineage + model card at end of run_pipeline() |
| [Event bridge](docs/prds/archive/phase7/PRD-P2-PHASE-7-event-bridge-260304.md) | M-PRD-064 — Auto-log EventBus events to governance audit log |

### Track E — Cross-Repo Debt

| PRD | Description |
|-----|-------------|
| [Cross-repo PRD](docs/prds/archive/phase7/PRD-P2-PHASE-7-cross-repo-streaming-governance-260304.md) | M-PRD-065 — SSE + governance contracts for Crank/Crank-Control, 12 carried-forward items |

---

## Phase 8: End-to-End Integration — Crank Consumption & Crank-Control UI (this repo — complete)

PRDs archived to `docs/prds/archive/phase8/`. Rollup: [PRDS-repo-rollup-phase8-260304.md](docs/prds/archive/phase8/PRDS-repo-rollup-phase8-260304.md).

Phase 8: 9 PRDs across 6 tracks. Mentat-side: 1 new route, API contract docs, integration tests. Cross-repo: Crank SSE client, quantitative wiring, Crank-Control governance/operations/tools pages.

### Track F — Mentat Contract Hardening (P0)

| PRD | Description |
|-----|-------------|
| [API contract hardening](docs/prds/archive/phase8/PRD-P0-PHASE-8-api-contract-hardening-260304.md) | M-PRD-066 — Document Phase 7 endpoints, add POST /api/retraining/requests, integration tests |

### Track A — Crank SSE & Reactive Integration (P0)

| PRD | Description |
|-----|-------------|
| [SSE subscription module](docs/prds/archive/phase8/PRD-P0-PHASE-8-crank-sse-subscription-module-260304.md) | M-PRD-067 — SSE client in mentat_client.rs, reconnection, event parsing |
| [Promotion hot-swap & retraining proxy](docs/prds/archive/phase8/PRD-P0-PHASE-8-crank-promotion-hotswap-retraining-proxy-260304.md) | M-PRD-068 — ONNX hot-swap on promotion, drift→retraining proxy |

### Track B — Crank Quantitative Wiring (P0)

| PRD | Description |
|-----|-------------|
| [Quantitative API wiring](docs/prds/archive/phase8/PRD-P0-PHASE-8-crank-quantitative-api-wiring-260304.md) | M-PRD-069 — Kelly sizing, CVaR limits, optimal-split execution |

### Track C — Crank-Control Governance Pages (P1)

| PRD | Description |
|-----|-------------|
| [Governance UI pages](docs/prds/archive/phase8/PRD-P1-PHASE-8-crank-control-governance-pages-260304.md) | M-PRD-070 — Audit log, lineage DAG, model card browser |

### Track D — Crank-Control Operations Pages (P1)

| PRD | Description |
|-----|-------------|
| [Execution, retraining & promotion pages](docs/prds/archive/phase8/PRD-P1-PHASE-8-crank-control-execution-retraining-pages-260304.md) | M-PRD-071 — Execution metrics, retraining approve/reject, promotion history |
| [Strategy drift visualization](docs/prds/archive/phase8/PRD-P1-PHASE-8-crank-control-drift-visualization-260304.md) | M-PRD-072 — Sharpe decay, IC aging, regime mismatch, composite gauge |

### Track E — Crank-Control Quantitative Tools (P1)

| PRD | Description |
|-----|-------------|
| [Quantitative analysis tools](docs/prds/archive/phase8/PRD-P1-PHASE-8-crank-control-quantitative-tools-260304.md) | M-PRD-073 — Kelly calculator, tail risk analyzer, exec algo comparison |

### Track F — Crank-Control Real-Time Enhancement (P2)

| PRD | Description |
|-----|-------------|
| [SSE event stream UI](docs/prds/archive/phase8/PRD-P2-PHASE-8-sse-event-stream-ui-integration-260304.md) | M-PRD-074 — EventSource hook, toasts, auto-refresh, event log panel |

---

### Dependency graph (Phase 8)

```
Wave 1:  066 API Contract Hardening

Wave 2:  067 SSE Module               [depends on 066]
         069 Quant Wiring              [independent]

Wave 3:  070 Governance UI             [parallel]
         071 Operations UI             [parallel]
         072 Drift Viz                 [parallel]
         073 Quant Tools              [parallel]

Wave 4:  068 Hot-Swap + Retrain       [depends on 067]

Wave 5:  074 SSE UI                   [depends on 070-073]
```

---

## Phase 9: Production Readiness — Resilience, Loop Closure, Test Coverage (cross-repo — complete, archived)

PRDs archived to `docs/prds/archive/phase9/`. Crank-targeted PRDs archived with scope notes — re-audit against current Crank code if revisiting.

Rollup: [PRDS-repo-rollup-phase9-260304.md](docs/prds/archive/phase9/PRDS-repo-rollup-phase9-260304.md).

Phase 9: 12 PRDs across 7 tracks. Crank: 6 files modified (graceful shutdown, circuit breaker, heartbeat timeout, retry backoff, ONNX caching, classifier fallbacks). Crank-Control: 2 page rewrites + 10 new test files. Mentat: 0 code changes (stable API surface).

### Track A — Crank Resilience (P0)

| PRD | Description |
|-----|-------------|
| [Graceful shutdown](docs/prds/archive/phase9/PRD-P0-PHASE-9-graceful-shutdown-coordination-260304.md) | M-PRD-075 — Replace `mem::forget(shutdown_tx)` with proper ctrl-c handler, await JoinHandles, 5s timeout |
| [Poller circuit breaker](docs/prds/archive/phase9/PRD-P0-PHASE-9-promotion-poller-circuit-breaker-260304.md) | M-PRD-076 — Backoff + failure counter in promotion polling loop (5 failures → exponential backoff up to 5min) |
| [SSE heartbeat timeout](docs/prds/archive/phase9/PRD-P0-PHASE-9-sse-heartbeat-timeout-260304.md) | M-PRD-077 — Track last-event timestamp, `tokio::select!` timeout → reconnect after 90s silence |

### Track B — Crank Reliability (P0)

| PRD | Description |
|-----|-------------|
| [Client retry with backoff](docs/prds/archive/phase9/PRD-P0-PHASE-9-mentat-client-retry-backoff-260304.md) | M-PRD-078 — 3-attempt jittered exponential backoff, retry on 5xx/network, skip 4xx |
| [ONNX session caching](docs/prds/archive/phase9/PRD-P0-PHASE-9-onnx-session-caching-260304.md) | M-PRD-079 — Static `OnceLock<Mutex<HashMap>>` session cache, invalidate on hot-swap |

### Track C — Crank Loop Closure (P1)

| PRD | Description |
|-----|-------------|
| [Kelly/CVaR trading loop wiring](docs/prds/archive/phase9/PRD-P1-PHASE-9-kelly-cvar-trading-loop-wiring-260304.md) | M-PRD-080 — Wire `check_kelly_cap` and `check_tail_risk_gate` into execution path |

### Track D — Crank-Control Page Completion (P1)

| PRD | Description |
|-----|-------------|
| [Events page](docs/prds/archive/phase9/PRD-P1-PHASE-9-events-page-implementation-260304.md) | M-PRD-081 — Live SSE event log using `streamManager.ts`, connection status, event badges |
| [Exec-algos page](docs/prds/archive/phase9/PRD-P1-PHASE-9-exec-algos-page-implementation-260304.md) | M-PRD-082 — Interactive algorithm comparison UI with ranking and slice breakdown |

### Track E — Crank-Control Test Coverage (P1)

| PRD | Description |
|-----|-------------|
| [Page test coverage sprint](docs/prds/archive/phase9/PRD-P1-PHASE-9-page-test-coverage-sprint-260304.md) | M-PRD-083 — 10 new Vitest render test files for untested pages |

### Track F — Crank Cleanup (P2)

| PRD | Description |
|-----|-------------|
| [HMM/Bayesian fallbacks](docs/prds/archive/phase9/PRD-P2-PHASE-9-hmm-bayesian-classifier-fallbacks-260304.md) | M-PRD-084 — Replace `unimplemented!()` panics with graceful defaults returning empty classification |
| [Feature flag cleanup](docs/prds/archive/phase9/PRD-P2-PHASE-9-feature-flag-cleanup-260304.md) | M-PRD-085 — Remove unused `integration-heavy = []` from Cargo.toml |

### Track G — Crank-Control Cleanup (P2)

| PRD | Description |
|-----|-------------|
| [Auth header TODO](docs/prds/archive/phase9/PRD-P2-PHASE-9-auth-header-todo-260304.md) | M-PRD-086 — Replace TODO in `copytradeProxy.ts` with documented placeholder |

### Dependency graph (Phase 9)

```
Wave 1 (P0 — all independent, parallel):
  075 Graceful Shutdown
  076 Poller Circuit Breaker
  077 SSE Heartbeat Timeout
  078 Client Retry Backoff
  079 ONNX Session Caching

Wave 2 (P1 — after Wave 1):
  080 Kelly/CVaR Wiring        [depends on 078 + 079]
  081 Events Page               [independent]
  082 Exec-Algos Page            [independent]

Wave 3 (P1/P2 — after Wave 2):
  083 Test Coverage Sprint      [after 081 + 082]
  084 HMM/Bayesian Fallbacks   [independent]
  085 Feature Flag Cleanup     [independent]
  086 Auth Header TODO          [independent]
```

---

## Phase 10: Hardening, Observability, Test Depth (cross-repo — complete, archived)

PRDs archived to `docs/prds/archive/phase10/`. Crank-targeted PRDs archived with scope notes — re-audit against current Crank code if revisiting.

Rollup: [PRDS-repo-rollup-phase10-260304.md](docs/prds/archive/phase10/PRDS-repo-rollup-phase10-260304.md).

Phase 10: 10 PRDs across 5 tracks. Focus: correctness hazards, test depth, and operational readiness — the work that differentiates "works in dev" from "safe in prod."

### Track A — Crank Safety Fixes (P0)

| PRD | Description |
|-----|-------------|
| [Critical safety fixes](docs/prds/archive/phase10/PRD-P0-PHASE-10-critical-safety-fixes-260304.md) | M-PRD-087 — SSE `.expect()` → `Result`, unsafe static counter → `AtomicU32`, `unreachable!()` → `Err` |
| [Config validation](docs/prds/archive/phase10/PRD-P0-PHASE-10-config-validation-260304.md) | M-PRD-088 — `AppConfig::validate()` with bounds checks on 10+ numeric fields |
| [Float sanitization](docs/prds/archive/phase10/PRD-P0-PHASE-10-float-sanitization-260304.md) | M-PRD-089 — `is_finite()` guards on all Mentat API response values before trading math |

### Track B — Crank Configurability (P1)

| PRD | Description |
|-----|-------------|
| [Configurable retry & circuit breaker](docs/prds/archive/phase10/PRD-P1-PHASE-10-configurable-retry-circuit-breaker-260304.md) | M-PRD-090 — Move hardcoded constants into `MlConfig` (retry max, backoff, CB thresholds) |
| [Randomized jitter](docs/prds/archive/phase10/PRD-P1-PHASE-10-randomized-jitter-260304.md) | M-PRD-091 — Replace deterministic jitter with `rand::thread_rng()` to prevent thundering herd |

### Track C — Crank Test Depth (P1)

| PRD | Description |
|-----|-------------|
| [Resilience integration tests](docs/prds/archive/phase10/PRD-P1-PHASE-10-resilience-integration-tests-260304.md) | M-PRD-092 — Tests for retry, circuit breaker, SSE reconnect, ONNX cache, config validation |

### Track D — Crank-Control Test Coverage (P1)

| PRD | Description |
|-----|-------------|
| [Page test coverage Phase 2](docs/prds/archive/phase10/PRD-P1-PHASE-10-page-test-coverage-phase2-260304.md) | M-PRD-093 — 20+ new Vitest render tests for remaining untested pages |
| [Hook test coverage](docs/prds/archive/phase10/PRD-P1-PHASE-10-hook-test-coverage-260304.md) | M-PRD-094 — Tests for 8 untested hooks (governance, config, security, quant) |

### Track E — Mentat Operational Readiness (P1)

| PRD | Description |
|-----|-------------|
| [Governance integration tests](docs/prds/archive/phase10/PRD-P1-PHASE-10-governance-integration-tests-260304.md) | M-PRD-095 — 4 integration tests: promotion→audit, lineage, model cards, event bridge |
| [Dockerfile + health check hardening](docs/prds/archive/phase10/PRD-P1-PHASE-10-dockerfile-health-check-hardening-260304.md) | M-PRD-096 — Multi-stage Dockerfile; enhanced `/health` with DB + models + ONNX checks |

### Dependency graph (Phase 10)

```
Wave 1 (P0 — all independent, parallel):
  087 Critical Safety Fixes
  088 Config Validation
  089 Float Sanitization

Wave 2 (P1 — after Wave 1):
  090 Configurable Retry/CB       [depends on 087]
  091 Randomized Jitter           [depends on 087]
  092 Resilience Integration Tests [depends on 087 + 088 + 089]

Wave 3 (P1 — independent of Crank waves):
  093 CC Page Tests Phase 2       [independent]
  094 CC Hook Tests               [independent]
  095 Mentat Governance Tests     [independent]
  096 Mentat Dockerfile + Health  [independent]
```

---

## Phase 11: Error Handling Hardening, Type Safety, CI/CD (cross-repo — complete, archived)

PRDs archived to `docs/prds/archive/phase11/`. Crank-targeted PRDs archived with scope notes — re-audit against current Crank code if revisiting.

Rollup: [PRDS-repo-rollup-phase11-260304.md](docs/prds/archive/phase11/PRDS-repo-rollup-phase11-260304.md).

Phase 11: 10 PRDs across 5 tracks. Focus: systematic error-handling improvement in Crank's critical paths, type safety in Mentat, CI/CD + test coverage in Crank-Control.

### Track A — Crank Error Handling: Critical Path (P0)

| PRD | Description |
|-----|-------------|
| [Copytrade lock safety](docs/prds/archive/phase11/PRD-P0-PHASE-11-copytrade-lock-safety-260304.md) | M-PRD-097 — Replace `.expect("lock poisoned")` calls with graceful error propagation |
| [Message bus panic elimination](docs/prds/archive/phase11/PRD-P0-PHASE-11-message-bus-panic-elimination-260304.md) | M-PRD-098 — Replace `panic!()` in message_bus.rs with `Result::Err` or logged fallback |
| [Order book panic elimination](docs/prds/archive/phase11/PRD-P0-PHASE-11-order-book-panic-elimination-260304.md) | M-PRD-099 — Replace `panic!()` in order_book.rs + audit remaining panics across codebase |

### Track B — Crank Error Handling: Config & Parsing (P0)

| PRD | Description |
|-----|-------------|
| [Config unwrap elimination](docs/prds/archive/phase11/PRD-P0-PHASE-11-config-unwrap-elimination-260304.md) | M-PRD-100 — Replace `.unwrap()` in config.rs with `?` operator + `anyhow::Context` |
| [Top-20 unwrap hotspots](docs/prds/archive/phase11/PRD-P0-PHASE-11-top-20-unwrap-hotspots-260304.md) | M-PRD-101 — Systematic `.unwrap()` → `?` / `.unwrap_or_default()` for highest-risk sites |

### Track C — Crank Error Handling: Expect Audit (P1)

| PRD | Description |
|-----|-------------|
| [Expect-to-Result migration](docs/prds/archive/phase11/PRD-P1-PHASE-11-expect-to-result-migration-260304.md) | M-PRD-102 — Convert hot-path `.expect()` to `Result`; leave `.expect()` in startup code |

### Track D — Mentat Type Safety (P1)

| PRD | Description |
|-----|-------------|
| [Mypy type checking](docs/prds/archive/phase11/PRD-P1-PHASE-11-mypy-type-checking-260304.md) | M-PRD-103 — Strict mypy config, type annotations for `src/mentat/api/`, CI-ready invocation |
| [Dead code cleanup](docs/prds/archive/phase11/PRD-P1-PHASE-11-dead-code-cleanup-260304.md) | M-PRD-104 — Remove empty `src/loaders/`, clean Dockerfile dev deps from prod stage |

### Track E — Crank-Control CI/CD & Test Gaps (P1)

| PRD | Description |
|-----|-------------|
| [Remaining test coverage](docs/prds/archive/phase11/PRD-P1-PHASE-11-remaining-test-coverage-260304.md) | M-PRD-105 — Tests for 4 untested hooks + 1 untested page |
| [GitHub Actions CI pipeline](docs/prds/archive/phase11/PRD-P1-PHASE-11-github-actions-ci-pipeline-260304.md) | M-PRD-106 — `.github/workflows/ci.yml`: lint, type-check, test, build |

### Dependency graph (Phase 11)

```
Wave 1 (P0 — all independent, parallel):
  097 Copytrade Lock Safety
  098 Message Bus Panic Elim
  099 Order Book Panic Elim
  100 Config Unwrap Elimination

Wave 2 (P0-P1 — after Wave 1):
  101 Top-20 Unwrap Hotspots    [after 100]
  102 Expect-to-Result Migration [after 097]

Wave 3 (P1 — independent of Crank waves):
  103 Mentat Mypy               [independent]
  104 Mentat Dead Code Cleanup  [independent]
  105 CC Remaining Test Coverage [independent]
  106 CC GitHub Actions CI       [independent]
```

---

## Phase 12: Observability, Deployment, ML Research, Backtesting, Features (cross-repo — complete, archived)

PRDs archived to `docs/prds/archive/phase12/`. All PRDM1s Complete. Code confirmed with 1113+ tests passing.

Rollup: [PRDS-repo-rollup-phase12-260304.md](docs/prds/archive/phase12/PRDS-repo-rollup-phase12-260304.md).

Phase 12: 14 PRDs across 5 tracks. 1113 tests passing. Observability (Prometheus + alerting), deployment infrastructure (K8s manifests, Helm chart, DB migrations), ML research (ensembles, temporal attention, online learning), advanced backtesting (walk-forward, regime-aware sizing, portfolio), and feature engineering (store, streaming, serving API).

| PRD | Track | Priority | Status |
|-----|-------|----------|--------|
| M-PRD-107 Prometheus Metrics | A — Observability | P0 | Complete |
| M-PRD-108 Alerting Pipeline | A — Observability | P0 | Complete |
| M-PRD-109 K8s Manifests | B — Deployment | P0 | Complete |
| M-PRD-110 Helm Chart | B — Deployment | P0 | Complete |
| M-PRD-111 DB Migration Framework | B — Deployment | P1 | Complete |
| M-PRD-112 Ensemble Methods | C — ML Research | P1 | Complete |
| M-PRD-113 Temporal Attention | C — ML Research | P1 | Complete |
| M-PRD-114 Online Learning | C — ML Research | P2 | Complete |
| M-PRD-115 Walk-Forward | D — Backtesting | P0 | Complete |
| M-PRD-116 Regime-Aware Sizing | D — Backtesting | P1 | Complete |
| M-PRD-117 Portfolio Backtesting | D — Backtesting | P1 | Complete |
| M-PRD-118 Feature Store | E — Features | P0 | Complete |
| M-PRD-119 Streaming Computation | E — Features | P1 | Complete |
| M-PRD-120 Feature Serving API | E — Features | P1 | Complete |

### Track A — Observability (P0)

| PRD | Description |
|-----|-------------|
| [Prometheus Metrics](docs/prds/archive/phase12/) | M-PRD-107 — Instrument API endpoints, ML pipelines, drift detectors, and governance with Prometheus counters, histograms, gauges |
| [Alerting Pipeline](docs/prds/archive/phase12/) | M-PRD-108 — Alert rules for latency, error rate, drift severity, model staleness; notification channel integration |

### Track B — Deployment (P0-P1)

| PRD | Description |
|-----|-------------|
| [K8s Manifests](docs/prds/archive/phase12/) | M-PRD-109 — Raw Kubernetes manifests (Deployment, Service, ConfigMap, Secret, PVC) under `deploy/k8s/` |
| [Helm Chart](docs/prds/archive/phase12/) | M-PRD-110 — Full Helm chart at `deploy/helm/mentat/`: Deployment, Service, ConfigMap, Secret, PVC, HPA, PDB, ServiceMonitor, test pod |
| [DB Migration Framework](docs/prds/archive/phase12/) | M-PRD-111 — Versioned schema migrations for SQLite databases (monitor, retraining, governance) with up/down support |

### Track C — ML Research (P1-P2)

| PRD | Description |
|-----|-------------|
| [Ensemble Methods](docs/prds/archive/phase12/) | M-PRD-112 — Stacking, blending, weighted ensemble of classifiers with cross-validated meta-learner |
| [Temporal Attention](docs/prds/archive/phase12/) | M-PRD-113 — Attention-based sequence model for time-series features with positional encoding and ONNX export |
| [Online Learning](docs/prds/archive/phase12/) | M-PRD-114 — Incremental model updates from streaming execution feedback without full retraining |

### Track D — Backtesting (P0-P1)

| PRD | Description |
|-----|-------------|
| [Walk-Forward](docs/prds/archive/phase12/) | M-PRD-115 — Rolling train/test windows with anchored and expanding variants, OOS performance aggregation |
| [Regime-Aware Sizing](docs/prds/archive/phase12/) | M-PRD-116 — Position sizing adapting to detected volatility regime (calm/transition/crisis) |
| [Portfolio Backtesting](docs/prds/archive/phase12/) | M-PRD-117 — Multi-asset backtesting with correlation-aware allocation, rebalance triggers, portfolio metrics |

### Track E — Features (P0-P1)

| PRD | Description |
|-----|-------------|
| [Feature Store](docs/prds/archive/phase12/) | M-PRD-118 — Offline feature registry with versioned schemas, point-in-time-correct joins, feature lineage |
| [Streaming Computation](docs/prds/archive/phase12/) | M-PRD-119 — Real-time feature computation from event streams with windowed aggregations |
| [Feature Serving API](docs/prds/archive/phase12/) | M-PRD-120 — Low-latency feature retrieval API with caching, batch support, freshness guarantees |

### Dependency graph (Phase 12)

```
Wave 1 (P0 — all independent, parallel):
  107 Prometheus Metrics
  109 K8s Manifests
  115 Walk-Forward
  118 Feature Store

Wave 2 (P0-P1 — after Wave 1):
  108 Alerting Pipeline           [depends on 107]
  110 Helm Chart                  [depends on 109]
  111 DB Migration Framework      [independent]
  112 Ensemble Methods            [independent]

Wave 3 (P1 — after Wave 2):
  113 Temporal Attention          [depends on 112]
  116 Regime-Aware Sizing         [depends on 115]
  117 Portfolio Backtesting       [depends on 115]
  119 Streaming Computation       [depends on 118]

Wave 4 (P1-P2 — after Wave 3):
  114 Online Learning             [depends on 113]
  120 Feature Serving API         [depends on 118 + 119]
```

---

## Phase 13 — Cross-Repo Completion (current)

Consolidates incomplete cross-repo items discovered during Phase 7-8 audit.

- PRD: [`docs/prds/PRD-P0-PHASE-13-cross-repo-completion-260315.md`](docs/prds/PRD-P0-PHASE-13-cross-repo-completion-260315.md) (M-PRD-121)

| Track | Scope | Owner | Priority |
|-------|-------|-------|----------|
| A | Crank governance API consumption | Crank | P1-P2 (decision gate) |
| B | Crank promotion hot-swap hardening | Crank | P0 (B1), P1 (B2-B3) |
| C | Crank optimal-split execution wiring | Crank | P1 (decision gate) |
| D | CC SSE event-driven UI wiring | CC | P1 (D1), P2 (D2-D4) |

**Note:** All tracks target Crank or Crank-Control. No Mentat code changes required —
APIs already implemented in Phases 6-7.

---

## Phase 14: Copy Trading Intelligence — Attribution, Reputation, Multi-Venue (this repo — complete)

PRDs in `docs/prds/`. Rollup: [PRDS-repo-rollup-phase14-260315.md](docs/prds/PRDS-repo-rollup-phase14-260315.md).

Phase 14: 3 PRDs, 3 milestones, 42 tasks, 178 tests — all passing.

### Track A — Execution Quality Attribution (P0)

| PRD | Description |
|-----|-------------|
| [Execution quality attribution](docs/prds/PRD-P0-PHASE-14-execution-quality-attribution-260315.md) | M-PRD-122 — Decompose settled PnL into 5 factors: leader alpha, timing slippage, fee drag, regime mismatch, correlation cost. SQLite persistence, 3 API endpoints |

### Track B — Leader Reputation & Decay Model (P0)

| PRD | Description |
|-----|-------------|
| [Leader reputation & decay](docs/prds/PRD-P0-PHASE-14-leader-reputation-decay-model-260315.md) | M-PRD-123 — EWMA reputation score with regime-conditional decay (calm/transition/crisis), trend classification, observation blending with attribution data, portfolio optimizer integration, 3 API endpoints |

### Track C — Additional Venue Adapters (P1)

| PRD | Description |
|-----|-------------|
| [Additional venue adapters](docs/prds/PRD-P1-PHASE-14-additional-venue-adapters-260315.md) | M-PRD-124 — Manifold Markets adapter, Metaculus adapter, VenueAdapter capability flags, adapter scaffolding documentation |

### Dependency graph (Phase 14)

```
Wave 1 (P0 — parallel):
  122 Execution Quality Attribution       ✓ COMPLETE
  124 Additional Venue Adapters           ✓ COMPLETE

Wave 2 (P0 — after Wave 1):
  123 Leader Reputation & Decay           ✓ COMPLETE
```

### Deferred to Phase 15

| Feature | Description | Depends on |
|---------|-------------|------------|
| Cross-venue portfolio construction | Extend portfolio.py optimization across all registered venues | M-PRD-124 ✓ |
| Live leader discovery / wallet monitoring | Automated on-chain scanning for new high-quality leaders | M-PRD-123 ✓ |
| Real-time rebalancing loop | Streaming engine reacting to Dragonfly events | M-PRD-122 ✓, M-PRD-123 ✓ |

All Phase 15 prerequisites are now satisfied.

---

## Phase 15: Copy Trading Intelligence — Cross-Venue Portfolio, Discovery, Rebalancing (this repo — complete)

PRDs in `docs/prds/`. Rollup: [PRDS-repo-rollup-phase15-260315.md](docs/prds/PRDS-repo-rollup-phase15-260315.md).

Phase 15: 3 PRDs, 3 milestones, 33 tasks, 43 tests — all passing.

### Track A — Cross-Venue Portfolio Construction (P0)

| PRD | Description |
|-----|-------------|
| [Cross-venue portfolio](docs/prds/PRD-P0-PHASE-15-cross-venue-portfolio-260315.md) | M-PRD-125 — SLSQP optimization across all registered venues with fee-adjusted edges, Ledoit-Wolf shrinkage covariance, venue exposure constraints (max 60%), intra/cross-venue correlation modeling, 2 API endpoints |

### Track B — Leader Discovery Pipeline (P0)

| PRD | Description |
|-----|-------------|
| [Leader discovery pipeline](docs/prds/PRD-P0-PHASE-15-leader-discovery-pipeline-260315.md) | M-PRD-126 — Automated crawler integration with scheduler, multi-venue aggregation, quality filtering, LEADER_DISCOVERED event emission, auto-reputation initialization for qualifying candidates, 3 API endpoints |

### Track C — Rebalancing Reactor (P1)

| PRD | Description |
|-----|-------------|
| [Rebalancing reactor](docs/prds/PRD-P1-PHASE-15-rebalancing-reactor-260315.md) | M-PRD-127 — Event-driven reactor subscribing to 5 event types (regime change, drift alert, leader discovered, trade settled, wallet intel), cooldown enforcement, SQLite audit trail, trigger priority, 3 API endpoints, 2 new event types |

### Dependency graph (Phase 15)

```
Wave 1 (P0 — parallel):
  125 Cross-Venue Portfolio Construction   ✓ COMPLETE
  126 Leader Discovery Pipeline            ✓ COMPLETE

Wave 2 (P1 — after Wave 1):
  127 Rebalancing Reactor                  ✓ COMPLETE
```

### New source modules

- `src/mentat/polymarket/cross_venue_portfolio.py` — VenueLeaderEntry, CrossVenueConstraints, build_cross_venue_cache, filter/optimize functions
- `src/mentat/polymarket/discovery.py` — DiscoveryPipeline, DiscoveryStatus, DiscoveryCandidate
- `src/mentat/polymarket/rebalancing.py` — RebalancingReactor, RebalanceConfig, RebalanceRecord

### New API endpoints (8 total)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/portfolio/cross-venue/optimize` | Optimize cross-venue portfolio allocation |
| GET | `/api/portfolio/cross-venue/current` | Get current cross-venue allocation |
| GET | `/api/discovery/status` | Discovery pipeline status |
| GET | `/api/discovery/candidates` | List discovered candidates |
| POST | `/api/discovery/scan` | Trigger manual discovery scan |
| GET | `/api/rebalancing/status` | Reactor status |
| GET | `/api/rebalancing/history` | Rebalance decision audit trail |
| POST | `/api/rebalancing/configure` | Update reactor config |

---

## Phase 16: Copy-Trading Backtester, Lifecycle Wiring, Portfolio Tracking (this repo — complete)

PRDs in `docs/prds/`. Rollup: [PRDS-repo-rollup-phase16-260315.md](docs/prds/PRDS-repo-rollup-phase16-260315.md).

Phase 16: 3 PRDs, 3 milestones, 35 tests — all passing.

### Track A — Lifecycle Wiring (P0)

| PRD | Description |
|-----|-------------|
| [Lifecycle wiring](docs/prds/PRD-P0-PHASE-16-lifecycle-wiring-260315.md) | M-PRD-128 — Auto-start scheduler (with discovery scan job) and rebalancing reactor on app startup via lifespan.py. Configurable via `MENTAT_AUTO_SCHEDULER` and `MENTAT_AUTO_REACTOR` env vars. Reactor start/stop API endpoints. |

### Track B — Copy-Trading Portfolio Backtester (P0)

| PRD | Description |
|-----|-------------|
| [Copy-trading backtester](docs/prds/PRD-P0-PHASE-16-copy-trading-backtester-260315.md) | M-PRD-129 — Replay historical leader trade streams through the full copy-trading pipeline (discovery filter → portfolio optimizer → rebalancing). 3 allocation methods, fee-adjusted returns, 5-factor per-leader attribution, equity curve with Sharpe/Sortino/Calmar/drawdown metrics. |

### Track C — Portfolio Performance Tracker (P1)

| PRD | Description |
|-----|-------------|
| [Portfolio performance tracker](docs/prds/PRD-P1-PHASE-16-portfolio-performance-tracker-260315.md) | M-PRD-130 — Historical portfolio state persistence with SQLite. Records snapshots on each optimize/rebalance, computes weight stability and aggregated metrics. 2 API endpoints for history and performance. |

### Dependency graph (Phase 16)

```
Wave 1 (P0 — parallel):
  128 Lifecycle Wiring                     ✓ COMPLETE
  129 Copy-Trading Portfolio Backtester    ✓ COMPLETE

Wave 2 (P1 — after Wave 1):
  130 Portfolio Performance Tracker        ✓ COMPLETE
```

### New source modules

- `src/mentat/backtest/copy_trading.py` — LeaderTradeStream, CopyTradingBacktestConfig, run_copy_trading_backtest
- `src/mentat/polymarket/portfolio_tracker.py` — PortfolioTracker, PortfolioSnapshot, PortfolioPerformance

### New API endpoints (5 total)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/backtest/copy-trading` | Run copy-trading portfolio backtest |
| POST | `/api/rebalancing/start` | Start reactor background thread |
| POST | `/api/rebalancing/stop` | Stop reactor background thread |
| GET | `/api/portfolio/history` | Historical portfolio snapshots |
| GET | `/api/portfolio/performance` | Aggregated portfolio metrics |

---

## Phase 17: Research Data Integration (this repo — complete)

Fork and integration of [Jon-Becker/prediction-market-analysis](https://github.com/Jon-Becker/prediction-market-analysis) (MIT, 2.2k stars) as `mentat.research` module. Fills mentat's primary gap: no bulk data collection capability.

Phase 17: 1 PRD, 7 phases, 221 tests — all passing.

PRD: [PRD-P0-PHASE-17-research-data-integration-260316.md](docs/prds/PRD-P0-PHASE-17-research-data-integration-260316.md)

### P0 — Foundation, Indexers, Analysis, Adapters, Integration Wiring

| Component | Description |
|-----------|-------------|
| Module scaffold | `src/mentat/research/` with common/, indexers/, analysis/, adapters/ |
| `NormalizedMarket` | New venue-agnostic market type in `venues/types.py` |
| Common ABCs | Analysis ABC, Indexer ABC, ParquetStorage, ChartConfig, HTTP retry |
| Kalshi indexers | Research client (full enumeration, pagination, auth, rate limiting), trades + markets indexers |
| Polymarket indexers | Research client (Gamma + Data API), trades (blockchain via Web3), markets indexer |
| Blockchain decoding | PolygonClient, OrderFilled event decoder, BlockchainTrade model |
| 22 analyses | AnalysisRegistry with auto-discovery — 15 Kalshi, 3 Polymarket, 1 cross-venue animated, 3 original |
| Adapter layer | `adapters/normalize.py` — PMA models -> NormalizedTrade/NormalizedMarket (59 tests) |
| API endpoints | GET/POST `/api/research/analyses/*`, `/api/research/indexers/*` |
| Event bus | 4 new event types: `research.{indexer,analysis}.{completed,failed}` |
| Scheduler | `research_backfill` job (disabled by default, `MENTAT_RESEARCH_BACKFILL_ENABLED=1`) |
| Prometheus | 4 metrics: analysis/indexer duration histograms + execution counters |
| Governance | 4 new event-to-audit-log mappings in event bridge |
| Feature bridge | 20+ feature specs with extractor DSL, auto-publish from analysis API, lineage tracking |
| Calibration bridge | CalibrationCurve from win_rate_by_price, IDW-blended probability adjustment, per-venue cache |
| Calibration API | GET `/api/research/calibration/{venue}`, GET `/api/research/features`, POST `/api/research/features/register` |
| Attribution bridge | On-chain fee enrichment: uint256→USDC, tx hash matching, `compute_fee_accuracy()` |
| Fee accuracy API | GET `/api/research/fee-accuracy` — estimated vs on-chain fee comparison metrics |
| Block resolver | `BlockTimestampResolver`: 2-level cache (LRU + JSON disk), lazy web3, deduplicating bulk resolution |
| FPMM indexer | `FPMMTradesIndexer`: FPMMBuy/FPMMSell event decoder, cursor-based backfill, parquet output |
| FPMM normalization | `normalize_fpmm_trade()`: legacy AMM trades → NormalizedTrade with `legacy_fpmm` flag |
| Storage read | `ParquetStorage.read()`: generic subdirectory parquet concatenation |
| Optional deps | `research`, `research-blockchain`, `research-viz`, `research-all` groups in pyproject.toml |
| Tests | 221 tests: 59 adapter + 31 analysis + 25 integration + 45 feature/calibration bridge + 29 attribution bridge + 32 blocks/FPMM (all passing) |

---

## Phase 18: Research-to-Trading Integration (complete)

Closes the data loop: research module's empirical calibration flows into fair value estimation, and venue-level research features (Brier score, mispricing, maker-taker dynamics) modulate leader quality scoring. Documented 8 missing research API endpoints.

Phase 18: 1 PRD, 5 phases complete (A, B, C, D, bug fix). 51 new tests.

PRD: [PRD-P0-PHASE-18-research-trading-integration-260316.md](docs/prds/PRD-P0-PHASE-18-research-trading-integration-260316.md)

### Phase A: Calibration-Aware Fair Value (complete)

| Component | Description |
|-----------|-------------|
| Polymarket calibration | `compute_fair_probabilities()` blends lognormal model with empirical CalibrationCurve |
| Kalshi calibration | `estimate_kalshi_fair_prob()` and batch function blend heuristic with empirical curve |
| Opt-in design | `calibration_blend_weight=0.0` default — zero behavior change unless explicitly enabled |
| Lazy import | `mentat.research.calibration_bridge` imported inside blend block, graceful ImportError handling |
| Model transparency | `fair_prob_model` column preserved when calibration is active |
| Tests | 18 tests: 7 Polymarket, 8 Kalshi, 3 cross-venue isolation |

### Phase B: API Contract Documentation (complete)

| Component | Description |
|-----------|-------------|
| Quick reference | 8 research endpoints added to API_CONTRACT.md summary table |
| Detailed docs | Full request/response documentation for all 8 endpoints |

### Phase D: Venue Intelligence in Leader Quality (complete)

| Component | Description |
|-----------|-------------|
| Research context | `get_research_context(venue)` queries feature store for venue-level research features |
| Venue modifier | `venue_intelligence_modifier()` computes ±5 pt additive modifier from calibration quality, mispricing, maker-taker dynamics |
| Quality integration | `compute_leader_quality()` accepts optional `research_context`; backward-compatible |
| Bundle wiring | Polymarket bundle fetches context and passes to quality scorer |
| Tests | 24 tests: 12 modifier unit, 7 quality integration, 5 retrieval/config |

### Phase C: Research Features in ONNX Feature Vector (complete)

| Component | Description |
|-----------|-------------|
| Feature config export | `export_feature_config()` extended with `research_features` JSON section |
| Feature name helper | `get_research_feature_names(entity_id)` returns fully qualified names |
| Pipeline wiring | `PipelineConfig.research_features_entity_id` includes names in export |
| API endpoint | `/api/features/latest/{entity_id}` merges research features from feature store |
| Crank ingestion | `research_features.rs` cache + refresh + append; `backtest_engine.rs` wired |
| Tests | 6 feature config tests + 2 API endpoint tests |

---

## Phase 19: PostgreSQL + TimescaleDB Migration (complete)

Database abstraction layer enabling Mentat to run on either SQLite (default, zero-config) or PostgreSQL + TimescaleDB (production, multi-instance). All 8 DB modules share a single connection pool when `DATABASE_URL` is set.

Phase 19: 5 sub-phases (A–E). 104 new hardening tests + 29 integration tests.

### Phase A: Database Abstraction Layer (complete)

| Component | Description |
|-----------|-------------|
| `DatabaseBackend` protocol | `backend.py` — `execute`, `executemany`, `fetch_one`, `fetch_all`, `execute_script`, `close`, `dialect`, `is_closed` |
| `SqliteBackend` | Thread-safe connection pool, WAL mode, `%s` → `?` placeholder translation |
| `PgBackend` | psycopg3 connection pool (`psycopg_pool.ConnectionPool`), native `%s` placeholders |
| `%s` convention | All SQL uses PostgreSQL-native `%s`; SqliteBackend translates to `?` at runtime |

### Phase B: Dual Schema DDL (complete)

| Component | Description |
|-----------|-------------|
| `schema.py` | SQLite and PostgreSQL DDL for all 8 modules (execution, governance, monitor, reputation, feature_store, retraining, portfolio_tracker, rebalancing) |
| PostgreSQL types | `NUMERIC(18,8)` for financial columns, `JSONB`, `TIMESTAMPTZ`, `BIGSERIAL` |
| TimescaleDB hypertables | 8 time-series tables with `create_hypertable()` (execution_results, prediction_records, model_snapshots, trade_attributions, audit_log, alerts, quality_history, feature_values, reputation_history, portfolio_snapshots, rebalance_history) |
| Schema separation | `mentat.*` for reference data, `timeseries.*` for hypertables |

### Phase C: Configuration & Factory (complete)

| Component | Description |
|-----------|-------------|
| `config.py` | `parse_database_url()` handles `postgresql://`, `postgres://`, `sqlite:///`, empty string |
| `factory.py` | `get_backend()` singleton, `close_backend()`, `create_sqlite_backend()` |
| Environment | `DATABASE_URL`, `DATABASE_MAX_CONNECTIONS`, `DATABASE_SCHEMA_*`, `DATABASE_SSL_MODE` |

### Phase D: Shared Backend Wiring (complete)

| Component | Description |
|-----------|-------------|
| `_get_shared_backend()` | Returns `PgBackend` when `DATABASE_URL=postgresql://...`, `None` for SQLite |
| 7 singletons wired | ExecutionDB, GovernanceDB, MonitorDB, ReputationDB, FeatureStoreDB, RetrainingQueue, PortfolioTracker all accept `backend=` |
| Ownership model | `_owns_backend=False` when shared backend injected — module won't close the pool |
| Shutdown | `_ensure_shared_backend_shutdown()` registers `close_backend` once via lifespan |

### Phase E: Hardening & Test Coverage (complete)

| Component | Description |
|-----------|-------------|
| `test_db_config.py` | 21 tests: URL parsing (SQLite, PostgreSQL variants), singleton, env overrides |
| `test_db_factory.py` | 8 tests: get_backend (SQLite/PG), singleton, reset, close, create_sqlite_backend |
| `test_pg_backend.py` | 16 tests: init, execute, fetch, script, lifecycle, schema creation (mocked psycopg) |
| `test_db_contract.py` | 41 tests: protocol compliance, CRUD lifecycle, placeholder translation, 8-module schema bootstrap, thread safety |
| `test_shared_backend.py` | 18 tests: shared backend returns, singleton wiring (7 modules × SQLite + PG mode) |
| `test_db_integration.py` | 29 tests: live PG backend CRUD, 8-module schema bootstrap, concurrent writes, 7 hypertable verifications, factory + module wiring (skipped without DATABASE_URL) |
| Feature store cleanup | Removed `_qmark_to_percent` shim; all SQL in registry/retrieval/lineage uses `%s` directly |
| `ConnectionPool` deprecated | `pool.py` emits DeprecationWarning; superseded by `SqliteBackend` |
| Docker Compose | `deploy/docker-compose.test.yml` — TimescaleDB PG16 on port 5433 |

### Phase F: Continuous Aggregates, Policies & Migration (complete)

| Component | Description |
|-----------|-------------|
| `CONTINUOUS_AGGREGATES_PG` | 5 materialized views: execution_pnl_hourly, feature_drift_hourly, leader_quality_daily, audit_summary_daily, reputation_trend_daily |
| `COMPRESSION_RETENTION_PG` | Compression (7d–30d) and retention (1y–2y) policies for all 8 hypertables |
| `migrate_sqlite_to_pg.py` | Batch migration script with row-count verification and financial checksum validation |
| 4 new unit tests | Continuous aggregate DDL exists, compression/retention DDL exists, PG-only (sqlite raises) |
| 3 new integration tests | Live PG: aggregate creation, compression policies, retention policies |

---

## Success criteria

### Phase 1 (Research Foundation)
- Parquet data loaded and split for train/val/test.
- Feature pipeline and feature config produced and documented.
- At least one trained model backtested with Sharpe/Sortino/drawdown reported.
- ONNX model + feature config + short doc delivered for use in Crank.

### Current (Phase 19 complete, Phase 13 cross-repo items pending)
- 1966 tests (1934 passing + 32 PG integration, skipped without DATABASE_URL).
- Strict mypy type checking passes on `mentat.api` package (0 errors, 12 files).
- Full ML service API: 103+ endpoints covering training, evaluation, backtesting, governance, execution, features, observability, attribution, reputation, discovery, rebalancing, portfolio tracking.
- Model governance: audit log, lineage chain, model cards, promotion decisions with event bridge.
- Production infrastructure: Dockerfile, K8s manifests, Helm chart, Prometheus metrics, alerting pipeline, DragonflyDB bridge.
- Advanced ML: ensemble methods, temporal attention, online learning with ONNX export.
- Advanced backtesting: walk-forward optimization, regime-aware sizing, portfolio-level backtesting.
- Feature store: 10-module system with registry, streaming computation, point-in-time retrieval, serving API.
- Copy trading intelligence: leader classification (heuristic + ML), quality scoring, temporal arb detection, portfolio optimization, drift monitoring across Polymarket + Kalshi.
- Execution quality attribution: 5-factor PnL decomposition (leader alpha, timing slippage, fee drag, regime mismatch, correlation cost) per trade, leader, and portfolio.
- Leader reputation: EWMA-based temporal score with regime-conditional decay (calm/transition/crisis), trend classification, observation blending with attribution data.
- Multi-venue support: 4 venue adapters (Polymarket, Kalshi, Manifold Markets, Metaculus) with capability flags differentiating trading venues from signal sources.
- Cross-venue portfolio construction: SLSQP optimization across all venues with fee-adjusted edges, Ledoit-Wolf shrinkage covariance, venue exposure constraints.
- Automated leader discovery: scheduler-integrated crawler with quality filtering, event bus integration, auto-reputation initialization for new candidates.
- Event-driven rebalancing: reactor subscribing to 5 event types with cooldown enforcement, SQLite audit trail, trigger priority, Prometheus metrics.
- Lifecycle automation: scheduler and reactor auto-start on app startup, discovery scan as scheduled job (configurable interval).
- Copy-trading backtester: replay historical leader trades through the full pipeline with fee-adjusted returns, 3 allocation methods, periodic rebalancing, and 5-factor per-leader attribution.
- Portfolio performance tracking: SQLite-backed historical state persistence with snapshot recording and aggregated metrics (weight stability, rebalance count).
- Database abstraction: dual-backend (SQLite + PostgreSQL/TimescaleDB), shared connection pooling, 8-module schema DDL with hypertables, 133 DB hardening tests.
- Docker Compose for PG integration testing, deprecated legacy ConnectionPool.
