# PRD — Remaining Test Coverage

**Doc ID:** M-PRD-105
**Priority:** P1
**Phase scope:** Phase 11 — Track E
**Status:** Pending
**Owner:** Crank-Control
**Platforms:** Crank-Control (Next.js UI)
**Last updated:** 2026-03-04

**Scope:** Write tests for 4 untested hooks: useCachedPoll, useCrankAnalytics, useCrankOrders, usePagination. Write test for 1 untested page: market-detail-page.tsx. Use test patterns: vi.mock(), renderHook(), waitFor(), vi.stubGlobal("fetch"), clearCache().

---

## Context

Crank-Control test coverage is 92% (370/402 files); 5 files remain untested. These hooks and page are secondary features (analytics, pagination, detail views) but still require coverage. Target: ≥375 tests (all files covered).

---

## Phase Scope

1. **Test useCachedPoll hook:** Mock fetch, test cache lifecycle, test stale cache handling.
2. **Test useCrankAnalytics hook:** Mock API response, verify data transformation, test error handling.
3. **Test useCrankOrders hook:** Mock order list API, test filtering/sorting, test cache invalidation.
4. **Test usePagination hook:** Mock paginated data, test page navigation, test edge cases (0 items, 1 page).
5. **Test market-detail-page:** Mock market API, render page, verify data display and error states.

---

## Non-goals

- No refactoring of hooks or page logic
- No performance optimization
- No new features

---

## Interfaces / Contracts

None. Internal test coverage.

---

## Acceptance Criteria

- Tests written for all 4 hooks; each with ≥3 test cases
- Test for market-detail-page.tsx with ≥5 test cases (render, API success, API error, empty data, loading state)
- All tests use vitest patterns: vi.mock(), renderHook(), waitFor(), vi.stubGlobal("fetch")
- All tests pass; no skipped tests
- Coverage increases to ≥375 files tested

---

## Risks

| Risk | Mitigation |
|------|------------|
| Hooks have complex dependencies; mocking is difficult | Review hook implementations carefully; plan mocks before writing tests |
| Page component relies on external API; mocking coverage gaps | Test both success and error API responses; mock router/location |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Test coverage: hooks and pages
