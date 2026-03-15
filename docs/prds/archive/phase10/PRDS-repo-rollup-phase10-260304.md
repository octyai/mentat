# PRDS — Phase 10 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 10 focuses on production hardening, testing completeness, and containerized deployment. Five tracks (A-E) address critical safety fixes (P0), resilience configurability (P1), UI/hook test coverage (P1), governance integration testing (P1), and container health checks (P1).

10 PRDs across 5 tracks covering Crank safety and resilience (6 PRDs), Crank-Control test coverage (2 PRDs), Mentat governance testing (1 PRD), and container deployment (1 PRD).

**Mentat-side code changes:** Governance integration tests (Phase 10, M-PRD-095) and Dockerfile/health endpoint (Phase 10, M-PRD-096). Most work is Crank/Crank-Control focused.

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

Archived: `docs/prds/archive/FUTURE_OUTLOOK.md`

---

## Milestones + status

| Milestone | PRD | Track | Priority | Owner | Status |
|-----------|-----|-------|----------|-------|--------|
| Critical Safety Fixes | M-PRD-087 | A | P0 | Crank | Pending |
| Config Validation | M-PRD-088 | A | P0 | Crank | Pending |
| Float Sanitization | M-PRD-089 | A | P0 | Crank | Pending |
| Configurable Retry & Circuit Breaker | M-PRD-090 | B | P1 | Crank | Pending |
| Randomized Jitter | M-PRD-091 | B | P1 | Crank | Pending |
| Resilience Integration Tests | M-PRD-092 | B | P1 | Crank | Pending |
| Page Test Coverage Phase 2 | M-PRD-093 | C | P1 | Crank-Control | Pending |
| Hook Test Coverage | M-PRD-094 | C | P1 | Crank-Control | Pending |
| Governance Integration Tests | M-PRD-095 | D | P1 | Mentat | Pending |
| Dockerfile Health Check Hardening | M-PRD-096 | E | P1 | Mentat | Pending |

Phase 10 total: 10 PRDs.

---

## Dependency Graph

```
Wave 1 (P0 Safety):  M-PRD-087 (critical safety fixes)
                     M-PRD-088 (config validation)
                     M-PRD-089 (float sanitization)

Wave 2 (P1 Resilience): M-PRD-090 (configurable retry/CB)    ← depends on Phase 9 (retry/CB stable)
                        M-PRD-091 (randomized jitter)       ← depends on Phase 9 (retry/CB stable)
                        M-PRD-092 (resilience tests)        ← depends on Waves 1 & 2

Wave 3 (P1 Test Coverage): M-PRD-093 (page tests)            ← depends on Phase 8/9 (page stable)
                           M-PRD-094 (hook tests)            ← depends on Phase 8/9 (hooks stable)

Wave 4 (P1 Governance): M-PRD-095 (governance tests)        ← depends on Phase 7/8 (governance stable)

Wave 5 (P1 Deployment): M-PRD-096 (container health)        ← independent (new work)
```

---

## Track Overview

### Track A: Critical Safety Fixes (P0)

Focus: Eliminate three production safety vulnerabilities.

- **M-PRD-087: Critical Safety Fixes** (SSE panic → Result, unsafe counter → AtomicU32, unreachable!() → Err)
- **M-PRD-088: Config Validation** (bounds checks on 10+ numeric fields)
- **M-PRD-089: Float Sanitization** (is_finite() guards on all Mentat API f64 responses)

### Track B: Resilience Configurability (P1)

Focus: Enable operators to tune resilience without recompilation.

- **M-PRD-090: Configurable Retry & Circuit Breaker** (move constants to MlConfig)
- **M-PRD-091: Randomized Jitter** (prevent thundering herd with rand::thread_rng())
- **M-PRD-092: Resilience Integration Tests** (5 tests covering retry, CB, heartbeat, cache, validation)

### Track C: Test Coverage (P1)

Focus: Complete render and hook test coverage for UI.

- **M-PRD-093: Page Test Coverage Phase 2** (20+ new Vitest render tests)
- **M-PRD-094: Hook Test Coverage** (8 untested custom hooks)

### Track D: Governance Integration (P1)

Focus: Verify governance workflows work end-to-end.

- **M-PRD-095: Governance Integration Tests** (4 integration tests: promotion→audit, lineage, model-card, event-bridge)

### Track E: Container Deployment (P1)

Focus: Enable production containerized deployment.

- **M-PRD-096: Dockerfile Health Check Hardening** (production Dockerfile with enhanced /health endpoint)

---

## Cross-Repo Work Items

### Crank (6 PRDs)

| PRD | Item | Category | Repo |
|-----|------|----------|------|
| M-PRD-087 | Critical safety fixes (SSE, counter, exec algo) | Safety | crank |
| M-PRD-088 | Config validation (bounds checks) | Safety | crank |
| M-PRD-089 | Float sanitization (is_finite guards) | Safety | crank |
| M-PRD-090 | Configurable retry/CB (move to config) | Resilience | crank |
| M-PRD-091 | Randomized jitter (rand::thread_rng) | Resilience | crank |
| M-PRD-092 | Resilience integration tests | QA | crank |

### Crank-Control (2 PRDs)

| PRD | Item | Category | Repo |
|-----|------|----------|------|
| M-PRD-093 | Page test coverage (20+ tests) | QA | crank-control |
| M-PRD-094 | Hook test coverage (8 hooks) | QA | crank-control |

### Mentat (2 PRDs)

| PRD | Item | Category | Repo |
|-----|------|----------|------|
| M-PRD-095 | Governance integration tests (4 tests) | QA | mentat |
| M-PRD-096 | Dockerfile + /health endpoint | Infrastructure | mentat |

---

## Phase 10 Artifacts Summary

### Code Changes

| Category | Artifact | Repo | Description |
|----------|----------|------|-------------|
| Safety | SSE error handling | crank | Replace .expect() → Result in mentat_sse.rs |
| Safety | Promotion counter | crank | AtomicU32 in inference.rs |
| Safety | Exec algo error dispatch | crank | Result<_, ExecAlgoError> in exec_algos.rs |
| Validation | AppConfig::validate() | crank | Method with bounds checks on 10+ fields |
| Sanitization | is_finite() guards | crank | Guards in trading_loop.rs, exec_algos.rs, risk_metrics.rs |
| Config | MlConfig retry/CB fields | crank | max_retries, base_backoff_ms, max_backoff_s, etc. |
| Resilience | mentat_client.rs | crank | Read retry constants from config |
| Resilience | inference.rs | crank | Read circuit breaker constants from config |
| Resilience | Jitter randomization | crank | rand::thread_rng() in backoff calculation |
| Tests | Resilience integration tests | crank | 5 integration tests in tests/ |
| Tests | Page render tests | crank-control | 20+ .test.tsx files |
| Tests | Hook unit tests | crank-control | 8 .test.ts files |
| Tests | Governance integration tests | mentat | 4 integration tests in tests/ |
| Deployment | Dockerfile | mentat | Multi-stage image with HEALTHCHECK |
| Deployment | /health endpoint | mentat | Enhanced with DB, models, ONNX checks |

### Documentation

- `docs/config-bounds.md` or `docs/CONFIG.md` — Config validation bounds
- `docs/RESILIENCE.md` — Float sanitization fallback behavior
- `docs/TESTING.md` — Resilience test execution
- `docs/GOVERNANCE_TESTING.md` — Governance test suite
- `docs/DEPLOYMENT.md` — Dockerfile and container deployment

---

## Architectural Decisions

1. **P0 safety first** — Critical vulnerabilities (panics, race conditions, crashes) fixed before resilience tuning.
2. **Config-driven resilience** — Retry and circuit breaker constants moved to config, enabling operator tuning without recompilation.
3. **Comprehensive float validation** — All Mentat API f64 responses validated with is_finite() to prevent silent NaN/Infinity corruption.
4. **Integration testing focus** — Phase 10 emphasizes integration tests (resilience, governance, container health) to catch interactions.
5. **Containerized-first deployment** — Dockerfile with health checks enables Kubernetes and orchestration-ready deployment.
6. **Test coverage completion** — Page and hook tests bring UI coverage to 80%+, improving refactoring safety.

---

## Risk Register

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|-----------|
| Safety fixes introduce new bugs | Medium | High | Comprehensive unit tests; ThreadSanitizer; miri validation |
| Config validation too strict | Low | Medium | Trading team review of bounds; publish recommended settings |
| Float sanitization hides real errors | Medium | High | Telemetry tracking for all sanitization events; alert on >0 rate |
| Retry config mistakes cause cascading failures | Low | High | Config validation in AppConfig::validate(); runbook |
| Container health checks false positives | Medium | Medium | Generous timeout; distinguish transient vs permanent failures |
| Test coverage incomplete; integration tests miss interactions | Low | Medium | Code review of test scenarios; run tests 100x for flakiness |

---

## Success Metrics

- All 10 PRDs complete (M-PRD-087 through M-PRD-096)
- 0 panics from SSE, exec algo, or static mut counter in production
- 100% of numeric config fields validated on startup
- All Mentat API f64 responses guarded with is_finite()
- Retry/CB constants configurable via MlConfig
- 5 resilience integration tests passing consistently
- Page test coverage: 80%+ for all tested pages (20+ new tests)
- Hook test coverage: 100% for 8 custom hooks
- Governance workflows verified end-to-end (4 integration tests)
- Mentat containerized with health checks (DB, models, ONNX verified)

---

## Rollup Checklists

### PRD Completeness

- [x] M-PRD-087: Critical Safety Fixes (SSE, counter, exec algo)
- [x] M-PRD-088: Config Validation (bounds checks)
- [x] M-PRD-089: Float Sanitization (is_finite guards)
- [x] M-PRD-090: Configurable Retry & CB (move to config)
- [x] M-PRD-091: Randomized Jitter (prevent thundering herd)
- [x] M-PRD-092: Resilience Integration Tests (5 tests)
- [x] M-PRD-093: Page Test Coverage Phase 2 (20+ tests)
- [x] M-PRD-094: Hook Test Coverage (8 hooks)
- [x] M-PRD-095: Governance Integration Tests (4 tests)
- [x] M-PRD-096: Dockerfile Health Check (container deployment)

### PRDM1 Completeness

- [x] PRDM1-P0-PHASE-10-critical-safety-fixes
- [x] PRDM1-P0-PHASE-10-config-validation
- [x] PRDM1-P0-PHASE-10-float-sanitization
- [x] PRDM1-P1-PHASE-10-configurable-retry-circuit-breaker
- [x] PRDM1-P1-PHASE-10-randomized-jitter
- [x] PRDM1-P1-PHASE-10-resilience-integration-tests
- [x] PRDM1-P1-PHASE-10-page-test-coverage-phase2
- [x] PRDM1-P1-PHASE-10-hook-test-coverage
- [x] PRDM1-P1-PHASE-10-governance-integration-tests
- [x] PRDM1-P1-PHASE-10-dockerfile-health-check-hardening

### Next Phase (Phase 11) — Preliminary Outline

- **Observability:** Metrics/logging expansion for Phase 10 safety instrumentation
- **Registry & CI/CD:** Container image registry, automated image builds and deployments
- **Chaos Engineering:** Fault injection tests for resilience (network failures, DB outages, ONNX cache eviction)
- **Performance:** Latency profiling, bottleneck identification, optimization opportunities
- **Documentation:** Runbooks, operator guides, troubleshooting trees
