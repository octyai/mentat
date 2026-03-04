# PRDM1 — Volatility Transition Forecast Bundles

**PRD:** `PRD-P0-PHASE-2-volatility-transition-forecast-bundles-260228.md`
**Status:** Complete
**Last updated:** 2026-03-02

---

## Tasks

- [x] T1: `train_transition_model()` — train LogisticRegression/RF to predict next-period regime from (features, current_regime)
- [x] T2: `calibrate_and_predict()` — generate predictions DataFrame + calibration metrics (accuracy, Brier, ECE)
- [x] T3: `build_vol_transition_bundle()` — orchestrate train → predict → BundleWriter → validate
- [x] T4: Register `BundleType.VOL_TRANSITION` in artifact_schema + bundle_validator
- [x] T5: CLI `run-vol-transition` subcommand (parquet input with regime_id col + numeric features)
- [x] T6: Tests — model training, calibration metrics, bundle files, validation, model JSON structure

---

## Checklist

- [ ] dataset contract changes: N/A (consumes regime labels from regime analytics)
- [ ] feature contract changes: N/A (uses existing features + current_regime augmentation)
- [x] training + evaluation outputs: accuracy, brier_score, ece in vol_trans_model.json
- [x] export + ingestion validation: `validate_bundle()` passes for vol_transition type
- [x] parity test pass/fail: 6 tests, all pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/backtest/vol_transition.py` | Transition model training, calibration, bundle builder |
| `tests/test_vol_transition_bundle.py` | 6 tests |
| `src/mentat/cli.py` | `run-vol-transition` subcommand |

---

## Bundle contents

| File | Format | Description |
|------|--------|-------------|
| `bundle.json` | JSON | Standard bundle metadata |
| `report.md` | Markdown | Model info + calibration metrics |
| `vol_trans_model.json` | JSON | estimator, classes, feature_names, n_train, calibration |
| `predictions.parquet` | Parquet | current_regime, predicted_regime, actual_next_regime, transition_probability, correct |
