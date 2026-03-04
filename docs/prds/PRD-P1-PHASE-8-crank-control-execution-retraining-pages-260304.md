# PRD — Execution Metrics, Retraining Management & Promotion History (Crank-Control)

**Doc ID:** M-PRD-071
**Priority:** P1
**Phase scope:** Phase 8 — Track D
**Status:** Complete
**Owner:** Crank-Control (spec authored by Mentat)
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Specify three operational UI pages for Crank-Control: execution metrics dashboard, retraining request management (approve/reject), and promotion decision history.

---

## Context

Phase 4 (M-PRD-040) implemented execution ingestion and metrics APIs. Phase 6 (M-PRD-049–050) added retraining pipeline and promotion automation. Phase 8 (M-PRD-066) adds `POST /api/retraining/requests` for creating requests. Crank-Control needs UI pages to display execution quality metrics, manage retraining requests (approve/reject workflow), and view promotion decision history.

---

## Requirements

### Page 1: Execution Metrics Dashboard (`/execution-quality`)

1. **Data sources:**
   - `GET /api/execution/metrics/{model_id}` — live execution metrics
   - `GET /api/execution/timeline/{model_id}` — time series of metrics
   - `GET /api/execution/comparison/{model_id}` — live vs backtest comparison
2. **UI elements:**
   - Model selector dropdown
   - KPI cards: total trades, win rate, PnL, accuracy, live vs backtest delta
   - Time series chart: daily PnL, cumulative PnL, win rate over time
   - Comparison table: live metrics vs backtest metrics with delta column
   - Drift indicators: visual badges for drift severity

### Page 2: Retraining Request Management (`/retraining`)

1. **Data sources:**
   - `GET /api/retraining/requests?status=pending_approval` — pending requests
   - `GET /api/retraining/requests` — all requests
   - `POST /api/retraining/requests/{id}/approve` — approve
   - `POST /api/retraining/requests/{id}/reject` — reject
2. **UI elements:**
   - Table of requests with columns: Request ID, Model ID, Reason, Priority, Status, Created At
   - Status filter tabs: Pending, Approved, Rejected, Completed, Failed, All
   - Action buttons: Approve / Reject (only for pending_approval)
   - Confirmation dialog before approve/reject
   - Priority badge coloring (critical=red, high=orange, normal=blue, low=gray)

### Page 3: Promotion Decision History (`/promotion-history`)

1. **Data sources:**
   - `GET /api/promotion/history` — list of decisions
   - `GET /api/promotion/decisions/{decision_id}` — detail
   - `GET /api/governance/promotion-decisions` — governance persistence
2. **UI elements:**
   - Timeline view of promotion decisions
   - Each entry: champion vs challenger, action (promoted/rejected/rolled_back), metrics comparison
   - Click to expand: full metrics table, auto_promoted flag, decided_at timestamp
   - Filter by model_id

---

## Non-goals

- No execution trade ingestion from UI (trades flow from Crank → Mentat API).
- No retraining pipeline execution from UI (happens server-side on approve).
- No manual promotion trigger from UI (promotion is automated or API-driven).

---

## Interfaces / Contracts

All endpoints documented in API_CONTRACT.md. Key response shapes:

- Execution metrics: `{ model_id, total_trades, win_rate, net_pnl, accuracy, ... }`
- Retraining request: `{ request_id, model_id, strategy_id, reason, status, priority, created_at, ... }`
- Promotion decision: `{ decision_id, champion_id, challenger_id, action, auto_promoted, metrics, decided_at }`

---

## Acceptance Criteria

- Execution metrics dashboard shows live metrics with comparison to backtest
- Retraining page lists requests with working approve/reject workflow
- Promotion history page shows timeline of decisions
- All pages handle loading and error states
- Approve/reject actions require confirmation

---

## Risks

| Risk | Mitigation |
|------|------------|
| No execution data flowing yet (depends on Crank posting trades) | Show empty state with instructions |
| Approve action triggers retraining — needs guardrails | Confirmation dialog + approved_by audit field |
| Many promotion decisions over time | Pagination, date range filter |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Implement 3 operations pages
- `[repo: mentat]` APIs stable from Phase 4/6; M-PRD-066 adds create endpoint
- `[repo: crank]` Must post execution trades for metrics to populate
