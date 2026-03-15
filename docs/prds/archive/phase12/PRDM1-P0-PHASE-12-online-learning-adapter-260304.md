# PRDM1 — Online Learning Adapter: Warm-Start & Drift Detection

**PRD:** `PRD-P0-PHASE-12-online-learning-adapter-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers warm-start model updates via partial_fit, concept drift detection (Page-Hinkley, ADWIN, KS-test), incremental model versioning, and automatic retraining triggers on detected drift.

---

## Milestone Goal

Enable incremental model updates without full retraining. Detect concept drift via three complementary algorithms (Page-Hinkley, ADWIN, KS-test). Create incremental model versions on each update. Trigger full retraining when drift is detected.

---

## Tasks

- [x] T1: Implement warm-start adapter with partial_fit
  - Files: `src/mentat/training/online.py`
  - Tests: Load existing model; partial_fit on new data; performance improves on recent data
  - Pass/Fail: Pass

- [x] T2: Implement Page-Hinkley drift detector
  - Files: `src/mentat/training/drift_triggers.py`
  - Tests: Detects mean-shift in synthetic error stream within 50 samples of shift
  - Pass/Fail: Pass

- [x] T3: Implement ADWIN drift detector
  - Files: `src/mentat/training/drift_triggers.py`
  - Tests: Variable window adapts correctly; detects distribution change
  - Pass/Fail: Pass

- [x] T4: Implement KS-test feature drift detector
  - Files: `src/mentat/training/drift_triggers.py`
  - Tests: Identifies drifted features with p-value < 0.05; no false positives on stable features
  - Pass/Fail: Pass

- [x] T5: Implement incremental model versioning
  - Files: `src/mentat/training/model_version.py`
  - Tests: Each partial_fit creates new version (v1.1, v1.2); lineage maintained
  - Pass/Fail: Pass

- [x] T6: Implement retraining trigger on drift detection
  - Files: `src/mentat/training/online.py`, `src/mentat/api/scheduler.py`
  - Tests: Governance event emitted on drift; scheduler notified for retraining
  - Pass/Fail: Pass

- [x] T7: Implement DriftResult aggregation (2/3 consensus)
  - Files: `src/mentat/training/online.py`
  - Tests: Retrain triggered only when 2+ detectors agree; single detector insufficient
  - Pass/Fail: Pass

- [x] T8: Unit and integration tests
  - Files: `tests/test_online_learning.py`
  - Tests: Train model, simulate drift, verify detection and version increment
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: Per-version performance metrics logged
- [x] export + ingestion validation: Incremental model versions compatible with existing ONNX export
- [x] parity test pass/fail: All tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/training/online.py` | OnlineLearningAdapter with warm-start and drift aggregation |
| `src/mentat/training/drift_triggers.py` | Page-Hinkley, ADWIN, KS-test drift detectors |
| `src/mentat/training/model_version.py` | Incremental model versioning with lineage |
| `tests/test_online_learning.py` | Unit and integration tests |
