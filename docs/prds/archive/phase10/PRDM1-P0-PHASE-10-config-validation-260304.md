# PRDM1 — Config Validation: Bounds Checks on Numeric Fields

**PRD:** `PRD-P0-PHASE-10-config-validation-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers implementation of AppConfig::validate() method with bounds checks on 10+ numeric configuration fields (leverage, Kelly, CVaR, timeouts, retry params, cache size, book depth).

---

## Milestone Goal

Ensure all numeric config fields are validated on startup, preventing silent propagation of invalid values (negative leverage, zero Kelly fraction, infinite timeouts) into trading logic.

---

## Tasks

- [ ] T1: Define config bounds table (all numeric fields)
  - Files: `docs/config-bounds.md` or config module comments
  - Tests: Documentation review against trading team requirements
  - Pass/Fail: Bounds table complete; all 10+ fields documented

- [ ] T2: Implement AppConfig::validate() method skeleton
  - Files: `src/config.rs`
  - Tests: Unit test calls validate() on default config; returns Ok
  - Pass/Fail: Method exists; accepts self, returns Result

- [ ] T3: Add leverage validation (0.1–4.0)
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (1.0, 0.1, 4.0), invalid (-0.1, 0, 4.1, NaN)
  - Pass/Fail: All boundary cases handled correctly

- [ ] T4: Add Kelly fraction validation (0.01–1.0)
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (0.25, 0.01, 1.0), invalid (0, 0.009, 1.1)
  - Pass/Fail: Boundary cases correct

- [ ] T5: Add CVaR and vol threshold validation (0–100%)
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (5, 50, 100), invalid (-1, 101, NaN)
  - Pass/Fail: Percentage bounds enforced

- [ ] T6: Add timeout and backoff validation (ms/s ranges)
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (30s, 100ms), invalid (0, negative, >max)
  - Pass/Fail: All timeout fields validated

- [ ] T7: Add cache size and book depth validation
  - Files: `src/config.rs`
  - Tests: Unit tests: valid (1024MB, 1000 levels), invalid (0, negative)
  - Pass/Fail: Resource bounds enforced

- [ ] T8: Call validate() in main.rs immediately after config load
  - Files: `src/main.rs`
  - Tests: Integration test loads invalid config; startup panics with field name and error
  - Pass/Fail: Startup panic message contains field name, invalid value, valid range

- [ ] T9: Add comprehensive property-based tests (quickcheck)
  - Files: `tests/test_config_validation.rs`
  - Tests: Generate random configs; verify either validate passes or returns specific error
  - Pass/Fail: Property tests pass; no panics from validation

- [ ] T10: Document config bounds in README or wiki
  - Files: `docs/CONFIG.md` or README
  - Tests: Manual review; ensure examples show valid ranges
  - Pass/Fail: All bounds documented with rationale

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All config validation tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/config.rs` | AppConfig::validate() method with all bounds checks |
| `src/main.rs` | Call to validate() after config load |
| `tests/test_config_validation.rs` | Unit and property-based tests for all fields |
| `docs/CONFIG.md` | Configuration bounds documentation |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
