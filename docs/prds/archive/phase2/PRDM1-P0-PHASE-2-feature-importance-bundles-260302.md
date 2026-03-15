# PRDM1 — Feature Importance Bundles

**PRD:** PRD-P0-PHASE-2-feature-importance-bundles-260228.md
**Milestone:** 1 of 1
**Last updated:** 2026-03-02

## Milestone goal

Build a dedicated feature importance bundle that computes per-fold importance via walk-forward CV, stability metrics (rank correlation across folds), and per-regime breakdowns. Output a validated `feature_importance` bundle consumable by Crank Control dashboards.

## Existing infrastructure (already done)

- `features/importance.py` — `compute_feature_importance(model, feature_names)` extracts |coef_|, tree importances, or MLP first-layer weights
- `labeling/splits.py` — `walk_forward_splits()` yields expanding-window train/val folds
- `training/trainer.py` — `train_model()` fits sklearn classifiers/regressors
- `export/bundle_writer.py` — `BundleWriter` writes artifact bundles with index
- `export/artifact_schema.py` — `BundleType.FEATURE_IMPORTANCE`, `REQUIRED_FILES` includes `feature_importance_bundle.json`

## Tasks

- [x] **Task:** Create `compute_fold_importances()` — expanding-window CV, train model per fold, extract importance per fold; return list of dicts
  - Files: `src/mentat/features/importance.py`
  - Tests: `tests/test_feature_importance_bundle.py` — returns N fold dicts, all feature names present, values >= 0
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `compute_importance_stability()` — Spearman rank correlation across folds; per-feature stability (1 - normalized rank std) and mean pairwise correlation
  - Files: `src/mentat/features/importance.py`
  - Tests: `tests/test_feature_importance_bundle.py` — scores in [0,1], identical folds → ~1.0, has required keys
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `compute_regime_importances()` — train model per regime subset, extract importance
  - Files: `src/mentat/features/importance.py`
  - Tests: `tests/test_feature_importance_bundle.py` — all regimes present, non-empty dicts
  - Pass/Fail: Pass (2/2)

- [x] **Task:** Create `build_feature_importance_bundle()` — full pipeline: load order-book data, compute features + labels, train overall model, fold importances, stability, optional per-regime, write via BundleWriter, validate
  - Files: `src/mentat/features/importance.py`
  - Tests: `tests/test_feature_importance_bundle.py` — bundle files present, passes validate_bundle, correct JSON keys
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Generate `report.md` — top-k features table, stability scores table, per-regime importance tables, method used
  - Files: `src/mentat/features/importance.py` (`generate_importance_report()`)
  - Tests: `tests/test_feature_importance_bundle.py` — report contains expected section headers
  - Pass/Fail: Pass (1/1)

- [x] **Task:** Add CLI `mentat run-feature-importance --data <path> --output <dir> [--model-type] [--estimator] [--n-folds] [--top-k] [--regime-definitions] [--is-daily] [--name] [--features]`
  - Files: `src/mentat/cli.py`
  - Tests: manual — CLI subparser added, handler dispatches to build_feature_importance_bundle
  - Pass/Fail: Pass

- [x] **Task:** Write integration tests — bundle validates, top-k rankings deterministic with fixed seed
  - Files: `tests/test_feature_importance_bundle.py`
  - Tests: self — deterministic test and validate test pass
  - Pass/Fail: Pass (1/1)

## Test summary

- **13 new tests** in `tests/test_feature_importance_bundle.py`: all pass
- **146 total tests** (including all existing): all pass
- 0 regressions

## Definition of Done

- [x] `mentat run-feature-importance` produces a validated feature_importance bundle
- [x] Bundle includes per-fold importances, stability scores, and optional per-regime breakdowns
- [x] `validate_bundle` passes for `feature_importance` type
- [x] Importance method documented in report.md
