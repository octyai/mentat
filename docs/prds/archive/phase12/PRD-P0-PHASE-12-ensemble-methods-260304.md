# PRD — Ensemble Methods

**Doc ID:** M-PRD-112
**Priority:** P0
**Phase scope:** Phase 12 — Track C (ML Research)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement stacking, weighted averaging, and majority voting ensemble methods with diversity metrics (disagreement rate, double-fault, Q-statistic), ONNX export for ensemble outputs, and BundleType.ENSEMBLE integration for artifact registry.

---

## Context

Mentat trains individual models (gradient boosted trees, logistic regression, temporal attention) for trading signal generation. Single models are brittle under regime changes. Ensemble methods combine multiple base models to improve robustness and reduce variance. The `src/mentat/training/ensemble.py` module already implements the ensemble classes and diversity metrics.

---

## Phase Scope

1. **StackingEnsemble:** Meta-learner (logistic regression) trained on base model predictions; cross-validated stacking to prevent leakage
2. **WeightedEnsemble:** Configurable per-model weights; weight optimization via grid search on validation set
3. **VotingEnsemble:** Majority vote for classification; mean for regression; soft voting with probability averaging
4. **Diversity metrics:** Disagreement rate, double-fault measure, Q-statistic between base model pairs; log diversity report
5. **ONNX export:** Export ensemble prediction logic as ONNX graph; input = concatenated base model outputs; output = ensemble prediction
6. **BundleType.ENSEMBLE:** Register ensemble bundles in artifact registry with base model references and diversity report

---

## Non-goals

- No boosting ensembles (AdaBoost, XGBoost are base models, not ensemble methods here)
- No dynamic ensemble selection at inference time
- No ensemble of ensembles (single level only)

---

## Interfaces / Contracts

**Ensemble API:**

| Class | Method | Description |
|-------|--------|-------------|
| StackingEnsemble | fit(base_predictions, labels) | Train meta-learner |
| StackingEnsemble | predict(base_predictions) | Ensemble prediction |
| WeightedEnsemble | fit(base_predictions, labels) | Optimize weights |
| WeightedEnsemble | predict(base_predictions) | Weighted average |
| VotingEnsemble | predict(base_predictions) | Majority/mean vote |

**Diversity metrics output:**

| Metric | Range | Interpretation |
|--------|-------|----------------|
| disagreement_rate | 0-1 | Higher = more diverse |
| double_fault | 0-1 | Lower = better diversity |
| q_statistic | -1 to 1 | Lower = more independent |

---

## Acceptance Criteria

- StackingEnsemble trains meta-learner on cross-validated base predictions
- WeightedEnsemble optimizes weights on validation set; weights sum to 1.0
- VotingEnsemble produces correct majority vote and mean predictions
- Diversity metrics computed for all base model pairs; logged in diversity report
- ONNX export produces valid graph; inference matches Python predictions within 1e-6
- BundleType.ENSEMBLE registered in artifact registry with base model references
- Unit tests for each ensemble method with synthetic data
- Integration test: train 3 base models, create ensemble, export ONNX, verify parity

---

## Risks

| Risk | Mitigation |
|------|------------|
| Stacking meta-learner overfits to base model errors | Cross-validated stacking; holdout validation |
| Low diversity base models provide no ensemble benefit | Diversity metrics gate ensemble creation; warn if Q > 0.5 |
| ONNX export fails for complex stacking logic | Simplify meta-learner to linear model for ONNX compatibility |

---

## Cross-Repo Work Items

- `[repo: mentat]` Ensemble methods in src/mentat/training/ensemble.py
- `[repo: mentat]` Diversity metrics in src/mentat/training/diversity.py
- `[repo: mentat]` ONNX export extension in src/mentat/export/
- `[repo: crank]` BundleType.ENSEMBLE ingestion support (if consuming ensemble ONNX)
