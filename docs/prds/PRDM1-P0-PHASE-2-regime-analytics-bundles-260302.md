# PRDM1 — Regime Analytics Bundles

**PRD:** PRD-P0-PHASE-2-regime-analytics-bundles-260228.md
**Milestone:** 1 of 1
**Last updated:** 2026-03-02

## Milestone goal

Wire existing regime analytics code (`labeling/regimes.py`, `export/regimes.py`, `features/indicators.py`) into the new `ArtifactBundle` format so that a single CLI command produces a complete, validated regime bundle consumable by Crank and Crank Control.

## Existing infrastructure (already done)

- `labeling/regimes.py` — `RegimeEvaluator` loads JSON rules, `label_dataframe()` applies rules with expression parsing (comparisons, ranges, trends)
- `export/regimes.py` — `extract_episodes()`, `compute_persistence_stats()`, `compute_transition_matrix()` (Laplace-smoothed), `export_regime_artifacts()` writes regime_stats.json + regime_examples.md
- `features/indicators.py` — computes RV_pctl, ADX, RSI, Hurst, BB_width, slopes, volume_z, drawdown for daily/4H data
- `evaluation/harness.py` — `run_evaluation()` orchestrates feature computation, regime labeling, stability/transition/economic metrics, writes evaluation_report.json
- `evaluation/metrics.py` — `label_stability()`, `transition_matrix_similarity()`, `economic_impact()`

## Tasks

- [x] **Task:** Add `regime_rules.json` export to `export/regimes.py` — serialize the regime definition rules used by `RegimeEvaluator` so Crank can reproduce labeling offline
  - Files: `src/mentat/export/regimes.py` (`export_regime_rules()`)
  - Tests: `tests/test_export_regimes.py` — round-trip: write rules JSON, load with RegimeEvaluator, labels match
  - Pass/Fail: Pass (2/2)

- [x] **Task:** Add `regime_labels.parquet` export to `export/regimes.py` — write labeled DataFrame (timestamp, regime_id, regime_name, plus indicator columns) to Parquet
  - Files: `src/mentat/export/regimes.py` (`export_regime_labels()`)
  - Tests: `tests/test_export_regimes.py` — Parquet readable, schema matches expected columns, row count matches input
  - Pass/Fail: Pass (2/2)

- [x] **Task:** Add `transition_matrix.json` export to `export/regimes.py` — write the Dirichlet-smoothed matrix with regime names as keys (currently computed but not persisted as standalone JSON)
  - Files: `src/mentat/export/regimes.py` (`export_transition_matrix()`)
  - Tests: `tests/test_export_regimes.py` — rows sum to ~1.0, all regimes present, deterministic with fixed input, regime names included
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `build_regime_bundle(data_path, definitions_path, output_dir)` that runs the full pipeline (load data → indicators → labeling → episodes → stats → transition matrix) and writes all artifacts using `BundleWriter` from artifact registry
  - Files: `src/mentat/export/regimes.py` (`build_regime_bundle()`)
  - Tests: `tests/test_export_regimes.py` — bundle directory contains all 6 expected files (regime_rules.json, regime_labels.parquet, regime_stats.json, transition_matrix.json, report.md, bundle.json); passes validate_bundle; metadata correct
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Generate `report.md` for regime bundle — human-readable summary with regime counts, episode stats table, transition matrix table, indicator thresholds used
  - Files: `src/mentat/export/regimes.py` (`generate_regime_report()`)
  - Tests: `tests/test_export_regimes.py` — report.md contains expected section headers, non-empty tables
  - Pass/Fail: Pass (2/2)

- [x] **Task:** Add CLI `mentat run-regime --data <path> --definitions <json> --output <dir>` that calls `build_regime_bundle`
  - Files: `src/mentat/cli.py`
  - Tests: manual — CLI subparser added, handler dispatches to build_regime_bundle
  - Pass/Fail: Pass

- [x] **Task:** Validate bundle using `validate_bundle` from artifact registry — regime bundle type requires regime_rules.json, regime_labels.parquet, regime_stats.json, transition_matrix.json
  - Files: `src/mentat/export/bundle_validator.py` (regime type already configured in artifact_schema.py REQUIRED_FILES)
  - Tests: `tests/test_export_regimes.py` — `test_build_regime_bundle_validates` confirms regime bundle passes validation
  - Pass/Fail: Pass (1/1)

- [x] **Task:** Parity test — load `regime_rules.json` in a fresh `RegimeEvaluator`, apply to same data, verify labels match original `regime_labels.parquet` exactly
  - Files: `tests/test_export_regimes.py` (`test_parity_labels_from_exported_rules`, `test_parity_labels_from_bundle`)
  - Tests: self — parity test passes (zero label differences on both exported rules and full bundle round-trip)
  - Pass/Fail: Pass (2/2)

## Bug fix

- Fixed `extract_episodes()` to handle DataFrames with `RangeIndex` (no named index). Previously failed with `KeyError` when index was not a named datetime column. Now falls back to `timestamp` column or integer row index.

## Test summary

- **14 new tests** in `tests/test_export_regimes.py`: all pass
- **133 total tests** (including all existing): all pass
- 0 regressions

## Definition of Done

- [x] `mentat run-regime` produces a complete regime bundle in ArtifactBundle format
- [x] Bundle passes `validate_bundle` for the regime type
- [x] Parity test confirms offline reproducibility from `regime_rules.json`
- [ ] Crank can load `regime_rules.json` and match labels on overlapping data (cross-repo; requires Crank integration)
