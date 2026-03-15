# PRD — GitHub Actions CI Pipeline

**Doc ID:** M-PRD-106
**Priority:** P1
**Phase scope:** Phase 11 — Track E
**Status:** Pending
**Owner:** Crank-Control
**Platforms:** Crank-Control (Next.js UI)
**Last updated:** 2026-03-04

**Scope:** Create .github/workflows/ci.yml with 4-step pipeline: lint (eslint), type-check (tsc --noEmit), test (vitest run), build (next build). Runs on push/PR to main. Add success badge to README.

---

## Context

Crank-Control lacks automated CI enforcement. Manual testing leads to regressions and inconsistent quality. Phase 11 requires CI pipeline to enforce lint, type safety, test pass, and successful build on every commit to main.

---

## Phase Scope

1. **Create CI workflow:** .github/workflows/ci.yml with eslint, tsc, vitest, next build steps.
2. **Configure triggers:** Run on push to main and on PR to main.
3. **Add badge:** Update README with CI status badge.
4. **Test workflow:** Push dummy commit; verify all 4 steps execute and pass.
5. **Document CI policy:** Add CONTRIBUTING.md with CI expectations.

---

## Non-goals

- No changes to lint, type-check, or build configurations
- No new test requirements (M-PRD-105 handles test coverage)
- No performance optimization of CI

---

## Interfaces / Contracts

None. Infrastructure.

---

## Acceptance Criteria

- .github/workflows/ci.yml created with 4 steps: eslint, tsc --noEmit, vitest run, next build
- Workflow triggers on push and PR to main
- All 4 steps pass on main branch
- CI badge added to README showing green status
- Documentation includes CI policy and local commands to match CI

---

## Risks

| Risk | Mitigation |
|------|------------|
| CI is too strict, blocks all PRs | Start with warnings; gradually enforce |
| CI steps timeout or fail intermittently | Set reasonable timeouts; add retry logic for flaky steps |

---

## Cross-Repo Work Items

- `[repo: crank-control]` Infrastructure: GitHub Actions CI pipeline
