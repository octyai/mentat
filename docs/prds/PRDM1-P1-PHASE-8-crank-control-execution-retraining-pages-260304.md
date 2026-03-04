# PRDM1 — Execution Metrics, Retraining Management & Promotion History Pages

**PRD:** `PRD-P1-PHASE-8-crank-control-execution-retraining-pages-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers three Crank-Control operations pages: execution metrics dashboard, retraining approve/reject UI, and promotion decision history timeline.

---

## Milestone Goal

Implement three operational UI pages in Crank-Control for execution monitoring, retraining management, and promotion history.

---

## Tasks

- [x] T1: Execution metrics dashboard (`/execution-quality`) — model selector, KPI cards (trades, win rate, PnL, accuracy)
- [x] T2: Execution time series chart — daily/cumulative PnL, win rate over time
- [x] T3: Live vs backtest comparison table — metrics delta column, drift severity badges
- [x] T4: Retraining management page (`/retraining`) — request table with status filter tabs (Pending, Approved, Rejected, Completed, Failed, All)
- [x] T5: Approve/reject workflow — action buttons for pending_approval requests, confirmation dialog, approved_by field
- [x] T6: Priority badge coloring — critical=red, high=orange, normal=blue, low=gray
- [x] T7: Promotion history page (`/promotion-history`) — timeline view of decisions, champion vs challenger, action, metrics comparison
- [x] T8: Promotion detail expansion — full metrics table, auto_promoted flag, decided_at, model_id filter
- [x] T9: Tests — component tests for each page, workflow tests for approve/reject

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A (UI pages only)
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: Component and workflow tests

---

## Artifacts

| File | Description |
|------|-------------|
| `[crank-control] app/execution-quality/page.tsx` | Execution metrics dashboard |
| `[crank-control] app/retraining/page.tsx` | Retraining request management |
| `[crank-control] app/promotion-history/page.tsx` | Promotion decision history |
| `[crank-control] tests/operations/` | Component and workflow tests |
