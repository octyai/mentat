# PRDM1 — Feature Flag Cleanup: Dead Code Removal

**PRD:** `PRD-P2-PHASE-9-feature-flag-cleanup-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers audit of feature flags, cross-reference with code, removal of integration-heavy flag, and verification.

---

## Milestone Goal

Remove unused feature flag integration-heavy and any remaining dead feature flags from Cargo.toml and source code.

---

## Tasks

- [x] T1: Audit Cargo.toml; list all feature flags
  - Files: `Cargo.toml`
  - Tests: Grep [features] section
  - Pass/Fail: Pass

- [x] T2: Cross-reference each feature in src/ via grep
  - Files: src/
  - Tests: Grep for #[cfg(feature = "...")] and cfg!(feature)
  - Pass/Fail: Pass

- [x] T3: Identify integration-heavy flag as unused; document removal
  - Files: `Cargo.toml`
  - Tests: grep integration-heavy returns 0 post-removal
  - Pass/Fail: Pass

- [x] T4: Remove integration-heavy from Cargo.toml [features] section
  - Files: `Cargo.toml`
  - Tests: Build succeeds
  - Pass/Fail: Pass

- [x] T5: Remove any #[cfg(feature = "integration-heavy")] blocks from src/
  - Files: src/
  - Tests: grep returns 0 matches
  - Pass/Fail: Pass

- [x] T6: Verify no regressions; cargo build succeeds
  - Files: All
  - Tests: cargo build, cargo test
  - Pass/Fail: Pass

- [x] T7: Commit message documents dead flag removal
  - Files: git commit
  - Tests: Changelog updated
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass; 0 dead flags

---

## Artifacts

| File | Description |
|------|-------------|
| `Cargo.toml` | integration-heavy flag removed |
