# PRD — Hook Test Coverage

**Doc ID:** M-PRD-094
**Priority:** P1
**Phase scope:** Phase 10 — Track C
**Status:** Pending
**Owner:** Crank-Control
**Platforms:** Crank-Control (TypeScript/React UI)
**Last updated:** 2026-03-04

**Scope:** Implement tests for 8 untested custom hooks: useConfigValidate, useCrankCapacityPolicy, useCrankDrawdownStrategyDisables, useCrankFeeGovernance, useCrankRiskPolicy, useCrankSecurity, useGovernanceApi, useQuantEngine. Test hook behavior (state, effects, error handling) in isolation using @testing-library/react's renderHook.

---

## Context

Custom hooks in src/app/hooks/ provide access to governance APIs, configuration validation, policy checks, and quantitative engine queries. These hooks are used by multiple pages but lack dedicated unit tests. Testing hooks in isolation ensures they behave correctly regardless of which component uses them.

---

## Phase Scope

1. **useConfigValidate**
   - Mock config API; call hook
   - Assert validation runs; returns valid/invalid state
   - Test error path (API failure)

2. **useCrankCapacityPolicy**
   - Mock governance API; fetch capacity policy
   - Assert policy data structure
   - Test cache behavior (subsequent calls don't refetch)

3. **useCrankDrawdownStrategyDisables**
   - Mock governance API; fetch drawdown rules
   - Assert rules disable correct strategies
   - Test edge case: empty rules list

4. **useCrankFeeGovernance**
   - Mock governance API; fetch fee schedule
   - Assert fee calculations
   - Test tier transitions

5. **useCrankRiskPolicy**
   - Mock governance API; fetch risk limits
   - Assert limits structure (position, notional, leverage)
   - Test limit updates

6. **useCrankSecurity**
   - Mock auth/security API; fetch user permissions
   - Assert permission checking
   - Test revocation path

7. **useGovernanceApi**
   - Mock governance API (low-level)
   - Test request/response handling
   - Test error scenarios (403, 500, timeout)

8. **useQuantEngine**
   - Mock quant service API; fetch Kelly sizing, CVaR
   - Assert response structure
   - Test NaN/Infinity handling (coordinate with float sanitization)

---

## Non-goals

- No integration tests (hooks tested in isolation)
- No component tests using these hooks (hook tests only)
- No mocking of lower-level hooks (test the hook under test directly)

---

## Interfaces / Contracts

Test framework: Vitest with @testing-library/react renderHook.

**Hook test file naming:** `src/app/hooks/hookName.test.ts`

---

## Acceptance Criteria

- 8 .test.ts files created, one per hook
- All new tests pass: `npm run test:unit`
- Each hook test includes: happy path, error path, cleanup test
- renderHook used correctly; no React component needed for test
- Mock API responses follow actual API contracts
- No flakiness; tests pass 100% consistently

---

## Risks

| Risk | Mitigation |
|------|------------|
| Hook tests too detailed; break on internal refactoring | Test public API (returned state, effects), not implementation |
| Mock APIs diverge from real API; tests pass but code fails in production | Review API contracts regularly; update mocks when API changes |
| Hook interdependencies complicate testing | Test each hook with mocked dependencies; unit level only |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Tests for 8 custom hooks in src/app/hooks/ using renderHook
