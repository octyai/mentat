# PRD — Config Validation

**Doc ID:** M-PRD-088
**Priority:** P0
**Phase scope:** Phase 10 — Track A
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Implement `AppConfig::validate()` method that enforces bounds checks on 10+ numeric configuration fields: leverage (0–4x), vol thresholds, Kelly fraction, CVaR limits, position sizing fractions, SSE heartbeat timeout, circuit breaker max consecutive failures, retry backoff bounds, ONNX cache size, and order book size limits.

---

## Context

Phase 9 introduced configurable parameters across multiple modules: leverage, Kelly sizing fractions, CVaR thresholds, retry backoff constants, circuit breaker limits, and ONNX cache size. Currently, these fields are read from config but never validated for sanity. Invalid config (e.g., leverage > 4x, negative timeouts, zero Kelly fractions) silently propagates, causing undefined behavior at runtime.

AppConfig needs a single validation method invoked on startup to catch config errors before trading begins.

---

## Phase Scope

1. **Define bounds:** Document safe ranges for all numeric fields (leverage 0.1–4.0, Kelly fraction 0.01–1.0, CVaR limit 0–100%, timeouts 1–60s, backoff 10–10000ms, max failures 1–100, cache size 1–10GB, order book 100–100000 levels)
2. **Implement AppConfig::validate():** Return Result<(), ConfigError> with detailed error messages for each invalid field
3. **Startup check:** Call validate() immediately after config load; panic with error message if validation fails
4. **Test coverage:** Unit tests for boundary cases (min, max, below, above, zero, negative)

---

## Non-goals

- No changes to config file format or schema
- No dynamic reconfiguration (validation happens once at startup)
- No warnings or soft validation (all checks are hard errors)

---

## Interfaces / Contracts

**Config boundaries (numeric fields):**

| Field | Min | Max | Default | Unit |
|-------|-----|-----|---------|------|
| leverage | 0.1 | 4.0 | 1.0 | ratio |
| kelly_fraction | 0.01 | 1.0 | 0.25 | ratio |
| cvar_limit | 0 | 100 | 5 | % |
| vol_threshold | 0 | 100 | 20 | % |
| position_size_fraction | 0.01 | 1.0 | 0.1 | ratio |
| sse_heartbeat_timeout_s | 1 | 60 | 30 | seconds |
| circuit_breaker_max_failures | 1 | 100 | 5 | count |
| retry_base_backoff_ms | 10 | 10000 | 100 | ms |
| retry_max_backoff_s | 1 | 300 | 60 | seconds |
| onnx_cache_size_mb | 1 | 10000 | 1024 | MB |
| order_book_depth | 100 | 100000 | 1000 | levels |

---

## Acceptance Criteria

- `AppConfig::validate()` method exists and is called in main.rs after config load
- All 10+ numeric fields have explicit bounds checks
- Invalid config panics with field name, invalid value, and valid range
- Unit test coverage: 100% of boundary conditions (min, max, -1, 0, above_max, float precision)
- Integration test loads invalid config file; startup fails before opening trading loop

---

## Risks

| Risk | Mitigation |
|------|------------|
| Bounds too strict, prevents valid edge cases | Run bounds through trading team; document rationale in comments |
| Validation logic has bugs, allows invalid config | Add property-based testing with quickcheck; fuzz with random configs |
| Panicking on startup is too aggressive | Telemetry captures all panic reasons; runbooks document remediation |

---

## Cross-Repo Work Items

- `[repo: crank]` AppConfig::validate() method with bounds checks on all numeric fields
