# PRDM1 — Quantitative Analysis Tools: Kelly, Tail Risk, Exec Algos

**PRD:** `PRD-P1-PHASE-8-crank-control-quantitative-tools-260304.md`
**Status:** Planned
**Last updated:** 2026-03-04

> PRDM1 covers three quantitative tool pages: Kelly sizing calculator, tail risk analyzer, and execution algorithm comparison.

---

## Milestone Goal

Implement three quantitative analysis tool pages in Crank-Control consuming Mentat's Phase 6 APIs.

---

## Tasks

- [ ] T1: Kelly calculator page (`/tools/kelly`) — input form (win probability, win/loss ratio, bankroll, max fraction), results display (Kelly, half-Kelly, quarter-Kelly)
- [ ] T2: Kelly ruin toggle — add ruin probability constraint, show ruin-adjusted sizing
- [ ] T3: Kelly interactive slider — adjust win probability, real-time Kelly fraction update, Kelly vs win probability curve chart
- [ ] T4: Tail risk page (`/tools/tail-risk`) — input (returns data paste/upload/select), CVaR at 95%/99%, VaR vs CVaR bar chart
- [ ] T5: Tail risk distribution — return distribution histogram with VaR/CVaR lines, stress test scenarios table
- [ ] T6: Exec algo comparison page (`/tools/exec-algos`) — input form (total size, Kyle's lambda, n_slices, volume profile)
- [ ] T7: Exec algo comparison table — TWAP vs VWAP vs Optimal Split (fill %, VWAP deviation, impact bps, cost), bar chart, winner recommendation
- [ ] T8: Optimal split detail — slice sizes chart, impact savings gauge
- [ ] T9: Export — results as JSON/PDF for all three pages
- [ ] T10: Tests — component tests for each page, input validation tests

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A (UI tools only)
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: Component tests for all 3 tool pages

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank-control] app/tools/kelly/page.tsx` | Kelly sizing calculator |
| `[crank-control] app/tools/tail-risk/page.tsx` | Tail risk analyzer |
| `[crank-control] app/tools/exec-algos/page.tsx` | Execution algorithm comparison |
| `[crank-control] tests/tools/` | Component tests |
