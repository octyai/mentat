# PRDM1 — Ensemble Methods: Stacking, Weighted, Voting & Diversity

**PRD:** `PRD-P0-PHASE-12-ensemble-methods-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers implementation of stacking, weighted averaging, and majority voting ensemble methods with diversity metrics (disagreement rate, double-fault, Q-statistic), ONNX export, and BundleType.ENSEMBLE artifact registration.

---

## Milestone Goal

Combine multiple base models into robust ensemble predictions. Stacking meta-learner, weighted averaging, and majority voting with diversity metrics to quantify base model independence. ONNX export enables ensemble inference in Crank.

---

## Tasks

- [x] T1: Implement StackingEnsemble with cross-validated meta-learner
  - Files: `src/mentat/training/ensemble.py`
  - Tests: Meta-learner trains on cross-validated base predictions; prevents leakage
  - Pass/Fail: Pass

- [x] T2: Implement WeightedEnsemble with weight optimization
  - Files: `src/mentat/training/ensemble.py`
  - Tests: Weights optimized on validation set; sum to 1.0; grid search convergence
  - Pass/Fail: Pass

- [x] T3: Implement VotingEnsemble (majority vote + mean)
  - Files: `src/mentat/training/ensemble.py`
  - Tests: Correct majority vote for classification; correct mean for regression
  - Pass/Fail: Pass

- [x] T4: Implement diversity metrics (disagreement, double-fault, Q-statistic)
  - Files: `src/mentat/training/diversity.py`
  - Tests: Metrics computed correctly for known base model pairs; range validation
  - Pass/Fail: Pass

- [x] T5: ONNX export for ensemble predictions
  - Files: `src/mentat/export/`
  - Tests: ONNX graph valid; inference matches Python predictions within 1e-6
  - Pass/Fail: Pass

- [x] T6: Register BundleType.ENSEMBLE in artifact registry
  - Files: `src/mentat/governance/`
  - Tests: Ensemble bundle registered with base model references and diversity report
  - Pass/Fail: Pass

- [x] T7: Unit tests for all ensemble methods
  - Files: `tests/test_ensemble.py`
  - Tests: Synthetic data tests for stacking, weighted, voting; edge cases
  - Pass/Fail: Pass

- [x] T8: Integration test: multi-model ensemble pipeline
  - Files: `tests/test_ensemble.py`
  - Tests: Train 3 base models, create ensemble, export ONNX, verify parity
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: Ensemble accuracy vs. individual models logged
- [x] export + ingestion validation: ONNX parity verified within 1e-6
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/training/ensemble.py` | Stacking, weighted, voting ensemble implementations |
| `src/mentat/training/diversity.py` | Disagreement rate, double-fault, Q-statistic metrics |
| `src/mentat/export/` | ONNX export extension for ensembles |
| `tests/test_ensemble.py` | Unit and integration tests |
