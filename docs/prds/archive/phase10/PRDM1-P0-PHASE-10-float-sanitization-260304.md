# PRDM1 — Float Sanitization: is_finite() Guards on API Responses

**PRD:** `PRD-P0-PHASE-10-float-sanitization-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers implementation of is_finite() guards on all f64 values from Mentat APIs (Kelly sizing, CVaR, exec algo results) to prevent NaN/Infinity from corrupting trading math.

---

## Milestone Goal

Eliminate risk of NaN/Infinity from Mentat APIs propagating into position sizing, PnL tracking, and risk metrics calculations. All f64 API responses must be validated before use.

---

## Tasks

- [ ] T1: Identify all Mentat API response f64 fields
  - Files: `src/mentat_client.rs`, `src/api_contracts.rs` (or similar)
  - Tests: Code review identifying all f64 fields in response structs
  - Pass/Fail: Complete list of fields requiring is_finite() checks

- [ ] T2: Define safe defaults for each metric
  - Files: `src/constants.rs` or config module
  - Tests: Documentation review; defaults verified against trading strategy
  - Pass/Fail: All metrics have defined fallbacks (Kelly→0.01, CVaR→worst-case, etc.)

- [ ] T3: Implement is_finite() check for Kelly sizing
  - Files: `src/trading_loop.rs`, `src/kelly_sizing.rs`
  - Tests: Unit test with NaN Kelly; verify fallback to 0.01 and telemetry logged
  - Pass/Fail: Kelly guard added; telemetry event sanitize_kelly_nan emitted

- [ ] T4: Implement is_finite() check for CVaR metrics
  - Files: `src/trading_loop.rs`, `src/risk_metrics.rs`
  - Tests: Unit test with Infinity CVaR; verify fallback and telemetry
  - Pass/Fail: CVaR guard added; sanitize_cvar_inf logged

- [ ] T5: Implement is_finite() check for exec algo sizing
  - Files: `src/exec_algos.rs`
  - Tests: Unit test with NaN position size; verify fallback to 0.0 and telemetry
  - Pass/Fail: Exec algo guard added; sanitize_exec_algo_nan logged

- [ ] T6: Implement is_finite() check for vol forecasts and correlation matrix
  - Files: `src/portfolio_optimization.rs`, `src/correlation.rs`
  - Tests: Unit tests for vol NaN, correlation Infinity
  - Pass/Fail: All forecasts and correlations guarded

- [ ] T7: Add telemetry tracking for sanitization events
  - Files: `src/telemetry.rs` or metrics module
  - Tests: Integration test triggers sanitization events; verifies telemetry emitted
  - Pass/Fail: All sanitization events tracked and queryable

- [ ] T8: Create integration test: inject NaN/Inf into Mentat mock, verify trading loop recovers
  - Files: `tests/test_float_sanitization.rs`
  - Tests: Mock Mentat returning NaN Kelly, Inf CVaR; trading loop makes safe decision with fallback
  - Pass/Fail: No panics; fallback values used; telemetry recorded

- [ ] T9: Add documentation of fallback behavior
  - Files: `docs/RESILIENCE.md` or README
  - Tests: Manual review; fallback rationale documented
  - Pass/Fail: Operators understand what happens when NaN is received

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All float sanitization tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/trading_loop.rs` | is_finite() guards for Kelly and CVaR |
| `src/exec_algos.rs` | is_finite() guard for position sizing |
| `src/risk_metrics.rs` | is_finite() guards for vol/correlation |
| `src/telemetry.rs` | Sanitization event tracking |
| `tests/test_float_sanitization.rs` | Integration test for NaN/Inf handling |
| `docs/RESILIENCE.md` | Fallback behavior documentation |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
