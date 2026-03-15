# PRDS — Mentat Repo Rollup

**Last updated:** 2026-03-03

---

## Completed phases

| Phase | Scope | Status |
|-------|-------|--------|
| Phase 1 | Research Application: data/schema, features, labeling, training, backtesting, ONNX export | Done |
| Phase 1.5 | Polish & Crank parity: latency snapshots, validate-export, slippage, parity script | Done |
| Future v1 | Parity testing guide, regressor support, configurable feature list | Done |
| Future v2 / Backlog | Data ingestion, feature engineering, training/validation, backtesting, export/artifacts, APIs, DX | Done |
| Next steps | Drift API, metrics endpoint | Done |
| Phase 2 prep | API contract, ML service surface, artifacts | Done |
| Phase 2 support | Model CRUD, OpenAPI, pagination, upload limits, discovery, integration docs, env, dotenv | Done |
| Phase 2 bundles | 7 P0 bundle PRDs: artifact registry, regime analytics, ruin simulator, convexity, feature importance, vol transition, cross-venue eval | Done |
| Phase 2 inference | Strategy inference (P0): hypothesis engine, rule induction, walk-forward CV, artifact builder | Done |
| Phase 2 polymarket | Polymarket probability modeling (P1): fair value, edge, leader classification, config recommendations | Done |
| Phase 3a | Multi-leader portfolio + live drift monitor: correlation matrix, portfolio optimization, SQLite monitoring, 4 drift detectors, alert system, 6 API endpoints | Done |
| Phase 3b/3c | Strategy artifact consumption, cross-platform venue adapters, ML meta-models for leader classification | Done |
| Phase 4 | Model A/B testing, Kalshi integration, live execution feedback loop | Done |

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Completed PRDs (Phase 4)

| File | Doc ID | Priority | Description | Milestones | Tests |
|------|--------|----------|-------------|------------|-------|
| `PRD-P0-PHASE-4-model-ab-testing-260303.md` | M-PRD-035 | P0 | Statistical comparison engine (paired t-test, bootstrap CI, Cohen's d), A/B orchestrator, flat-file registry, API endpoints, strategy A/B roles | PRDM1–2 (8/8) | 59 |
| `PRD-P0-PHASE-4-kalshi-integration-260303.md` | M-PRD-036 | P0 | Kalshi loader, 12 features, flat-fee edge model, fair value, leader classification (4 families), bundle pipeline, cross-venue comparison, API | PRDM1–2 (12/12) | 70 |
| `PRD-P0-PHASE-4-live-execution-feedback-loop-260303.md` | M-PRD-037 | P0 | Execution ingestion (SQLite), prediction tracking, live-vs-backtest comparison, drift detection, human-gated retraining triggers, API | PRDM1–2 (10/10) | 90 |

Phase 4 total: 3 PRDs, 6 milestones, 30 tasks, 219 tests, 0 regressions.

---

## Completed PRDs (Phase 3b/3c)

| File | Doc ID | Priority | Description | Milestones | Tests |
|------|--------|----------|-------------|------------|-------|
| `PRD-P0-PHASE-3-strategy-artifact-consumption-260303.md` | M-PRD-032 | P0 | Strategy versioning lifecycle, registry, feature mapping, dry-run validation, API endpoints | PRDM1–2 (11/11) | 24 |
| `PRD-P1-PHASE-3-cross-platform-venue-adapters-260303.md` | M-PRD-033 | P1 | Venue adapter ABC, Polymarket refactor, Kalshi adapter, unified pipeline, venue API | PRDM1–3 (17/17) | 32 |
| `PRD-P2-PHASE-3-ml-meta-models-leader-classification-260303.md` | M-PRD-034 | P2 | LightGBM leader classifier, training pipeline, ONNX export, inference integration | PRDM1–2 (13/13) | 24 |

Phase 3b/3c total: 3 PRDs, 7 milestones, 41 tasks, 80 tests, 0 regressions.

---

## Completed PRDs (Phase 3a)

| File | Doc ID | Priority | Description | Milestones | Tests |
|------|--------|----------|-------------|------------|-------|
| `PRD-P0-PHASE-3-multi-leader-portfolio-260303.md` | M-PRD-030 | P0 | Correlation matrix, shrinkage covariance, SLSQP optimizer, rebalance, bundle, API | PRDM1–2 (10/10) | 20 |
| `PRD-P0-PHASE-3-live-drift-monitor-260303.md` | M-PRD-031 | P0 | SQLite MonitorDB, 4 drift detectors, alert system, API endpoints | PRDM1–3 (15/15) | 28 |

Phase 3a total: 2 PRDs, 5 milestones, 25 tasks, 48 tests, 0 regressions.

---

## Completed PRDs (Phase 2 reference)

| File | Priority | Description | Milestones | Tests |
|------|----------|-------------|------------|-------|
| `PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md` | P0 | Bundle schema, index, writer helpers | PRDM1 (8/8) | 25 |
| `PRD-P0-PHASE-2-regime-analytics-bundles-260228.md` | P0 | Regime labels, episodes, transition matrices | PRDM1 (8/8) | 14 |
| `PRD-P0-PHASE-2-ruin-simulator-bundles-260228.md` | P0 | Risk-of-ruin curves, scenario comparisons | PRDM1 (6/6) | 16 |
| `PRD-P0-PHASE-2-convexity-validation-bundles-260228.md` | P0 | Gamma proxy, skew, tail metrics | PRDM1 (5/5) | 13 |
| `PRD-P0-PHASE-2-feature-importance-bundles-260228.md` | P0 | Top-k features, stability, per-regime | PRDM1 (7/7) | 13 |
| `PRD-P0-PHASE-2-volatility-transition-forecast-bundles-260228.md` | P0 | Vol transition model, calibration | PRDM1 (6/6) | 6 |
| `PRD-P0-PHASE-2-cross-venue-eval-bundles-260228.md` | P0 | Cross-venue overlay economics | PRDM1 (7/7) | 8 |
| `PRD-P0-PHASE-2-strategy-inference-260302.md` | P0 | Hypothesis engine, rule induction, artifact builder | PRDM1–3 (24/24) | 53 |
| `PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md` | P1 | Fair value, edge, classification, config rec | PRDM1–3 (19/19) | 53 |

Phase 2 total: 9 PRDs, 13 milestones, 295 tests, 0 regressions.

---

## Dependency graph

### Phase 3b/3c

```
Phase 3a complete (portfolio + monitor)
  │
  ├─→ M-PRD-032  Strategy Artifact Consumption (P0-3)
  │     ├── PRDM1: status lifecycle, registry, feature mapping
  │     └── PRDM2: API endpoints, dry-run validation
  │
  ├─→ M-PRD-033  Cross-Platform Venue Adapters (P1-1)   [parallel with 032]
  │     ├── PRDM1: VenueAdapter ABC, Polymarket refactor, registry
  │     ├── PRDM2: KalshiClient, KalshiAdapter
  │     └── PRDM3: Unified pipeline, VENUE_EDGE bundle, API
  │
  └─→ M-PRD-034  ML Meta-Models (P2-1)   [depends on POLYMARKET_EDGE bundles]
        ├── PRDM1: Training data, extended features, LightGBM, calibration, eval
        └── PRDM2: ONNX export, ML inference path in classifier
```

---

## Dependency graph (Phase 4)

```
Phase 3 complete (all 3a + 3b + 3c)
  │
  ├─→ M-PRD-035  Model A/B Testing (P0)           [parallel]
  │     ├── PRDM1: Stats engine, orchestrator, registry
  │     └── PRDM2: API endpoints, strategy A/B roles
  │
  ├─→ M-PRD-036  Kalshi Integration (P0)           [parallel]
  │     ├── PRDM1: Loader, features, edge, fair value, client
  │     └── PRDM2: Leader analysis, bundle, cross-venue, API
  │
  └─→ M-PRD-037  Execution Feedback Loop (P0)      [parallel]
        ├── PRDM1: Ingestion, tracking, comparison, API
        └── PRDM2: Drift detection, retraining triggers, API
```

---

## Current blockers

- None — Phase 4 fully complete. 649 tests passing, 0 regressions.

---

## Next actions

### Cross-repo

- `[repo: crank]` KalshiWebSocket, Kalshi order routing, Kalshi inference path.
- `[repo: crank]` POST ExecutionResult to Mentat after each fill, PATCH settlement.
- `[repo: crank-control]` Strategy A/B testing UI, Kalshi market UI, execution dashboard.
