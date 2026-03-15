# PRDS — Phase 9 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 9 focuses on production resilience, loop closure, and test coverage. Five tracks (A-E) plus cleanup (F-G) address graceful shutdown, circuit breakers, SSE heartbeat timeouts, client retries, ONNX caching, Kelly/CVaR wiring, event page implementation, exec-algos page, test coverage, classifier fallbacks, feature flag cleanup, and auth documentation.

12 PRDs across 7 tracks covering Crank resilience (5 PRDs), Crank-Control pages (3 PRDs), test coverage (1 PRD), and cleanup (3 PRDs).

**Mentat-side code changes:** None (Phase 9 is primarily Crank/Crank-Control work). All PRDs specify implementation requirements for consumer repos.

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

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Milestones + status

| Milestone | PRD | Track | Priority | Status |
|-----------|-----|-------|----------|--------|
| Graceful Shutdown Coordination | M-PRD-075 | A | P0 | Complete |
| Promotion Poller Circuit Breaker | M-PRD-076 | A | P0 | Complete |
| SSE Heartbeat Timeout | M-PRD-077 | A | P0 | Complete |
| Mentat Client Retry & Backoff | M-PRD-078 | A | P0 | Complete |
| ONNX Session Caching | M-PRD-079 | A | P0 | Complete |
| Kelly & CVaR Trading Loop Wiring | M-PRD-080 | C | P1 | Complete |
| Events Page Implementation | M-PRD-081 | D | P1 | Complete |
| Exec-Algos Page Implementation | M-PRD-082 | D | P1 | Complete |
| Page Test Coverage Sprint | M-PRD-083 | E | P1 | Complete |
| HMM & Bayesian Classifier Fallbacks | M-PRD-084 | F | P2 | Complete |
| Feature Flag Cleanup | M-PRD-085 | F | P2 | Complete |
| Auth Header TODO Resolution | M-PRD-086 | G | P2 | Complete |

Phase 9 total: 12 PRDs.

---

## Dependency Graph

```
Wave 1:  M-PRD-075 (graceful shutdown)
         M-PRD-076 (poller circuit breaker)
         M-PRD-077 (SSE heartbeat)

Wave 2:  M-PRD-078 (client retries)  ← independent (parallel)
         M-PRD-079 (ONNX caching)    ← independent (parallel)

Wave 3:  M-PRD-080 (Kelly/CVaR)      ← depends on Phase 8 (APIs stable)

Wave 4:  M-PRD-081 (events page)     ← depends on Phase 7/8 (SSE + APIs)
         M-PRD-082 (exec-algos page) ← depends on Phase 8 (exec-algos API)

Wave 5:  M-PRD-083 (test coverage)   ← independent (parallel)

Wave 6:  M-PRD-084 (HMM fallbacks)   ← independent (Phase 6 cleanup)
         M-PRD-085 (feature flags)   ← independent (cleanup)
         M-PRD-086 (auth TODO)       ← independent (cleanup)
```

---

## Cross-Repo Work Items

### Crank (7 PRDs)

| PRD | Item | Category |
|-----|------|----------|
| M-PRD-075 | Graceful shutdown coordination | Infrastructure |
| M-PRD-076 | Promotion poller circuit breaker | Resilience |
| M-PRD-077 | SSE heartbeat timeout | Resilience |
| M-PRD-078 | Mentat client retry + backoff | Resilience |
| M-PRD-079 | ONNX session caching | Performance |
| M-PRD-080 | Kelly/CVaR trading loop wiring | Loop Closure |
| M-PRD-084 | HMM/Bayesian classifier fallbacks | Cleanup |
| M-PRD-085 | Feature flag cleanup | Cleanup |

### Crank-Control (4 PRDs)

| PRD | Item | Category |
|-----|------|----------|
| M-PRD-081 | Events page live SSE event log | UI Implementation |
| M-PRD-082 | Exec-algos page algorithm comparison | UI Implementation |
| M-PRD-083 | Page test coverage sprint | QA |
| M-PRD-086 | Auth header TODO resolution | Cleanup |

---

## Architectural Decisions

1. **Resilience-first Phase 9** — Focus on hardening Crank for production: graceful shutdown, circuit breakers, heartbeat timeouts, retry backoff.
2. **ONNX caching for latency** — 99% latency reduction (50ms → 1ms) via Session reuse, critical for high-frequency inference.
3. **Consumer-driven UI** — Events page and exec-algos page complete the Phase 8 scaffolding, enabling end-to-end workflows.
4. **Cleanup debt** — HMM fallbacks, feature flag removal, and auth TODO resolve Phase 1–8 technical debt.
5. **Feature-gated Kelly/CVaR** — Gradual rollout via feature flags allows testing in simulation before production.
