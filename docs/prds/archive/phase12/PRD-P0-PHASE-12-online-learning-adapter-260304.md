# PRD — Online Learning Adapter

**Doc ID:** M-PRD-114
**Priority:** P0
**Phase scope:** Phase 12 — Track C (ML Research)
**Status:** Complete
**Owner:** Mentat
**Platforms:** Mentat (Python API service)
**Last updated:** 2026-03-04

**Scope:** Implement an online learning adapter with warm-start model updates, concept drift detection (Page-Hinkley test, ADWIN windowing, KS-test), incremental model versioning, and automatic retraining triggers on detected drift.

---

## Context

Markets exhibit non-stationarity: feature distributions shift over time (concept drift). Models trained on historical data degrade as market regimes change. An online learning adapter enables incremental model updates on new data without full retraining, and detects concept drift to trigger retraining when incremental updates are insufficient.

The `src/mentat/training/online.py` module implements the OnlineLearningAdapter, and `src/mentat/training/drift_triggers.py` provides the drift detection algorithms.

---

## Phase Scope

1. **Warm-start adapter:** Load existing model weights; perform partial_fit on new data batches; configurable learning rate decay and batch size
2. **Page-Hinkley test:** Sequential drift detector for mean-shift in model error rate; configurable threshold and min_instances
3. **ADWIN (Adaptive Windowing):** Maintains variable-length window of recent errors; detects distribution change by comparing sub-windows; configurable delta parameter
4. **KS-test (Kolmogorov-Smirnov):** Compare feature distributions between training data and recent data; flag features with p-value < 0.05
5. **Incremental versioning:** Each partial_fit creates a new model version (v1.1, v1.2, ...); maintain version lineage and performance metrics per version
6. **Retraining trigger:** When drift detected, emit governance event; optionally trigger full retraining pipeline via scheduler

---

## Non-goals

- No real-time streaming updates (batch partial_fit only)
- No multi-model online selection (single model updates)
- No drift detection on output distribution (input/error drift only)

---

## Interfaces / Contracts

**OnlineLearningAdapter API:**

| Method | Signature | Description |
|--------|-----------|-------------|
| warm_start | `warm_start(model_path: str) -> Model` | Load existing model for incremental update |
| partial_fit | `partial_fit(X, y, batch_size) -> ModelVersion` | Incremental update; return new version |
| detect_drift | `detect_drift(errors, features) -> DriftResult` | Run all drift detectors |

**DriftResult schema:**

| Field | Type | Description |
|-------|------|-------------|
| page_hinkley | bool | Drift detected by PH test |
| adwin | bool | Drift detected by ADWIN |
| ks_features | list[str] | Features with significant KS drift |
| should_retrain | bool | Any detector triggered |
| confidence | float | Aggregate drift confidence 0-1 |

---

## Acceptance Criteria

- Warm-start loads model and performs partial_fit without full retraining
- Page-Hinkley detects mean-shift in synthetic error stream within 50 samples of shift
- ADWIN detects distribution change with correct window adaptation
- KS-test identifies drifted features with p-value < 0.05
- Incremental version created on each partial_fit; version lineage maintained
- Governance event emitted when drift detected
- Unit tests for each drift detector with synthetic drift scenarios
- Integration test: train model, simulate drift, verify detection and version increment

---

## Risks

| Risk | Mitigation |
|------|------------|
| Partial_fit causes catastrophic forgetting | Maintain validation set from original training; monitor degradation |
| Drift detectors too sensitive, trigger false retraining | Require 2/3 detectors to agree before triggering retrain |
| Version proliferation fills storage | Retention policy: keep last 10 incremental versions |

---

## Cross-Repo Work Items

- `[repo: mentat]` Online learning adapter in src/mentat/training/online.py
- `[repo: mentat]` Drift detection in src/mentat/training/drift_triggers.py
- `[repo: mentat]` Model versioning in src/mentat/training/model_version.py
- `[repo: mentat]` Retraining trigger integration in src/mentat/api/scheduler.py
