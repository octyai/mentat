# PRDM1 — Hook Test Coverage: Custom Hook Unit Tests

**PRD:** `PRD-P1-PHASE-10-hook-test-coverage-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers implementation of tests for 8 untested custom hooks using @testing-library/react renderHook, validating hook behavior (state, effects, error handling) in isolation.

---

## Milestone Goal

Ensure all 8 governance and quant engine custom hooks function correctly when used in components, preventing silent failures and improving refactoring confidence.

---

## Tasks

- [ ] T1: Create useConfigValidate hook test
  - Files: `src/app/hooks/useConfigValidate.test.ts`
  - Tests: Happy path (valid config returns valid state), error path (API failure), loading state
  - Pass/Fail: Test passes; all paths covered

- [ ] T2: Create useCrankCapacityPolicy hook test
  - Files: `src/app/hooks/useCrankCapacityPolicy.test.ts`
  - Tests: Fetch policy, verify structure, test cache (no refetch on subsequent calls)
  - Pass/Fail: Test passes; caching verified

- [ ] T3: Create useCrankDrawdownStrategyDisables hook test
  - Files: `src/app/hooks/useCrankDrawdownStrategyDisables.test.ts`
  - Tests: Fetch rules, verify strategies disabled correctly, empty rules edge case
  - Pass/Fail: Test passes; edge cases handled

- [ ] T4: Create useCrankFeeGovernance hook test
  - Files: `src/app/hooks/useCrankFeeGovernance.test.ts`
  - Tests: Fetch fee schedule, verify calculations, tier transitions
  - Pass/Fail: Test passes; fee calculations correct

- [ ] T5: Create useCrankRiskPolicy hook test
  - Files: `src/app/hooks/useCrankRiskPolicy.test.ts`
  - Tests: Fetch risk limits (position, notional, leverage), verify structure, test limit updates
  - Pass/Fail: Test passes; limits structure correct

- [ ] T6: Create useCrankSecurity hook test
  - Files: `src/app/hooks/useCrankSecurity.test.ts`
  - Tests: Fetch user permissions, verify permission checking, revocation path
  - Pass/Fail: Test passes; permissions validated

- [ ] T7: Create useGovernanceApi hook test
  - Files: `src/app/hooks/useGovernanceApi.test.ts`
  - Tests: Low-level API request/response, error scenarios (403, 500, timeout)
  - Pass/Fail: Test passes; all error codes handled

- [ ] T8: Create useQuantEngine hook test
  - Files: `src/app/hooks/useQuantEngine.test.ts`
  - Tests: Fetch Kelly sizing, CVaR, verify response structure, NaN/Infinity handling (coordinate with float sanitization)
  - Pass/Fail: Test passes; invalid floats handled

- [ ] T9: Create hook test utilities (mock API responses, assertions)
  - Files: `src/app/hooks/__mocks__/api.ts`, `src/app/hooks/test-utils.ts`
  - Tests: Mock API responses match real API contracts
  - Pass/Fail: Utilities work across all hook tests

- [ ] T10: Run all 8 hook tests; verify 100% pass rate
  - Files: All hook .test.ts files
  - Tests: `npm run test:unit` runs 100x without failures
  - Pass/Fail: All tests pass consistently

- [ ] T11: Verify no circular dependencies or import issues
  - Files: Hook files and test files
  - Tests: `npm run build` succeeds; no ESLint warnings
  - Pass/Fail: Clean build; no warnings

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: All 8 hook tests pass

---

## Artifacts

| File | Description |
|------|-------------|
| `src/app/hooks/useConfigValidate.test.ts` | useConfigValidate unit test |
| `src/app/hooks/useCrankCapacityPolicy.test.ts` | useCrankCapacityPolicy unit test |
| `src/app/hooks/useCrankDrawdownStrategyDisables.test.ts` | useCrankDrawdownStrategyDisables unit test |
| `src/app/hooks/useCrankFeeGovernance.test.ts` | useCrankFeeGovernance unit test |
| `src/app/hooks/useCrankRiskPolicy.test.ts` | useCrankRiskPolicy unit test |
| `src/app/hooks/useCrankSecurity.test.ts` | useCrankSecurity unit test |
| `src/app/hooks/useGovernanceApi.test.ts` | useGovernanceApi unit test |
| `src/app/hooks/useQuantEngine.test.ts` | useQuantEngine unit test |
| `src/app/hooks/__mocks__/api.ts` | Mock API response factory |
| `src/app/hooks/test-utils.ts` | Test utility functions |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
