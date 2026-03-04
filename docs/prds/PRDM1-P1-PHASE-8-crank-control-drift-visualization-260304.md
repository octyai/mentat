# PRDM1 — Strategy Drift Visualization: Charts, Gauges, Actions

**PRD:** `PRD-P1-PHASE-8-crank-control-drift-visualization-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers the interactive drift check page: Sharpe decay chart, signal aging IC, regime mismatch indicator, composite score gauge, and retraining request action.

---

## Milestone Goal

Implement strategy drift visualization page in Crank-Control with four chart components and retraining request integration.

---

## Tasks

- [x] T1: Drift check input form — returns/predictions array input (paste or CSV upload), optional regime labels, lookback window, "Run Check" button
- [x] T2: Sharpe decay chart — rolling Sharpe line chart, CUSUM change-point markers, color zones (green/yellow/red)
- [x] T3: Signal aging IC chart — rolling IC line chart with trend overlay, lag analysis at different horizons
- [x] T4: Regime mismatch indicator — gauge/dial (0-1), current vs training regime label, historical transitions timeline
- [x] T5: Composite score gauge — circular gauge (0-100), color coding (green/yellow/red), component breakdown, recommendation text
- [x] T6: "Request Retraining" action — button calls `POST /api/retraining/requests` when drift is critical
- [x] T7: Export results — JSON/CSV download of drift check results
- [x] T8: Tests — component tests for each visualization, API integration tests

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (UI visualization only)
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: Component tests for all 4 chart types

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank-control] app/strategy-drift/page.tsx` | Drift visualization page |
| `[crank-control] components/drift/` | Chart components (Sharpe, IC, regime, composite) |
| `[crank-control] tests/drift/` | Component tests |
