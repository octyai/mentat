# PRDS — Phase 12 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 12 spans observability, deployment infrastructure, ML research, backtesting enhancements, and feature engineering. Five tracks (A-E) deliver Prometheus metrics and alerting (Track A), Kubernetes manifests, Helm chart, and DB migrations (Track B), ensemble/attention/online-learning research (Track C), walk-forward/regime-aware/portfolio backtesting (Track D), and feature store/streaming/serving API (Track E).

14 PRDs across 5 tracks. 1113 tests passing.

---

## Completed phases (cumulative)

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
| Phase 5c/5d | Vol regime forecasting API, inference job API, ruin analysis API, microstructure analysis completion | Done |
| Phase 6 | Production hardening, automation layer, advanced analytics — 12 PRDs, 187 tests | Done |
| Phase 7 | Real-time streaming, model governance, cross-repo contracts — 10 PRDs, 108 tests | Done |
| Phase 8 | End-to-end integration: Crank consumption, Crank-Control UI — 9 PRDs | Done |
| Phase 9 | Production resilience, loop closure, test coverage — 12 PRDs | Done |
| Phase 10 | Production hardening, testing completeness, container deployment — 10 PRDs | Done |
| Phase 11 | Error handling hardening, type safety, CI/CD — 10 PRDs | Done |
| Phase 12 | Observability, deployment, ML research, backtesting, features — 14 PRDs, 1113 tests | Done |

---

## Milestones + status

| Milestone | PRD | Track | Priority | Status |
|-----------|-----|-------|----------|--------|
| Prometheus Metrics | M-PRD-107 | A | P0 | Complete |
| Alerting Pipeline | M-PRD-108 | A | P0 | Complete |
| K8s Manifests | M-PRD-109 | B | P0 | Complete |
| Helm Chart | M-PRD-110 | B | P0 | Complete |
| DB Migration Framework | M-PRD-111 | B | P1 | Complete |
| Ensemble Methods | M-PRD-112 | C | P1 | Complete |
| Temporal Attention | M-PRD-113 | C | P1 | Complete |
| Online Learning | M-PRD-114 | C | P2 | Complete |
| Walk-Forward | M-PRD-115 | D | P0 | Complete |
| Regime-Aware Sizing | M-PRD-116 | D | P1 | Complete |
| Portfolio Backtesting | M-PRD-117 | D | P1 | Complete |
| Feature Store | M-PRD-118 | E | P0 | Complete |
| Streaming Computation | M-PRD-119 | E | P1 | Complete |
| Feature Serving API | M-PRD-120 | E | P1 | Complete |

Phase 12 total: 14 PRDs. 1113 tests passing.

---

## Dependency Graph

```
Wave 1 (P0 — all independent, parallel):
  M-PRD-107  Prometheus Metrics         [independent]
  M-PRD-109  K8s Manifests              [independent]
  M-PRD-115  Walk-Forward               [independent]
  M-PRD-118  Feature Store              [independent]

Wave 2 (P0-P1 — after Wave 1):
  M-PRD-108  Alerting Pipeline          [depends on 107 — metrics available]
  M-PRD-110  Helm Chart                 [depends on 109 — manifests exist]
  M-PRD-111  DB Migration Framework     [independent]
  M-PRD-112  Ensemble Methods           [independent]

Wave 3 (P1 — after Wave 2):
  M-PRD-113  Temporal Attention         [depends on 112 — ensemble base]
  M-PRD-116  Regime-Aware Sizing        [depends on 115 — walk-forward engine]
  M-PRD-117  Portfolio Backtesting      [depends on 115 — walk-forward engine]
  M-PRD-119  Streaming Computation      [depends on 118 — feature store]

Wave 4 (P1-P2 — after Wave 3):
  M-PRD-114  Online Learning            [depends on 113 — attention models]
  M-PRD-120  Feature Serving API        [depends on 118 + 119 — store + streaming]
```

---

## Track Overview

### Track A: Observability (P0)

Focus: Production metrics collection and alerting for all Mentat services.

- **M-PRD-107: Prometheus Metrics** — Instrument API endpoints, ML pipelines, drift detectors, and governance operations with Prometheus counters, histograms, and gauges.
- **M-PRD-108: Alerting Pipeline** — Define alert rules for latency, error rate, drift severity, and model staleness; integrate with notification channels.

### Track B: Deployment (P0-P1)

Focus: Production-grade Kubernetes deployment with database schema management.

- **M-PRD-109: K8s Manifests** — Raw Kubernetes manifests (Deployment, Service, ConfigMap, Secret, PVC) under `deploy/k8s/`.
- **M-PRD-110: Helm Chart** — Full Helm chart at `deploy/helm/mentat/` with templated values, HPA, PDB, ServiceMonitor, test pod.
- **M-PRD-111: DB Migration Framework** — Versioned schema migrations for SQLite databases (monitor, retraining, governance) with up/down support.

### Track C: ML Research (P1-P2)

Focus: Next-generation model architectures and training paradigms.

- **M-PRD-112: Ensemble Methods** — Stacking, blending, and weighted ensemble of existing classifiers with cross-validated meta-learner.
- **M-PRD-113: Temporal Attention** — Attention-based sequence model for time-series features with positional encoding and ONNX export.
- **M-PRD-114: Online Learning** — Incremental model updates from streaming execution feedback without full retraining cycles.

### Track D: Backtesting (P0-P1)

Focus: Advanced backtesting methodologies for strategy validation.

- **M-PRD-115: Walk-Forward** — Rolling train/test windows with anchored and expanding variants, out-of-sample performance aggregation.
- **M-PRD-116: Regime-Aware Sizing** — Position sizing that adapts to detected volatility regime (calm/transition/crisis).
- **M-PRD-117: Portfolio Backtesting** — Multi-asset backtesting with correlation-aware allocation, rebalance triggers, and portfolio-level metrics.

### Track E: Features (P0-P1)

Focus: Centralized feature management with real-time serving capabilities.

- **M-PRD-118: Feature Store** — Offline feature registry with versioned schemas, point-in-time-correct joins, and feature lineage tracking.
- **M-PRD-119: Streaming Computation** — Real-time feature computation from event streams with windowed aggregations and incremental updates.
- **M-PRD-120: Feature Serving API** — Low-latency feature retrieval API for inference with caching, batch support, and freshness guarantees.

---

## Rollup Checklists

### PRD Completeness

- [x] M-PRD-107: Prometheus Metrics
- [x] M-PRD-108: Alerting Pipeline
- [x] M-PRD-109: K8s Manifests
- [x] M-PRD-110: Helm Chart
- [x] M-PRD-111: DB Migration Framework
- [x] M-PRD-112: Ensemble Methods
- [x] M-PRD-113: Temporal Attention
- [x] M-PRD-114: Online Learning
- [x] M-PRD-115: Walk-Forward
- [x] M-PRD-116: Regime-Aware Sizing
- [x] M-PRD-117: Portfolio Backtesting
- [x] M-PRD-118: Feature Store
- [x] M-PRD-119: Streaming Computation
- [x] M-PRD-120: Feature Serving API
