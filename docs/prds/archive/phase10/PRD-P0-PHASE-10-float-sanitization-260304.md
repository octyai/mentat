# PRD — Float Sanitization

**Doc ID:** M-PRD-089
**Priority:** P0
**Phase scope:** Phase 10 — Track A
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Add `is_finite()` guards on all f64 values received from Mentat API responses (Kelly sizing, CVaR risk metrics, exec algo sizing) before using them in trading math. Prevents NaN/Infinity from corrupting position calculations, PnL tracking, and risk metrics.

---

## Context

Phase 8 and Phase 9 wired Kelly sizing, CVaR metrics, and exec algo results into the trading loop. These values come from Mentat (ONNX inference, Kelly calculation API, CVaR analytics). If Mentat returns NaN, Infinity, or subnormal floats due to numerical issues, these propagate directly into position sizing and PnL calculations, silently producing incorrect trades.

All f64 values from external APIs must be validated as finite (not NaN, not Infinity) before use.

---

## Phase Scope

1. **Identify all Mentat API response fields:** Kelly sizing output, CVaR limit, exec algo sizing, vol forecasts, correlation matrix elements
2. **Add is_finite() checks:** For each f64, assert is_finite() before use; log and fallback to safe default if invalid
3. **Safe defaults:** Define fallback values for each metric (Kelly → 0.01, CVaR → worst-case limit, exec algo → 0.0 size)
4. **Telemetry:** Log all sanitization events (sanitize_kelly_nan, sanitize_cvar_inf, etc.) for monitoring

---

## Non-goals

- No changes to Mentat's calculation logic (assumes Mentat returns valid floats in normal cases)
- No change to trading strategy itself (only safety guards)
- No new APIs or contracts

---

## Interfaces / Contracts

**Mentat API response contracts (f64 fields requiring is_finite() checks):**

| API | Field | Safe Default | Reason |
|-----|-------|--------------|--------|
| Kelly sizing | kelly_fraction | 0.01 | Conservative fraction if NaN |
| CVaR analytics | cvar_limit | 0.01 | Worst-case limit if Infinity |
| Exec algo | position_size | 0.0 | No sizing if invalid |
| Vol forecast | volatility | 0.20 | Historical average if NaN |
| Correlation matrix | correlation[i][j] | 0.0 | Assume no correlation if invalid |

---

## Acceptance Criteria

- `grep -rn "kelly.*is_finite" src/trading_loop.rs` shows guard for Kelly usage
- `grep -rn "cvar.*is_finite" src/trading_loop.rs` shows guard for CVaR usage
- `grep -rn "exec_algo.*is_finite" src/exec_algos.rs` shows guard before position sizing
- Unit test: Create mock Mentat response with NaN Kelly; trading loop logs sanitization and falls back to 0.01
- Unit test: Create mock Mentat response with Infinity CVaR; trading loop logs sanitization and uses default limit
- Integration test: Verify telemetry emits sanitization_event for each invalid float received
- No trading decision made with NaN/Infinity value (all guarded)

---

## Risks

| Risk | Mitigation |
|------|------------|
| is_finite() checks miss edge cases (subnormal, denormal) | Use f64::is_normal() || f64::is_zero() for stricter checks if needed |
| Telemetry not reliable; silent NaN propagates | Treat sanitization_event as WARN level; alert on rate >0 |
| Fallback defaults wrong, cause repeated bad trades | Backtest with injected NaN/Inf; verify fallback recovery |

---

## Cross-Repo Work Items

- `[repo: crank]` is_finite() guards on all Mentat API f64 responses in trading_loop.rs, exec_algos.rs, risk_metrics.rs
