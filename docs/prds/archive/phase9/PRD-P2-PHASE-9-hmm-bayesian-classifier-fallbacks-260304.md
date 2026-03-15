# PRD — HMM & Bayesian Classifier Graceful Fallbacks

**Doc ID:** M-PRD-084
**Priority:** P2
**Phase scope:** Phase 9 — Track F
**Status:** Complete
**Owner:** Crank
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Replace `unimplemented!()` panics in `evaluation/classifier.rs` (GaussianHMMClassifier, BayesianFilterClassifier) with graceful fallback returns of RegimeClassification with `regime: None` and `confidence: 0.0`. Allow trading to continue without regime classification rather than crash on unimplemented branches.

---

## Context

Phase 6 added HMM and Bayesian classifiers to evaluation module but some code paths (e.g., edge cases in viterbi decoding, numerical stability issues) hit unimplemented!() panics. In production, these panics crash Crank. Phase 9 replaces panics with fallbacks returning "unknown regime" (None), allowing graceful degradation.

---

## Phase Scope

1. **GaussianHMMClassifier:** Replace unimplemented!() with return RegimeClassification { regime: None, confidence: 0.0 }
2. **BayesianFilterClassifier:** Same fallback pattern
3. **Viterbi decoding:** On numerical error, return None regime instead of panic
4. **Logging:** Warn level log when fallback triggered, including context (state, input)

---

## Non-goals

- No fix to underlying classifier logic (Phase 10+)
- No performance optimization
- No validation of fallback regime correctness

---

## Interfaces / Contracts

None. Internal classifier enhancement.

---

## Acceptance Criteria

- grep evaluation/classifier.rs for "unimplemented!()" returns 0 matches
- All classifier methods return RegimeClassification (never panic)
- Fallback returns regime: None, confidence: 0.0
- Warn log emitted on fallback with context
- Unit test: call classifier with edge case inputs; verify graceful return (no panic)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Fallback regime degrades trading decisions | Warn logged; optional feature flag to disable trading without regime |
| Silent fallback masks bugs | Logging makes fallbacks visible; monitor in production |

---

## Cross-Repo Work Items

- `[repo: crank]` Fallback logic in evaluation/classifier.rs
