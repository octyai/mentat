# PRD — Page Test Coverage Phase 2

**Doc ID:** M-PRD-093
**Priority:** P1
**Phase scope:** Phase 10 — Track C
**Status:** Pending
**Owner:** Crank-Control
**Platforms:** Crank-Control (TypeScript/React UI)
**Last updated:** 2026-03-04

**Scope:** Implement 20+ new Vitest render tests for remaining untested Crank-Control pages (Dashboard, Copy Trading, Analytics, Backtest, Charts, Risk Metrics, Settings, Model Management, etc.), achieving 80%+ component test coverage.

---

## Context

Phase 8 and Phase 9 focused on page implementation and initial test coverage (M-PRD-083). Phase 10 continues coverage for pages that may have been skipped in Phase 9 or require deeper test scenarios. Many pages exist but lack render tests, event handlers, and error state coverage.

---

## Phase Scope

1. **Identify untested pages:** Audit src/app/pages/ and src/app/components/ for <80% coverage
2. **Create render tests for:**
   - Dashboard (layout, widget rendering, data display)
   - Copy Trading (position list, copy controls, status indicators)
   - Analytics (chart rendering, period selection, metric display)
   - Backtest (backtest form, results table, equity curve)
   - Charts (candlestick, volume, indicators)
   - Risk Metrics (VaR, Sharpe, drawdown display)
   - Settings (form inputs, toggles, save behavior)
   - Model Management (model list, upload form, version selector)
   - Any other >10 LOC page lacking render test

3. **Test scenarios per page:**
   - Initial render (happy path)
   - Error state (API failure, empty data)
   - Loading state (spinner, skeleton)
   - User interactions (click, form input, selection)
   - Edge cases (empty list, very large data, special characters)

---

## Non-goals

- No E2E tests (render tests only, no Playwright)
- No integration tests with backend (mocked APIs)
- No visual regression testing (snapshot testing out of scope for Phase 10)

---

## Interfaces / Contracts

Test framework: Vitest with @testing-library/react.

**Test file naming:** `src/app/pages/PageName.test.tsx` (co-located with page)

---

## Acceptance Criteria

- 20+ new .test.tsx files created, one per tested page/component
- All new tests pass in CI: `npm run test:ui`
- Code coverage report shows 80%+ for tested pages (lines, branches, functions)
- Each test file includes: render test, error state test, user interaction test
- No test flakiness (pass consistently 100x)
- Test documentation explains purpose of each test case

---

## Risks

| Risk | Mitigation |
|------|------------|
| Tests too brittle; break on minor UI changes | Focus on behavior, not implementation details; use getByRole instead of getByTestId where possible |
| Mock data incomplete; tests don't catch real bugs | Review mock data against API contracts; test both minimal and maximal payloads |
| Testing takes too long; slows CI | Run tests in parallel; target <5s per test file |

---

## Cross-Repo Work Items

- `[repo: crank-control]` 20+ Vitest render tests for untested pages in src/app/pages/ and src/app/components/
