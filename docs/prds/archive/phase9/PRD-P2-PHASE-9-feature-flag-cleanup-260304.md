# PRD — Feature Flag Cleanup: Dead Code Removal

**Doc ID:** M-PRD-085
**Priority:** P2
**Phase scope:** Phase 9 — Track F
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Remove unused feature flag `integration-heavy = []` from Crank's `Cargo.toml`. Audit for any remaining dead feature flags and conditional compilation blocks that reference non-existent features.

---

## Context

Phases 1–8 accumulated feature flags for testing and integration scenarios. The `integration-heavy` flag was added for Phase 5 integration tests but is no longer used. Dead code in Cargo.toml and conditional blocks create confusion and maintenance burden. Phase 9 cleans up this debt.

---

## Phase Scope

1. **Cargo.toml audit:** Identify and list all feature flags
2. **Cross-reference:** Check src/ for references to each feature via `grep -rn "#\[cfg(feature` and `cfg!(feature`
3. **Remove:** Delete unused feature declarations and associated conditional blocks
4. **Verify:** No compilation errors; all tests pass

---

## Non-goals

- No changes to functionality (Mentat_kelly_enabled, mentat_tail_risk_enabled retained for Phase 9)
- No refactor of feature-gated code (if some features are in use, keep them)

---

## Interfaces / Contracts

None. Internal cleanup.

---

## Acceptance Criteria

- Cargo.toml has no dead feature flags
- grep for "integration-heavy" returns 0 matches in Cargo.toml and src/
- `cargo build` succeeds
- All tests pass

---

## Risks

| Risk | Mitigation |
|------|------------|
| Accidentally remove feature in use | Cross-reference before removal |

---

## Cross-Repo Work Items

- `[repo: crank]` Cargo.toml feature flag cleanup
