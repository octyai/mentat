# PRD — Exec-Algos Page Interactive Algorithm Comparison

**Doc ID:** M-PRD-082
**Priority:** P1
**Phase scope:** Phase 9 — Track D
**Status:** Complete
**Owner:** Crank-Control
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Replace EmptyState placeholder in `app/tools/exec-algos/page.tsx` with interactive algorithm comparison UI. Accept trade size and market parameters (volatility, market impact coefficient) as inputs, call `POST /api/exec-algos/compare`, and display TWAP, VWAP, optimal-split results ranked by expected impact, with detailed breakdown per algorithm.

---

## Context

Phase 8 added exec-algos APIs (optimal-split, TWAP, VWAP comparison). Crank-Control has scaffolding but no UI. Phase 9 builds a tool that traders use to evaluate algorithms before live trading, showing side-by-side comparison of execution impact and slice counts.

---

## Phase Scope

1. **Input form:** Size (number), volatility (%), market impact coeff (bps)
2. **API call:** POST /api/exec-algos/compare with inputs
3. **Results table:** Algorithm name, slices, total impact (bps), expected cost, rank
4. **Detailed breakdown:** Expandable rows showing per-slice impact and timing
5. **Visualization:** Optional bar chart comparing impact across algorithms

---

## Non-goals

- No live market data ingestion (inputs are manual)
- No save/load of comparison history
- No custom algorithm builder

---

## Interfaces / Contracts

Consumes `POST /api/exec-algos/compare` (Phase 8 API).

---

## Acceptance Criteria

- Exec-algos page has input form with size, vol, market impact inputs
- Form submit calls `/api/exec-algos/compare`
- Results table shows ≥3 algorithms (TWAP, VWAP, optimal-split) ranked by impact
- Expandable detail rows show slice breakdown
- Timestamp and input echo displayed
- Integration test calls API with mock params; verifies render in 1s

---

## Risks

| Risk | Mitigation |
|------|------------|
| API latency spikes; form hangs | Add loading spinner; 10s timeout with error message |
| Input validation; bad numbers cause API error | Client-side min/max validation before submit |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Algorithm comparison UI in app/tools/exec-algos/page.tsx
