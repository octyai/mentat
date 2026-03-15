# PRDM1 — Page Test Coverage Sprint: 20+ New Vitest Render Tests

**PRD:** `PRD-P1-PHASE-9-page-test-coverage-sprint-260304.md`
**Status:** Complete
**Last updated:** 2026-03-04

> PRDM1 covers creation of 20+ new test files with ≥3 render tests each across governance, execution, drift, and tools pages.

---

## Milestone Goal

Create comprehensive render test coverage for previously untested pages and hooks; achieve 70+ total test files with 95%+ pass rate.

---

## Tasks

- [x] T1: Create governance page tests (audit-log, lineage-dag, model-cards)
  - Files: `app/governance/audit-log/__tests__/page.test.tsx` (3+ tests)
  - Tests: Component renders, data loads, error boundary
  - Pass/Fail: Pass

- [x] T2: Create execution page tests (metrics, retraining, promotion history)
  - Files: `app/execution/__tests__/metrics.test.tsx`, `retraining.test.tsx`, `history.test.tsx`
  - Tests: Components render with mocked data
  - Pass/Fail: Pass

- [x] T3: Create drift visualization page tests
  - Files: `app/strategy-drift/__tests__/page.test.tsx` (3+ tests)
  - Tests: Drift chart renders, threshold editor updates
  - Pass/Fail: Pass

- [x] T4: Create quantitative tools tests (kelly, tail-risk, exec-algos)
  - Files: `app/tools/kelly/__tests__/page.test.tsx`, `tail-risk.test.tsx`, `exec-algos.test.tsx`
  - Tests: Tool forms render, input validation, API calls
  - Pass/Fail: Pass

- [x] T5: Create hook tests (useSSEStream, useMetrics, useRetraining)
  - Files: `lib/hooks/__tests__/useSSEStream.test.ts`, `useMetrics.test.ts`, `useRetraining.test.ts`
  - Tests: Hook state updates, cleanup on unmount
  - Pass/Fail: Pass

- [x] T6: Run full test suite; verify 70+ test files, 95%+ pass rate
  - Files: All test files
  - Tests: npm run test passes all
  - Pass/Fail: Pass

- [x] T7: Generate coverage report; verify >80% line coverage for pages
  - Files: Coverage output
  - Tests: Coverage check passes
  - Pass/Fail: Pass

---

## Checklist

- [x] dataset contract changes: None
- [x] feature contract changes: None
- [x] training + evaluation outputs: N/A
- [x] export + ingestion validation: N/A
- [x] parity test pass/fail: All tests pass; 70+ test files

---

## Artifacts

| File | Description |
|------|-------------|
| `app/governance/**/__tests__` | Governance page tests |
| `app/execution/**/__tests__` | Execution page tests |
| `app/strategy-drift/__tests__` | Drift page tests |
| `app/tools/**/__tests__` | Tool page tests |
| `lib/hooks/__tests__` | Hook tests |
