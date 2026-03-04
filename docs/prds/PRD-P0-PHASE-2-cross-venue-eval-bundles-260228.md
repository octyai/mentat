# PRD — Mentat Cross-Venue Evaluation Bundles (Overlay Economics + Staleness Sensitivity)

**Doc ID:** M-PRD-XVENUE-001
**Priority:** P0
**Phase scope:** Phase 2
**Status:** Complete
**Owner:** Mentat
**Last updated:** 2026-03-02

## Links

- [repo: crank] Cross-venue PRD
- Depends on: PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md (bundle format)

---

## 1) Context / Problem

Multi-venue deployment requires understanding how model predictions and strategy signals degrade across venues with different latency, fee structures, and liquidity profiles. Mentat must produce a standardized evaluation bundle that quantifies cross-venue economics and staleness sensitivity so deployment decisions are data-driven.

---

## 2) Goals

Standardize outputs for cross-venue overlay evaluation:
- predictive metrics by horizon
- economic simulation net of costs + latency
- staleness sensitivity sweeps

---

## 3) Non-goals

- Venue-specific data ingestion (venues provide data in common format)
- Live cross-venue routing decisions (offline evaluation only)

---

## 4) Deliverables

- `xvenue_metrics.json`
- `xvenue_report.md`
- optional: `predictions.parquet`

---

## 5) Interfaces / Contracts

- `xvenue_metrics.json` — per-venue metrics (Sharpe, PnL, hit rate) by horizon, fee schedule, latency assumption
- `predictions.parquet` — optional per-venue prediction series for detailed analysis

---

## 6) Acceptance criteria

- Bundle includes latency assumptions and fee schedule used.
- Bundle passes `validate_bundle` for the cross_venue type.

---

## 7) Risks / Open Questions

- Venue data availability — some venues may not have sufficient historical data for robust evaluation.
- Latency modeling — synthetic delay vs observed delay distributions.

---

## 8) Cross-Repo Work Items

- [repo: crank] Provide venue fee schedules and observed latency distributions as evaluation inputs
- [repo: crank-control] Display cross-venue comparison table and staleness sensitivity charts
