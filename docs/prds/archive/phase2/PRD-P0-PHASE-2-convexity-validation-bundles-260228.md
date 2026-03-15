# PRD — Mentat Convexity Validation Bundles (Gamma Proxy, Tails, Stress Windows)

**Doc ID:** M-PRD-CONVEX-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Draft
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- [repo: crank] Strategy PRD: convexity engine
- Depends on: PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md (bundle format)

---

## 1) Context / Problem

The convexity engine in Crank needs offline validation of its gamma proxy, skewness metrics, and crisis alpha performance. Mentat must produce a standardized bundle so validation results can be reviewed in Crank Control and compared across parameter sets.

---

## 2) Goals

Produce a standardized bundle validating the convexity engine:
- gamma proxy (quadratic term)
- skewness/tail metrics
- crisis alpha windows
- sensitivity to cost assumptions

---

## 3) Non-goals

- Convexity engine implementation (that lives in Crank)
- Real-time convexity monitoring (offline validation only)

---

## 4) Deliverables

- `convexity_metrics.json`
- `convexity_report.md`
- optional: `quantile_perf.json`

---

## 5) Interfaces / Contracts

- `convexity_metrics.json` — gamma_proxy, skew, kurtosis, tail_ratio, crisis_alpha by window
- `quantile_perf.json` — performance by return quantile bucket

---

## 6) Acceptance criteria

- Bundle includes dataset/config hashes and is reproducible.
- Bundle passes `validate_bundle` for the convexity type.

---

## 7) Risks / Open Questions

- Gamma proxy estimation method (quadratic regression vs finite differences) — document chosen method.
- Crisis window definition — need objective criteria (e.g., drawdown > X%).

---

## 8) Cross-Repo Work Items

- [repo: crank] Provide convexity engine parameters for validation input
- [repo: crank-control] Render convexity validation metrics and crisis alpha table
