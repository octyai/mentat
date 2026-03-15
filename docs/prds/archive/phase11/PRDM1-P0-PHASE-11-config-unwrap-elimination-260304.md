# PRDM1 — Config Unwrap Elimination: Safe Defaults & Error Context

**PRD:** `PRD-P0-PHASE-11-config-unwrap-elimination-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers audit and safe elimination of 52 unwrap calls in config.rs, converting raw .unwrap() to ? operator, .unwrap_or() with sensible defaults, and anyhow::Context for error clarity.

---

## Milestone Goal

Eliminate unsafe .unwrap() calls in config.rs production code paths. All parsing failures return descriptive anyhow::Result with context; no silent panics on malformed config.

---

## Tasks

- [ ] T1: Audit all unwrap() calls in config.rs
  - Files: `src/config.rs`
  - Tests: grep -rn "\.unwrap()" src/config.rs | tally and categorize
  - Pass/Fail: All 52 unwraps identified; spreadsheet with location, context, safety level

- [ ] T2: Categorize unwraps by safety level
  - Files: `src/config.rs`
  - Tests: Manual review; categorize each unwrap as safe/.unwrap_or(), fixable/?, or documented-safe
  - Pass/Fail: All 52 categorized; high-risk unwraps (parsing paths) flagged

- [ ] T3: Replace production unwraps with ? operator
  - Files: `src/config.rs`
  - Tests: Compile check; identify any changed error handling flow
  - Pass/Fail: Hot-path .unwrap() converted to ?; error propagation verified

- [ ] T4: Replace with .unwrap_or(default) where appropriate
  - Files: `src/config.rs`
  - Tests: Unit test each .unwrap_or(); verify default is sensible
  - Pass/Fail: All defaults tested; telemetry logs default usage

- [ ] T5: Add anyhow::Context for error messages
  - Files: `src/config.rs`
  - Tests: Trigger parse error; verify error message is descriptive
  - Pass/Fail: All parsing errors include context; error messages helpful

- [ ] T6: Test malformed config handling
  - Files: `tests/test_config_safety.rs`
  - Tests: Load invalid config (missing fields, bad types, out-of-range); verify graceful error
  - Pass/Fail: Malformed config returns anyhow::Error with context; no panic

- [ ] T7: Integration test config loading
  - Files: `tests/test_config_integration.rs`
  - Tests: Load real config; verify no panics; test config update path
  - Pass/Fail: Config loading and updates are panic-free

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All config parsing tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/config.rs` | Zero production .unwrap(); safe defaults and ? operator used |
| `tests/test_config_safety.rs` | Malformed config error handling test |
| `docs/config-unwrap-audit.csv` | Inventory of all 52 unwraps and replacements |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
