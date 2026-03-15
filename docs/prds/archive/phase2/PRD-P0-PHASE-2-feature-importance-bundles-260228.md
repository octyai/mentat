# PRD — Mentat Feature Importance Bundles (Time-Series CV, Stability, Per-Regime Tables)

**Doc ID:** M-PRD-FEATIMP-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Draft
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- [repo: crank] Feature importance PRD
- Depends on: PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md (bundle format)
- Depends on: PRD-P0-PHASE-2-regime-analytics-bundles-260228.md (per-regime tables need regime labels)

---

## 1) Context / Problem

Feature importance is currently computed per model (`features/importance.py`) and optionally included in the model bundle, but there is no dedicated bundle for comprehensive importance analysis across folds, regimes, and time periods. Crank Control needs a standardized bundle to render feature importance dashboards.

---

## 2) Goals

Standardize the outputs of the feature importance harness so UI can render:
- top-k features overall
- stability across folds
- per-regime importance tables

---

## 3) Non-goals

- Causal feature attribution (importance is correlational)
- Feature engineering recommendations (this PRD reports importance, not feature design)

---

## 4) Deliverables

- `feature_importance_bundle.json`
- `feature_importance_report.md`
- optional: `importance_tables.parquet`

---

## 5) Interfaces / Contracts

- `feature_importance_bundle.json` — top-k rankings, per-fold importance arrays, stability scores, per-regime breakdowns
- `importance_tables.parquet` — full importance matrix (feature x fold x regime)

---

## 6) Acceptance criteria

- Bundle includes schema hash and CV configuration.
- Bundle passes `validate_bundle` for the feature_importance type.

---

## 7) Risks / Open Questions

- Importance method varies by model type (coef vs tree importance vs permutation) — document which method per model.
- Stability metric definition — consider rank correlation across folds.

---

## 8) Cross-Repo Work Items

- [repo: crank-control] Render feature importance dashboard with top-k, stability, per-regime tables
