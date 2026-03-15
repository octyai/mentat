# PRDM1 — Page Test Coverage Phase 2: UI Render Tests

**PRD:** `PRD-P1-PHASE-10-page-test-coverage-phase2-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers implementation of 20+ Vitest render tests for untested Crank-Control pages (Dashboard, Copy Trading, Analytics, Backtest, Charts, Risk, Settings, Model Management, etc.), achieving 80%+ component coverage.

---

## Milestone Goal

Complete render test coverage for all major Crank-Control pages, ensuring UI components render correctly, handle user interactions, and display data and error states properly.

---

## Tasks

- [ ] T1: Audit src/app/pages/ and src/app/components/ for coverage < 80%
  - Files: Coverage report from `npm run test:coverage`
  - Tests: Manual review of coverage report
  - Pass/Fail: Untested pages identified; list of 20+ pages to test

- [ ] T2: Create Dashboard page render test
  - Files: `src/app/pages/Dashboard.test.tsx`
  - Tests: Render, verify widgets present, mock data displays, error state
  - Pass/Fail: Test passes; coverage for Dashboard > 80%

- [ ] T3: Create Copy Trading page render test
  - Files: `src/app/pages/CopyTrading.test.tsx`
  - Tests: Render position list, copy controls, status indicators; user click interactions
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T4: Create Analytics page render test
  - Files: `src/app/pages/Analytics.test.tsx`
  - Tests: Render charts, period selection, metric display; user period changes
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T5: Create Backtest page render test
  - Files: `src/app/pages/Backtest.test.tsx`
  - Tests: Render form, results table, equity curve; form submission, error handling
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T6: Create Charts page render test
  - Files: `src/app/pages/Charts.test.tsx`
  - Tests: Render candlestick/volume/indicator charts; interaction (zoom, pan)
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T7: Create Risk Metrics page render test
  - Files: `src/app/pages/RiskMetrics.test.tsx`
  - Tests: Render VaR, Sharpe, drawdown; data refresh
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T8: Create Settings page render test
  - Files: `src/app/pages/Settings.test.tsx`
  - Tests: Render form inputs, toggles; form submission, save behavior
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T9: Create Model Management page render test
  - Files: `src/app/pages/ModelManagement.test.tsx`
  - Tests: Render model list, upload form, version selector; file selection, upload
  - Pass/Fail: Test passes; coverage > 80%

- [ ] T10: Create remaining pages (4+ pages identified in T1)
  - Files: `src/app/pages/*.test.tsx` (multiple)
  - Tests: Each page render test: happy path, error state, loading state, interactions
  - Pass/Fail: All pages tested; coverage > 80% per page

- [ ] T11: Create shared component test suite (if untested)
  - Files: `src/app/components/*.test.tsx` (multiple)
  - Tests: Button, form input, chart, table, modal components
  - Pass/Fail: All shared components have render tests

- [ ] T12: Run full test suite; verify no flakiness
  - Files: All .test.tsx files
  - Tests: `npm run test:ui` runs 100x without failures
  - Pass/Fail: All tests pass consistently; <5s per file

- [ ] T13: Generate coverage report; verify 80%+ for all tested pages
  - Files: Coverage report from CI
  - Tests: Coverage review
  - Pass/Fail: Lines, branches, functions > 80% for all pages

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All 20+ page tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/app/pages/Dashboard.test.tsx` | Dashboard page render test |
| `src/app/pages/CopyTrading.test.tsx` | Copy Trading page render test |
| `src/app/pages/Analytics.test.tsx` | Analytics page render test |
| `src/app/pages/Backtest.test.tsx` | Backtest page render test |
| `src/app/pages/Charts.test.tsx` | Charts page render test |
| `src/app/pages/RiskMetrics.test.tsx` | Risk Metrics page render test |
| `src/app/pages/Settings.test.tsx` | Settings page render test |
| `src/app/pages/ModelManagement.test.tsx` | Model Management page render test |
| Additional .test.tsx files | Tests for remaining 4+ pages |
| Coverage report | Final coverage > 80% for all pages |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
