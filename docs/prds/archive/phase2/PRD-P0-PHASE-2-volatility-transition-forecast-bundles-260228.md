# PRD — Mentat Volatility Transition Forecast Bundles (Models, Calibration, Predictions)

**Doc ID:** M-PRD-VOLTRANS-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Complete
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- [repo: crank] Volatility transition PRD
- Depends on: PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md (bundle format)
- Depends on: PRD-P0-PHASE-2-regime-analytics-bundles-260228.md (regime labels as training targets)

---

## 1) Context / Problem

Regime-aware strategies in Crank need forward-looking volatility transition probabilities to adjust positioning before regime changes. Mentat must train, calibrate, and export a transition forecast model with standardized artifacts for Crank consumption and Crank Control visualization.

---

## 2) Goals

Provide a standardized bundle for volatility transition forecasting:
- model artifact metadata
- calibration metrics (Brier, ECE)
- predictions series for UI plotting

---

## 3) Non-goals

- Real-time inference (Crank handles that with the exported model)
- Multi-step-ahead forecasting (single-step transition probability only for V1)

---

## 4) Deliverables

- `vol_trans_model.json`
- `predictions.parquet`
- `vol_trans_report.md`

---

## 5) Interfaces / Contracts

- `vol_trans_model.json` — model type, hyperparameters, calibration method, training range, feature list
- `predictions.parquet` — columns: timestamp, current_regime, predicted_regime, transition_probability, calibrated_probability

---

## 6) Acceptance criteria

- Bundle includes training range and calibration method.
- Bundle passes `validate_bundle` for the vol_transition type.
- Calibration metrics (Brier score, ECE) documented in report.

---

## 7) Risks / Open Questions

- Calibration dataset size — Platt scaling needs sufficient held-out samples per regime pair.
- Regime label stability affects training targets — changes upstream ripple here.

---

## 8) Cross-Repo Work Items

- [repo: crank] Consume transition probabilities for regime-aware position adjustment
- [repo: crank-control] Plot transition probability time series and calibration curves
