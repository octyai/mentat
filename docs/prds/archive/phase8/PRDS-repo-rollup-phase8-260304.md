# PRDS — Phase 8 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 8 focuses on end-to-end integration: wiring Crank (Rust trading engine) and Crank-Control (Next.js dashboard) to consume the APIs and event infrastructure Mentat built in Phases 6–7. Additionally, it hardens the API contract by documenting Phase 7 endpoints and adding the missing `POST /api/retraining/requests` route.

9 PRDs across 6 tracks (F, A, B, C, D, E), covering API contract hardening, SSE subscription, quantitative wiring, governance UI, operations UI, quantitative tools, drift visualization, and real-time event integration.

**Mentat-side code changes:** 1 new route (`POST /api/retraining/requests`), API_CONTRACT.md updates, integration test module. All other PRDs specify requirements for Crank and Crank-Control repos.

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

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Milestones + status

| Milestone | PRD | Track | Priority | Status |
|-----------|-----|-------|----------|--------|
| API Contract Hardening | M-PRD-066 | F | P0 | Complete |
| Crank SSE Subscription Module | M-PRD-067 | A | P0 | Complete |
| Promotion Hot-Swap & Retraining Proxy | M-PRD-068 | A | P0 | Complete |
| Quantitative API Wiring | M-PRD-069 | B | P0 | Complete |
| Governance UI Pages | M-PRD-070 | C | P1 | Complete |
| Execution Metrics, Retraining & Promotion Pages | M-PRD-071 | D | P1 | Complete |
| Strategy Drift Visualization | M-PRD-072 | D | P1 | Complete |
| Quantitative Analysis Tools | M-PRD-073 | E | P1 | Complete |
| SSE Event Stream UI Integration | M-PRD-074 | F | P2 | Complete |

Phase 8 total: 9 PRDs.

---

## New API Endpoints (Mentat-side)

| Method | Path | PRD |
|--------|------|-----|
| POST | `/api/retraining/requests` | M-PRD-066 |

Phase 7 endpoints (documented in M-PRD-066, already implemented):

| Method | Path | Phase 7 PRD |
|--------|------|-------------|
| GET | `/api/events/stream` | M-PRD-057 |
| GET | `/api/events/history` | M-PRD-057 |
| GET | `/api/events/types` | M-PRD-057 |
| GET | `/api/governance/audit-log` | M-PRD-061 |
| GET | `/api/governance/lineage/{model_id}` | M-PRD-061 |
| GET | `/api/governance/lineage/{model_id}/graph` | M-PRD-061 |
| GET | `/api/governance/model-cards` | M-PRD-061 |
| GET | `/api/governance/model-cards/{model_id}` | M-PRD-061 |
| POST | `/api/governance/model-cards/{model_id}` | M-PRD-061 |
| GET | `/api/governance/promotion-decisions` | M-PRD-061 |
| GET | `/api/governance/promotion-decisions/{decision_id}` | M-PRD-061 |

---

## Dependency Graph

```
Wave 1:  M-PRD-066 (API contract hardening)

Wave 2:  M-PRD-067 (SSE module)        ← depends on 066
         M-PRD-069 (quant wiring)       ← independent (parallel)

Wave 3:  M-PRD-070 (governance UI)      ← parallel with Wave 2
         M-PRD-071 (operations UI)      ← parallel with Wave 2
         M-PRD-072 (drift viz)          ← parallel with Wave 2
         M-PRD-073 (quant tools)        ← parallel with Wave 2

Wave 4:  M-PRD-068 (hot-swap + retrain) ← depends on 067

Wave 5:  M-PRD-074 (SSE UI)            ← depends on 070, 071, 072, 073
```

---

## Cross-Repo Work Items

### Crank (4 PRDs)

| PRD | Item | API Consumed |
|-----|------|-------------|
| M-PRD-067 | SSE subscription module | `GET /api/events/stream` |
| M-PRD-068 | Promotion hot-swap | `promotion.decided` event + `GET /api/models/{id}` |
| M-PRD-068 | Retraining proxy | `POST /api/retraining/requests` |
| M-PRD-069 | Kelly criterion wiring | `POST /api/kelly/sizing` |
| M-PRD-069 | CVaR position limits | `POST /api/tail-risk/cvar` |
| M-PRD-069 | Optimal-split execution | `POST /api/exec-algos/optimal-split` |

### Crank-Control (5 PRDs)

| PRD | Item | API Consumed |
|-----|------|-------------|
| M-PRD-070 | Audit log viewer | `GET /api/governance/audit-log` |
| M-PRD-070 | Lineage DAG | `GET /api/governance/lineage/{model_id}/graph` |
| M-PRD-070 | Model card browser | `GET /api/governance/model-cards` |
| M-PRD-071 | Execution metrics | `GET /api/execution/metrics/{model_id}` |
| M-PRD-071 | Retraining management | `POST /api/retraining/requests` + approve/reject |
| M-PRD-071 | Promotion history | `GET /api/promotion/history` |
| M-PRD-072 | Strategy drift viz | `POST /api/strategy-drift/check` |
| M-PRD-073 | Kelly calculator | `POST /api/kelly/sizing` |
| M-PRD-073 | Tail risk analyzer | `POST /api/tail-risk/analyze` |
| M-PRD-073 | Exec algo comparison | `POST /api/exec-algos/compare` |
| M-PRD-074 | SSE event stream UI | `GET /api/events/stream` |

---

## Architectural Decisions

1. **Consumer-side focus** — Phase 8 is primarily about consuming APIs, not building new ones. Only one new route added (POST retraining create).
2. **Cross-repo PRDs in Mentat** — Specs for Crank/Crank-Control authored here because Mentat owns the API contracts.
3. **Integration tests over unit tests** — M-PRD-066 adds response shape validation to catch contract drift early.
4. **SSE over polling** — Crank subscribes to events via SSE (set up in Phase 7) rather than polling, reducing latency and server load.
