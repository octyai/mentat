# PRD — Mentat Regime Analytics Bundles (Labels, Episodes, Transition Matrices)

**Doc ID:** M-PRD-REGIME-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Draft
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- [repo: crank] PRD: BTC regime persistence and transition matrix
- Control-plane UI: Regime monitoring and transition UI depends on exported stats.
- Depends on: PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md (bundle format)

## Milestones

- [PRDM1-P0-PHASE-2-regime-analytics-bundles-260302.md](PRDM1-P0-PHASE-2-regime-analytics-bundles-260302.md)

---

## 1) Context / Problem

Crank and Crank Control need regime labels, episode statistics, and transition matrices from Mentat to power regime-aware strategies and monitoring dashboards. The underlying computations exist (`labeling/regimes.py`, `export/regimes.py`, `features/indicators.py`) but are not packaged into a standardized, validated bundle that Crank can consume deterministically.

---

## 2) Goals

Produce regime artifacts used by Crank and UI:
- deterministic labels for 1D/4H
- episode statistics
- transition matrices (smoothed)
- example regime episodes list

---

## 3) Non-goals

- Online/streaming regime detection (this is offline batch analysis)
- Regime prediction (this PRD covers labeling and statistics, not forecasting — see vol-transition PRD)
- Custom regime definitions via UI (definitions come from JSON config files)

---

## 4) Deliverables (bundle)

- `regime_rules.json`
- `regime_labels.parquet`
- `regime_stats.json`
- `transition_matrix.json`
- `report.md`

---

## 5) Functional requirements

- FR-1: deterministic indicator computations (RV_pctl, ADX, Hurst, slopes)
- FR-2: episode extraction + sojourn stats
- FR-3: Dirichlet-smoothed transition matrix
- FR-4: bundle writer using Artifact Registry PRD

---

## 6) Interfaces / Contracts

- `regime_rules.json` — serialized rule definitions that `RegimeEvaluator` can load for parity
- `regime_labels.parquet` — columns: timestamp, regime_id, regime_name, plus indicator columns
- `transition_matrix.json` — regime-to-regime probabilities, rows sum to ~1.0
- `regime_stats.json` — per-regime episode count, duration stats (mean, median, min, max, percentiles)

---

## 7) Acceptance criteria

- Crank can load `regime_rules.json` and match labels offline vs online on overlapping data.
- Bundle passes `validate_bundle` for the regime type.
- Parity test: fresh `RegimeEvaluator` + same data produces identical labels.

---

## 8) Risks / Open Questions

- Indicator library determinism across numpy/pandas versions — pin versions or document known ranges.
- Hurst exponent computation can be numerically unstable for short series — document minimum data requirement.

---

## 9) Cross-Repo Work Items

- [repo: crank] Load `regime_rules.json` and reproduce labels in Rust for online use
- [repo: crank-control] Display regime stats and transition matrix in monitoring dashboard
