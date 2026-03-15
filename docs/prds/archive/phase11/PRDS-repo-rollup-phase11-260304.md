# PRDS — Phase 11 Repo Rollup (Mentat)

**Last updated:** 2026-03-04

---

## Overview

Phase 11 focuses on systematic error-handling improvement in Crank's critical trading paths, type safety in Mentat, and CI/CD + remaining test coverage in Crank-Control. Three-repo audit findings drive the scope: production `.unwrap()`/`.expect()` in Crank trading paths, missing type checking in Mentat, and untested hooks/pages + no CI in Crank-Control.

10 PRDs across 5 tracks covering Crank error handling (6 PRDs), Mentat type safety + cleanup (2 PRDs), and Crank-Control test coverage + CI (2 PRDs).

**Key findings from audit:**
- Crank production code has significantly fewer issues than raw grep counts suggest — most `.unwrap()`/`.expect()`/`panic!()` calls are in test code
- Production hotspots: metric initialization (`.unwrap()` on gauge/counter creation), SQL query handling, file I/O in logger, Arrow downcasts in backtest engine
- All `panic!()` calls in message_bus.rs and order_book.rs are test-only
- All `.expect("lock...")` calls in polymarket_copytrade.rs are test-only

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

---

## Milestones + status

| Milestone | PRD | Track | Priority | Owner | Status |
|-----------|-----|-------|----------|-------|--------|
| Copytrade Lock Safety | M-PRD-097 | A | P0 | Crank | Done |
| Message Bus Panic Elimination | M-PRD-098 | A | P0 | Crank | Done |
| Order Book Panic Elimination | M-PRD-099 | A | P0 | Crank | Done |
| Config Unwrap Elimination | M-PRD-100 | B | P0 | Crank | Done |
| Top-20 Unwrap Hotspots | M-PRD-101 | B | P0 | Crank | Done |
| Expect-to-Result Migration | M-PRD-102 | C | P1 | Crank | Done |
| Mypy Type Checking | M-PRD-103 | D | P1 | Mentat | Done |
| Dead Code Cleanup | M-PRD-104 | D | P1 | Mentat | Done |
| Remaining Test Coverage | M-PRD-105 | E | P1 | Crank-Control | Done |
| GitHub Actions CI Pipeline | M-PRD-106 | E | P1 | Crank-Control | Done |

Phase 11 total: 10 PRDs.

---

## Dependency Graph

```
Wave 1 (P0 — all independent, parallel):
  M-PRD-097  Copytrade Lock Safety        [independent]
  M-PRD-098  Message Bus Panic Elim       [independent]
  M-PRD-099  Order Book Panic Elim        [independent]
  M-PRD-100  Config Unwrap Elimination    [independent]

Wave 2 (P0-P1 — after Wave 1):
  M-PRD-101  Top-20 Unwrap Hotspots       [after 100 — config patterns established]
  M-PRD-102  Expect-to-Result Migration   [after 097 — copytrade patterns established]

Wave 3 (P1 — independent of Crank waves):
  M-PRD-103  Mentat Mypy                  [independent]
  M-PRD-104  Mentat Dead Code Cleanup     [independent]
  M-PRD-105  CC Remaining Test Coverage   [independent]
  M-PRD-106  CC GitHub Actions CI         [independent, but benefits from 105]
```

---

## Track Overview

### Track A: Crank Error Handling — Critical Path (P0)

Focus: Eliminate panics and unsafe lock patterns in trading-critical code.

- **M-PRD-097: Copytrade Lock Safety** (6 `.expect("lock...")` calls → graceful error handling)
- **M-PRD-098: Message Bus Panic Elimination** (4 `panic!()` calls in tests → proper assertions)
- **M-PRD-099: Order Book & Remaining Panic Elimination** (2 `panic!()` in tests + codebase audit)

### Track B: Crank Error Handling — Config & Parsing (P0)

Focus: Replace unsafe `.unwrap()` calls in production code paths.

- **M-PRD-100: Config Unwrap Elimination** (production config uses `.unwrap_or()` — document and verify)
- **M-PRD-101: Top-20 Unwrap Hotspots** (error_dispatcher.rs: 8, main.rs: 9, trade_engine.rs: 1)

### Track C: Crank Error Handling — Expect Audit (P1)

Focus: Convert hot-path `.expect()` to Result where appropriate.

- **M-PRD-102: Expect-to-Result Migration** (backtest_engine: 11, logger: 3, exchange_executor: 1, main.rs: 4)

### Track D: Mentat Type Safety (P1)

Focus: Enable static type checking for the API surface.

- **M-PRD-103: Mypy Type Checking** (strict mode on `src/mentat/api/`, type annotations for app.py)
- **M-PRD-104: Dead Code Cleanup** (remove empty src/loaders/, clean Dockerfile dev deps)

### Track E: Crank-Control CI/CD & Test Gaps (P1)

Focus: Complete test coverage and establish automated CI.

- **M-PRD-105: Remaining Test Coverage** (4 hooks + 1 page → 5 new test files)
- **M-PRD-106: GitHub Actions CI Pipeline** (lint + type-check + test + build on push/PR)

---

## Cross-Repo Work Items

### Crank (6 PRDs)

| PRD | Item | Category | Repo |
|-----|------|----------|------|
| M-PRD-097 | Copytrade lock safety | Error Handling | crank |
| M-PRD-098 | Message bus panic elimination | Error Handling | crank |
| M-PRD-099 | Order book panic elimination | Error Handling | crank |
| M-PRD-100 | Config unwrap elimination | Error Handling | crank |
| M-PRD-101 | Top-20 unwrap hotspots | Error Handling | crank |
| M-PRD-102 | Expect-to-Result migration | Error Handling | crank |

### Mentat (2 PRDs)

| PRD | Item | Category | Repo |
|-----|------|----------|------|
| M-PRD-103 | Mypy type checking | Type Safety | mentat |
| M-PRD-104 | Dead code cleanup | Code Quality | mentat |

### Crank-Control (2 PRDs)

| PRD | Item | Category | Repo |
|-----|------|----------|------|
| M-PRD-105 | Remaining test coverage (5 files) | QA | crank-control |
| M-PRD-106 | GitHub Actions CI pipeline | Infrastructure | crank-control |

---

## Audit Findings (Production Code Only)

### Crank Production `.unwrap()` Hotspots

| File | Count | Context |
|------|-------|---------|
| error_dispatcher.rs | 8 | Metric Counter/Gauge creation + registry.register() in Dispatcher::new() |
| main.rs | 9 | GaugeVec creation (6), SQL prepare/query_map (2), ws_api_url (1) |
| trade_engine.rs | 1 | tp_order_id.as_ref().unwrap() in SL/TP logging |

### Crank Production `.expect()` Hotspots

| File | Count | Context |
|------|-------|---------|
| backtest_engine.rs | 11 | Arrow type downcasts (fixed schema contract — acceptable) |
| main.rs | 4 | unpause_handle, book_feed assertions, initial_book |
| logger.rs | 3 | File I/O in log_position_pnl (converted to graceful) |
| exchange_executor.rs | 1 | HMAC key creation (init-time — acceptable) |

### Crank `panic!()` — All Test-Only

All 15 `panic!()` calls are inside `#[cfg(test)]` modules. Zero production panics.

---

## Phase 11 Artifacts Summary

### Code Changes

| Category | Artifact | Repo | Description |
|----------|----------|------|-------------|
| Error Handling | error_dispatcher.rs | crank | 8 `.unwrap()` → `.expect()` with descriptive messages |
| Error Handling | main.rs | crank | SQL unwraps → `match`, metric unwraps → `.expect()` |
| Error Handling | logger.rs | crank | 3 `.expect()` → graceful `if let Err(e)` logging |
| Error Handling | trade_engine.rs | crank | tp_order_id unwrap → use variable directly |
| Error Handling | exchange_executor.rs | crank | HMAC `.expect()` → descriptive message |
| Type Safety | pyproject.toml | mentat | `[tool.mypy]` strict config for `mentat.api` |
| Type Safety | app.py | mentat | Type annotations on all public functions |
| Dead Code | src/loaders/ | mentat | Removed empty directory |
| Dockerfile | Dockerfile | mentat | `.[dev]` → `.` (exclude dev deps from prod) |
| Tests | 4 hook test files | crank-control | useCachedPoll, useCrankAnalytics, useCrankOrders, usePagination |
| Tests | 1 page test file | crank-control | market-detail-page.test.tsx |
| CI/CD | .github/workflows/ci.yml | crank-control | lint + type-check + test + build on push/PR |

---

## Rollup Checklists

### PRD Completeness

- [x] M-PRD-097: Copytrade Lock Safety
- [x] M-PRD-098: Message Bus Panic Elimination
- [x] M-PRD-099: Order Book & Remaining Panic Elimination
- [x] M-PRD-100: Config Unwrap Elimination
- [x] M-PRD-101: Top-20 Unwrap Hotspots
- [x] M-PRD-102: Expect-to-Result Migration
- [x] M-PRD-103: Mypy Type Checking
- [x] M-PRD-104: Dead Code Cleanup
- [x] M-PRD-105: Remaining Test Coverage
- [x] M-PRD-106: GitHub Actions CI Pipeline

### PRDM1 Completeness

- [x] PRDM1-P0-PHASE-11-copytrade-lock-safety
- [x] PRDM1-P0-PHASE-11-message-bus-panic-elimination
- [x] PRDM1-P0-PHASE-11-order-book-panic-elimination
- [x] PRDM1-P0-PHASE-11-config-unwrap-elimination
- [x] PRDM1-P0-PHASE-11-top-20-unwrap-hotspots
- [x] PRDM1-P1-PHASE-11-expect-to-result-migration
- [x] PRDM1-P1-PHASE-11-mypy-type-checking
- [x] PRDM1-P1-PHASE-11-dead-code-cleanup
- [x] PRDM1-P1-PHASE-11-remaining-test-coverage
- [x] PRDM1-P1-PHASE-11-github-actions-ci-pipeline
