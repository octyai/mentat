# PRDM1: Training Pipeline + Evaluation (M-PRD-034)

**Milestone goal:** Build the training data collection, extended feature computation, LightGBM training, calibration, and evaluation pipeline.

## Tasks

- [x] **T1:** `collect_weak_labels()` from bundles + `load_manual_overrides()`. Files: `src/mentat/polymarket/training_data.py` (new). Tests: 5. Pass.
- [x] **T2:** `compute_extended_leader_features()` (trade buckets, PnL quantiles, session entropy). Files: `src/mentat/polymarket/extended_features.py` (new). Tests: 2. Pass.
- [x] **T3:** `train_leader_classifier()` — LightGBM multiclass, stratified k-fold. Files: `src/mentat/polymarket/leader_model.py` (new). Tests: 2. Pass.
- [x] **T4:** `calibrate_leader_model()` — Platt scaling per class. Files: `src/mentat/polymarket/leader_model.py`. Tests: 1. Pass.
- [x] **T5:** `evaluate_leader_model()` — precision/recall/F1, confusion matrix. Files: `src/mentat/polymarket/leader_model.py`. Tests: 2. Pass.
- [x] **T6:** `compare_to_heuristic()` — accuracy delta. Files: `src/mentat/polymarket/leader_model.py`. Tests: 1. Pass.
- [x] **T7:** Add `lightgbm>=4.0` dependency. Files: `pyproject.toml`, `requirements.txt`. Tests: N/A. Pass.

## Definition of Done

All 7 tasks complete, 14 tests passing in `tests/test_leader_ml.py`, no regressions.
