# PRD — Mentat Risk-of-Ruin Simulator Bundles (Curves + Scenarios)

**Doc ID:** M-PRD-RUIN-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Draft
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- [repo: crank] PRD: Probability of ruin and risk-of-ruin simulator
- Crank Control UI needs to render ruin curves and show constraints.
- Depends on: PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md (bundle format)

---

## 1) Context / Problem

Strategy sizing decisions require quantified risk-of-ruin estimates. The existing Monte Carlo bootstrap (`backtest/monte_carlo.py`) produces PnL/Sharpe percentiles but does not output a full ruin probability curve or scenario comparison bundle. Crank Control needs standardized ruin artifacts to display risk dashboards.

---

## 2) Goals

Provide a standardized set of artifacts:
- P(ruin) vs f curves
- scenario comparisons (baseline vs stress)
- recommended sizing bands for target p_ruin_max

---

## 3) Non-goals

- Real-time ruin probability updates (offline analysis only)
- Custom utility functions or risk-aversion parameters (fixed Kelly-like framework)

---

## 4) Deliverables (bundle)

- `ruin_curve.json`
- `scenario_bundle.json`
- `report.md`
- optional `drawdown_cdf.json`

---

## 5) Functional requirements

- FR-1: binary model simulator
- FR-2: empirical block bootstrap simulator
- FR-3: sensitivity sweeps
- FR-4: bundle writer using Artifact Registry PRD

---

## 6) Interfaces / Contracts

- `ruin_curve.json` — array of {fraction, p_ruin} for plotting P(ruin) vs position fraction
- `scenario_bundle.json` — array of named scenarios with parameters and ruin metrics
- `drawdown_cdf.json` — optional CDF of max drawdown distribution

---

## 7) Acceptance criteria

- Given the same seed/config/dataset, the bundle is identical.
- Bundle passes `validate_bundle` for the ruin type.

---

## 8) Risks / Open Questions

- Block bootstrap block length selection — sensitivity analysis needed.
- Binary model assumptions may be too simplistic for multi-outcome strategies.

---

## 9) Cross-Repo Work Items

- [repo: crank-control] Render ruin curves and scenario comparison in risk dashboard
- [repo: crank] Consume recommended sizing bands for position sizing constraints
