# PRDM1 — HMM & Bayesian Classifier: Graceful Fallback Returns

**PRD:** `PRD-P2-PHASE-9-hmm-bayesian-classifier-fallbacks-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers replacement of unimplemented!() with graceful RegimeClassification returns and fallback logging.

---

## Milestone Goal

Replace all unimplemented!() panics with graceful fallbacks returning regime: None, allowing trading to continue without regime classification.

---

## Tasks

- [x] T1: Audit evaluation/classifier.rs for unimplemented!() panics
  - Files: `src/evaluation/classifier.rs`
  - Tests: grep returns all instances
  - Pass/Fail: Pass

- [x] T2: Replace GaussianHMMClassifier unimplemented!() with return RegimeClassification { regime: None, confidence: 0.0 }
  - Files: `src/evaluation/classifier.rs` (GaussianHMMClassifier impl)
  - Tests: Method calls no longer panic
  - Pass/Fail: Pass

- [x] T3: Replace BayesianFilterClassifier unimplemented!() with graceful returns
  - Files: `src/evaluation/classifier.rs` (BayesianFilterClassifier impl)
  - Tests: Method calls return cleanly
  - Pass/Fail: Pass

- [x] T4: Replace viterbi decoding panic with None regime return
  - Files: `src/evaluation/classifier.rs` (viterbi function)
  - Tests: Numerical errors return None, don't panic
  - Pass/Fail: Pass

- [x] T5: Add warn-level logging on fallback with context (state, input)
  - Files: `src/evaluation/classifier.rs`
  - Tests: grep logs for "classifier fallback"
  - Pass/Fail: Pass

- [x] T6: Unit test: call classifiers with edge case inputs; verify graceful return
  - Files: `tests/test_classifier_fallback.rs`
  - Tests: No panic; regex regime returned
  - Pass/Fail: Pass

- [x] T7: Integration test: trading loop with fallback regime; verify no crash
  - Files: `tests/test_trading_with_fallback.rs`
  - Tests: Trade execution continues despite fallback regime
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass; 0 panics

---

## Artifacts

| File | Description |
|------|-------------|
| `src/evaluation/classifier.rs` | Fallback returns instead of panics |
| `tests/test_classifier_fallback.rs` | Unit tests for graceful handling |
| `tests/test_trading_with_fallback.rs` | Integration test for trading with fallback |
