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

## Phase 2: Strategy Inference & Bundles (this repo — next)

Active PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-260302.md](docs/prds/PRDS-repo-rollup-260302.md).

### P0 — Artifact & bundle infrastructure

| PRD | Description |
|-----|-------------|
| [Artifact registry](docs/prds/PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md) | Standardized bundle schema, index, writer helpers (base dependency) |
| [Regime analytics](docs/prds/PRD-P0-PHASE-2-regime-analytics-bundles-260228.md) | Regime labels, episodes, transition matrices |
| [Ruin simulator](docs/prds/PRD-P0-PHASE-2-ruin-simulator-bundles-260228.md) | Risk-of-ruin curves, scenario comparisons, sizing bands |
| [Convexity validation](docs/prds/PRD-P0-PHASE-2-convexity-validation-bundles-260228.md) | Gamma proxy, skew, tail metrics, crisis alpha |
| [Feature importance](docs/prds/PRD-P0-PHASE-2-feature-importance-bundles-260228.md) | Top-k features, stability, per-regime importance |
| [Vol transition forecast](docs/prds/PRD-P0-PHASE-2-volatility-transition-forecast-bundles-260228.md) | Volatility transition model, calibration, predictions |
| [Cross-venue eval](docs/prds/PRD-P0-PHASE-2-cross-venue-eval-bundles-260228.md) | Overlay economics, staleness sensitivity |

### P0 — Strategy inference (master)

| PRD | Description |
|-----|-------------|
| [Strategy inference](docs/prds/PRD-P0-PHASE-2-strategy-inference-260302.md) | Infer decision rules from account trades: hypothesis engine, rule induction, backtesting, artifact builder |

### P1 — Probability modeling

| PRD | Description |
|-----|-------------|
| [Polymarket probability modeling](docs/prds/PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md) | Fair probability models, edge estimation, leader classification, config recommendations |

---

## Phase 3: Compositional & Temporal Intelligence (this repo)

Active PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-260303.md](docs/prds/PRDS-repo-rollup-260303.md).

### Phase 3a — P0 (complete)

| PRD | Description |
|-----|-------------|
| [Multi-leader portfolio](docs/prds/PRD-P0-PHASE-3-multi-leader-portfolio-260303.md) | Correlation matrix, shrinkage covariance, portfolio optimization (SLSQP), equal-weight fallback, rebalance detection |
| [Live drift monitor](docs/prds/PRD-P0-PHASE-3-live-drift-monitor-260303.md) | SQLite persistence, 4 drift detectors (edge decay, classification drift, quality drop, inactivity), alert system, API endpoints |

Phase 3a: 2 PRDs, 5 milestones, 25 tasks, 48 tests — all passing.

### Phase 3b — Strategy Artifact Consumption + Venue Adapters (complete)

| PRD | Description |
|-----|-------------|
| [Strategy artifact consumption](docs/prds/PRD-P0-PHASE-3-strategy-artifact-consumption-260303.md) | Strategy versioning lifecycle, registry, feature mapping, dry-run validation, API endpoints |
| [Cross-platform venue adapters](docs/prds/PRD-P1-PHASE-3-cross-platform-venue-adapters-260303.md) | VenueAdapter ABC, Polymarket refactor, Kalshi adapter, unified pipeline, venue API |

Phase 3b: 2 PRDs, 5 milestones, 28 tasks, 56 tests — all passing.

### Phase 3c — ML Meta-Models (complete)

| PRD | Description |
|-----|-------------|
| [ML meta-models for leader classification](docs/prds/PRD-P2-PHASE-3-ml-meta-models-leader-classification-260303.md) | LightGBM leader classifier, training pipeline, ONNX export, inference integration |

Phase 3c: 1 PRD, 2 milestones, 13 tasks, 24 tests — all passing.

---

## Phase 4: Model A/B Testing, Deeper Kalshi Integration, Live Execution Feedback Loop (this repo — complete)

PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-260303.md](docs/prds/PRDS-repo-rollup-260303.md).

Phase 4: 3 PRDs, 6 milestones, 30 tasks, 219 tests — all passing.

### P0 — Model A/B Testing (complete)

| PRD | Description |
|-----|-------------|
| [Model A/B testing](docs/prds/PRD-P0-PHASE-4-model-ab-testing-260303.md) | Statistical comparison engine (paired t-test, bootstrap CI, Cohen's d), A/B orchestrator, registry, API endpoints |

### P0 — Kalshi Integration (Mentat side, complete)

| PRD | Description |
|-----|-------------|
| [Kalshi integration](docs/prds/PRD-P0-PHASE-4-kalshi-integration-260303.md) | Kalshi-specific loader, features, edge model (flat-fee), fair value, leader analysis, bundle pipeline, cross-venue comparison |

### P0 — Live Execution Feedback Loop (complete)

| PRD | Description |
|-----|-------------|
| [Live execution feedback loop](docs/prds/PRD-P0-PHASE-4-live-execution-feedback-loop-260303.md) | Execution ingestion (SQLite), prediction tracking, live-vs-backtest comparison, drift detection, human-gated retraining triggers |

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
| [Vol regime forecasting API](docs/prds/PRD-P1-PHASE-5-volatility-regime-forecasting-api-260303.md) | Production API wrapping Phase 2 vol transition models: predict, calibration, status, reload | **Complete** |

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

PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-phase5c-260303.md](docs/prds/PRDS-repo-rollup-phase5c-260303.md).

| PRD | Description | Status |
|-----|-------------|--------|
| [Inference Job API](docs/prds/PRD-P0-PHASE-5-inference-job-api-260303.md) | M-PRD-041 — Job store + 4 endpoints for strategy inference (unblocks M13) | **Complete** |
| [Ruin Analysis API](docs/prds/PRD-P0-PHASE-5-ruin-analysis-api-260303.md) | M-PRD-042 — Job store + 4 endpoints for ruin analysis + artifact file serving (unblocks M15) | **Complete** |
| [Microstructure Analysis](docs/prds/PRD-P0-PHASE-5-microstructure-analysis-260303.md) | M-PRD-043 — PRD + 2 missing endpoints (completes M12 docs) | **Complete** |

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

PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-phase6-260304.md](docs/prds/PRDS-repo-rollup-phase6-260304.md).

Phase 6: 12 PRDs, 14 new source modules, 187 new tests — all passing.

### Track A — Production Hardening (P0)

| PRD | Description |
|-----|-------------|
| [Thread-safe job stores](docs/prds/PRD-P0-PHASE-6-thread-safe-job-stores-260304.md) | M-PRD-044 — Generic `JobStore` with threading.Lock, atomic JSON persistence, capacity eviction |
| [Database hardening](docs/prds/PRD-P0-PHASE-6-database-hardening-260304.md) | M-PRD-045 — WAL mode, ConnectionPool, graceful shutdown via lifespan |
| [Data retention](docs/prds/PRD-P0-PHASE-6-data-retention-260304.md) | M-PRD-046 — RetentionManager with 7 configurable policies, purge endpoints |
| [Structured logging](docs/prds/PRD-P0-PHASE-6-structured-logging-260304.md) | M-PRD-047 — CorrelationIdMiddleware, StructuredFormatter, context vars |

### Track B — Automation Layer (P0–P1)

| PRD | Description |
|-----|-------------|
| [Drift monitor scheduler](docs/prds/PRD-P0-PHASE-6-drift-monitor-scheduler-260304.md) | M-PRD-048 — Background scheduler with 4 default jobs |
| [Auto-execute retraining](docs/prds/PRD-P1-PHASE-6-auto-execute-retraining-260304.md) | M-PRD-049 — 6-stage retraining pipeline executor |
| [Model promotion](docs/prds/PRD-P1-PHASE-6-model-promotion-260304.md) | M-PRD-050 — Promote/rollback with auto-promote toggle |
| [Snapshot aggregation](docs/prds/PRD-P1-PHASE-6-snapshot-aggregation-260304.md) | M-PRD-051 — Rolling 7d/30d/90d stats, drift severity |

### Track C — Advanced Analytics (P1–P2)

| PRD | Description |
|-----|-------------|
| [Kelly criterion](docs/prds/PRD-P1-PHASE-6-kelly-criterion-260304.md) | M-PRD-052 — Binary/general/trade-based Kelly, ruin-adjusted sizing |
| [Tail risk & CVaR](docs/prds/PRD-P2-PHASE-6-tail-risk-cvar-260304.md) | M-PRD-053 — Historical/parametric CVaR, ES decomposition, EVT/GPD |
| [Strategy drift](docs/prds/PRD-P2-PHASE-6-strategy-drift-260304.md) | M-PRD-054 — Sharpe CUSUM, IC decay, regime mismatch, composite score |
| [Execution algorithms](docs/prds/PRD-P2-PHASE-6-execution-algorithms-260304.md) | M-PRD-055 — TWAP/VWAP/optimal split simulation and comparison |

---

## Phase 7: Real-Time Streaming, Model Governance, Cross-Repo Contracts (this repo — complete)

PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-phase7-260304.md](docs/prds/PRDS-repo-rollup-phase7-260304.md).

Phase 7: 10 PRDs, 6 new source modules, 11 new API endpoints, 108 new tests — all passing.

### Track B — Real-Time Streaming & Event Architecture

| PRD | Description |
|-----|-------------|
| [In-process event bus](docs/prds/PRD-P0-PHASE-7-event-bus-260304.md) | M-PRD-056 — EventType enum (15 types), ring buffer, subscriber management |
| [SSE streaming endpoint](docs/prds/PRD-P0-PHASE-7-sse-endpoint-260304.md) | M-PRD-057 — Server-Sent Events with filtering, replay, keepalive |
| [Event instrumentation](docs/prds/PRD-P1-PHASE-7-event-instrumentation-260304.md) | M-PRD-058 — Wire 7 modules to emit events via `_try_emit()` pattern |

### Track D — Model Governance & Audit

| PRD | Description |
|-----|-------------|
| [Governance database](docs/prds/PRD-P0-PHASE-7-governance-db-260304.md) | M-PRD-059 — SQLite schema: audit_log, model_lineage, promotion_decisions, model_cards |
| [Governance service](docs/prds/PRD-P0-PHASE-7-governance-service-260304.md) | M-PRD-060 — Audit, lineage chain/graph, model cards, promotion persistence |
| [Governance API](docs/prds/PRD-P1-PHASE-7-governance-api-260304.md) | M-PRD-061 — 8 REST endpoints for audit, lineage, model cards, decisions |
| [Promoter persistence](docs/prds/PRD-P1-PHASE-7-promoter-persistence-260304.md) | M-PRD-062 — Write-behind promotion decisions to governance DB |
| [Pipeline lineage](docs/prds/PRD-P1-PHASE-7-pipeline-lineage-260304.md) | M-PRD-063 — Record lineage + model card at end of run_pipeline() |
| [Event bridge](docs/prds/PRD-P2-PHASE-7-event-bridge-260304.md) | M-PRD-064 — Auto-log EventBus events to governance audit log |

### Track E — Cross-Repo Debt

| PRD | Description |
|-----|-------------|
| [Cross-repo PRD](docs/prds/PRD-P2-PHASE-7-cross-repo-streaming-governance-260304.md) | M-PRD-065 — SSE + governance contracts for Crank/Crank-Control, 12 carried-forward items |

---

## Phase 8: End-to-End Integration — Crank Consumption & Crank-Control UI (this repo — planned)

PRDs under `docs/prds/`. Rollup: [PRDS-repo-rollup-phase8-260304.md](docs/prds/PRDS-repo-rollup-phase8-260304.md).

Phase 8: 9 PRDs across 6 tracks. Mentat-side: 1 new route, API contract docs, integration tests. Cross-repo: Crank SSE client, quantitative wiring, Crank-Control governance/operations/tools pages.

### Track F — Mentat Contract Hardening (P0)

| PRD | Description |
|-----|-------------|
| [API contract hardening](docs/prds/PRD-P0-PHASE-8-api-contract-hardening-260304.md) | M-PRD-066 — Document Phase 7 endpoints, add POST /api/retraining/requests, integration tests |

### Track A — Crank SSE & Reactive Integration (P0)

| PRD | Description |
|-----|-------------|
| [SSE subscription module](docs/prds/PRD-P0-PHASE-8-crank-sse-subscription-module-260304.md) | M-PRD-067 — SSE client in mentat_client.rs, reconnection, event parsing |
| [Promotion hot-swap & retraining proxy](docs/prds/PRD-P0-PHASE-8-crank-promotion-hotswap-retraining-proxy-260304.md) | M-PRD-068 — ONNX hot-swap on promotion, drift→retraining proxy |

### Track B — Crank Quantitative Wiring (P0)

| PRD | Description |
|-----|-------------|
| [Quantitative API wiring](docs/prds/PRD-P0-PHASE-8-crank-quantitative-api-wiring-260304.md) | M-PRD-069 — Kelly sizing, CVaR limits, optimal-split execution |

### Track C — Crank-Control Governance Pages (P1)

| PRD | Description |
|-----|-------------|
| [Governance UI pages](docs/prds/PRD-P1-PHASE-8-crank-control-governance-pages-260304.md) | M-PRD-070 — Audit log, lineage DAG, model card browser |

### Track D — Crank-Control Operations Pages (P1)

| PRD | Description |
|-----|-------------|
| [Execution, retraining & promotion pages](docs/prds/PRD-P1-PHASE-8-crank-control-execution-retraining-pages-260304.md) | M-PRD-071 — Execution metrics, retraining approve/reject, promotion history |
| [Strategy drift visualization](docs/prds/PRD-P1-PHASE-8-crank-control-drift-visualization-260304.md) | M-PRD-072 — Sharpe decay, IC aging, regime mismatch, composite gauge |

### Track E — Crank-Control Quantitative Tools (P1)

| PRD | Description |
|-----|-------------|
| [Quantitative analysis tools](docs/prds/PRD-P1-PHASE-8-crank-control-quantitative-tools-260304.md) | M-PRD-073 — Kelly calculator, tail risk analyzer, exec algo comparison |

### Track F — Crank-Control Real-Time Enhancement (P2)

| PRD | Description |
|-----|-------------|
| [SSE event stream UI](docs/prds/PRD-P2-PHASE-8-sse-event-stream-ui-integration-260304.md) | M-PRD-074 — EventSource hook, toasts, auto-refresh, event log panel |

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

## Success criteria

- Parquet data loaded and split for train/val/test.
- Feature pipeline and feature config produced and documented.
- At least one trained model backtested with Sharpe/Sortino/drawdown reported.
- ONNX model + feature config + short doc delivered for use in Crank.
