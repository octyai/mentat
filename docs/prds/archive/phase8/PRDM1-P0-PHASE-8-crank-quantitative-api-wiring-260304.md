# PRDM1 — Quantitative API Wiring: Kelly, CVaR, Exec-Algo Integration

**PRD:** `PRD-P0-PHASE-8-crank-quantitative-api-wiring-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers wiring three Mentat quantitative APIs into Crank's trading loop: Kelly criterion for position sizing (Phase 6), CVaR for risk limits (Phase 6), and optimal-split for order execution (Phase 8).

---

## Milestone Goal

Wire Kelly, CVaR, and optimal-split APIs into Crank's position sizing, risk management, and order execution modules with graceful fallbacks.

---

## Tasks

- [x] T1: Kelly sizing integration — `check_kelly_cap()` calls `POST /api/kelly/sizing`, uses `fractional_kelly` as cap (Phase 6)
- [x] T2: Kelly fallback — returns original qty when API unavailable (Phase 6)
- [x] T3: CVaR gating — `check_tail_risk_cvar()` calls `POST /api/tail-risk/cvar`, blocks trade when CVaR exceeds limit (Phase 6)
- [x] T4: CVaR fallback — allows trade when API unavailable (Phase 6)
- [x] T5: Optimal-split API method — `optimal_split()` calls `POST /api/exec-algos/optimal-split` in mentat_client.rs (Phase 8)
- [x] T6: Retraining create method — `create_retraining_request()` calls `POST /api/retraining/requests` (Phase 8)
- [x] T7: Request/response types — OptimalSplitRequest, OptimalSplitResponse, CreateRetrainingRequest, RetrainingRequestResponse
- [x] T8: Tests — 4 new serialization/deserialization tests for optimal-split and retraining create
- [x] T9: Run full test suite — 401 passed, 0 regressions

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (Crank-side wiring)
- [x] export + ingestion validation: API response parsing validated via serde tests
- [x] parity test pass/fail: 401 passed, 0 regressions

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank] src/mentat_client.rs` | optimal_split(), create_retraining_request(), 4 new types, 4 new tests |
| `[crank] src/execution_safeguards.rs` | check_kelly_cap(), check_tail_risk_cvar() (Phase 6, already wired) |

---

## Actual State (2026-03-15)

Kelly sizing and CVaR gating fully integrated in execution_safeguards.rs with float
sanitization and graceful fallbacks. Optimal-split has client stubs only (request/response
types + async method in mentat_client.rs) but is **not wired into the trading loop** —
no call site in executor.rs, no config fields, no slice execution logic.

See: PRD-P0-PHASE-13-cross-repo-completion-260315.md
