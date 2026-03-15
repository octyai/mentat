# PRD — Config Unwrap Elimination

**Doc ID:** M-PRD-100
**Priority:** P0
**Phase scope:** Phase 11 — Track B
**Status:** Pending
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Audit and eliminate unsafe .unwrap() calls in config.rs by replacing with ? operator, .unwrap_or() with sensible defaults, and anyhow::Context for error context. Focus on production code paths; ensure all unsafe unwraps are documented or converted to safe patterns.

---

## Context

Audit found 52 unwrap calls total in config.rs. Production code mostly uses safe patterns (.unwrap_or() with defaults), but some raw .unwrap() calls exist in critical config parsing paths. These unwraps panic if config is malformed, causing unsafe startup failure. Phase 11 requires all production unwraps to be audited and safe.

---

## Phase Scope

1. **Audit all unwrap() calls:** Identify all raw .unwrap() in config.rs production code.
2. **Categorize unwraps:** Classify as safe (.unwrap_or with default), fixable (?), or documented-safe.
3. **Replace unsafe unwraps:** Convert raw .unwrap() in parsing paths to ? or .unwrap_or() with sensible defaults.
4. **Add error context:** Use anyhow::Context to provide descriptive error messages on parsing failure.
5. **Test malformed config:** Add test case with invalid config; verify graceful error handling.

---

## Non-goals

- No changes to config schema or supported settings
- No performance optimization of config loading
- No new config features

---

## Interfaces / Contracts

None. Internal config parsing safety.

---

## Acceptance Criteria

- Audit identifies all 52 unwrap calls; categorizes each as safe, converted, or documented
- Zero raw .unwrap() in production config parsing paths
- All .unwrap() converted to ? or .unwrap_or(default) in parsing hot paths
- Error messages use anyhow::Context for clarity
- Integration test loads malformed config; verifies graceful error and helpful error message

---

## Risks

| Risk | Mitigation |
|------|------------|
| .unwrap_or(default) masks config errors, leading to silent misconfiguration | Document which defaults are used; add telemetry for default-fallback frequency |
| Converting to ? changes error propagation behavior | Ensure caller handles Config errors properly |

---

## Cross-Repo Work Items

- `[repo: crank]` Config safety: unwrap elimination in config.rs
