# PRD — Crank-Control Page Test Coverage Sprint

**Doc ID:** M-PRD-083
**Priority:** P1
**Phase scope:** Phase 9 — Track E
**Status:** Complete
**Owner:** Crank-Control
**Platforms:** Crank-Control (Next.js dashboard)
**Last updated:** 2026-03-04

**Scope:** Create 20+ new Vitest render tests covering previously untested pages and hooks across `app/` directories. Focus on governance pages, execution pages, retraining UI, quantitative tools, and drift visualization. Target 70+ total test files with 95% pass rate.

---

## Context

Phase 8 added 8 UI pages and multiple hooks (useSSEStream, useMetrics, etc.) with minimal test coverage. Test files exist but many are empty or placeholder. Phase 9 fills gaps with render tests validating component rendering, state management, and error handling.

---

## Phase Scope

1. **Governance tests:** audit-log, lineage-dag, model-cards (6 test files)
2. **Execution tests:** metrics dashboard, retraining management, promotion history (6 test files)
3. **Drift tests:** drift visualization, threshold editor (4 test files)
4. **Tool tests:** kelly calculator, tail risk analyzer, exec-algos (6 test files)
5. **Hook tests:** useSSEStream, useMetrics, useRetraining (3 test files)
6. **Per-test scope:** Component renders, props passed correctly, error boundaries, loading states

---

## Non-goals

- No integration tests (e2e tests remain in separate suite)
- No snapshot tests (brittle; prefer behavior assertions)
- No performance benchmarks

---

## Interfaces / Contracts

None. Test coverage internal.

---

## Acceptance Criteria

- 20+ new test files created under `app/` directories
- Each test file has ≥3 render tests (component + props + error scenarios)
- `npm run test` passes with 70+ test files
- Coverage report shows >80% line coverage for pages
- No console errors or warnings in test output

---

## Risks

| Risk | Mitigation |
|------|------------|
| Test suite runtime grows; CI slows | Run tests in parallel; segment by directory |
| Mock data complexity; tests brittle | Use factory functions for mock SSE events, API responses |

---

## Cross-Repo Work Items

- `[repo: crank-control]` New test files across app/ directories
