# PRDM1 — Remaining Test Coverage: Hook & Page Coverage

**PRD:** `PRD-P1-PHASE-11-remaining-test-coverage-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers test implementation for 4 untested hooks (useCachedPoll, useCrankAnalytics, useCrankOrders, usePagination) and 1 untested page (market-detail-page.tsx).

---

## Milestone Goal

Achieve 100% test coverage for Crank-Control UI. Write tests for 5 remaining untested files using vitest patterns. Total test count reaches ≥375 files.

---

## Tasks

- [ ] T1: Test useCachedPoll hook
  - Files: `src/hooks/useCachedPoll.ts`, `tests/hooks/useCachedPoll.test.ts`
  - Tests: vi.mock fetch; test cache lifecycle, stale detection, refresh trigger
  - Pass/Fail: ≥3 test cases; all pass

- [ ] T2: Test useCrankAnalytics hook
  - Files: `src/hooks/useCrankAnalytics.ts`, `tests/hooks/useCrankAnalytics.test.ts`
  - Tests: Mock analytics API; test data transformation, error handling, loading state
  - Pass/Fail: ≥3 test cases; all pass

- [ ] T3: Test useCrankOrders hook
  - Files: `src/hooks/useCrankOrders.ts`, `tests/hooks/useCrankOrders.test.ts`
  - Tests: Mock orders API; test filtering/sorting, cache invalidation, pagination
  - Pass/Fail: ≥3 test cases; all pass

- [ ] T4: Test usePagination hook
  - Files: `src/hooks/usePagination.ts`, `tests/hooks/usePagination.test.ts`
  - Tests: Test page navigation, edge cases (0 items, 1 page, overflow), state consistency
  - Pass/Fail: ≥3 test cases; all pass

- [ ] T5: Test market-detail-page component
  - Files: `src/pages/market-detail-page.tsx`, `tests/pages/market-detail-page.test.tsx`
  - Tests: Mock market API; test render, data display, error state, loading state
  - Pass/Fail: ≥5 test cases; all pass

- [ ] T6: Verify hook/page integration
  - Files: `tests/integration/`
  - Tests: Test hooks used within market-detail-page; verify data flows correctly
  - Pass/Fail: Integration test passes

- [ ] T7: Run full test suite and measure coverage
  - Files: `tests/`
  - Tests: vitest run; measure code coverage
  - Pass/Fail: Total test count ≥375; coverage ≥95%

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All 5 new test files pass; total coverage ≥375 tests

---

## Artifacts

| File | Description |
|------|-------------|
| `tests/hooks/useCachedPoll.test.ts` | useCachedPoll hook tests (3+ cases) |
| `tests/hooks/useCrankAnalytics.test.ts` | useCrankAnalytics hook tests (3+ cases) |
| `tests/hooks/useCrankOrders.test.ts` | useCrankOrders hook tests (3+ cases) |
| `tests/hooks/usePagination.test.ts` | usePagination hook tests (3+ cases) |
| `tests/pages/market-detail-page.test.tsx` | market-detail-page component tests (5+ cases) |
| `coverage/` | Test coverage report |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
