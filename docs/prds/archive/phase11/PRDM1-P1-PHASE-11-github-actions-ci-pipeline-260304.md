# PRDM1 — GitHub Actions CI Pipeline: Quality Gate

**PRD:** `PRD-P1-PHASE-11-github-actions-ci-pipeline-260304.md`
**Status:** Pending
**Last updated:** 2026-03-04

> PRDM1 covers creation of .github/workflows/ci.yml with 4-step pipeline (lint, type-check, test, build), configuration to run on push/PR to main, and README badge integration.

---

## Milestone Goal

Establish automated CI pipeline for Crank-Control. Every push and PR to main is validated: linting passes, TypeScript compiles, tests pass, build succeeds. CI badge shows green status.

---

## Tasks

- [ ] T1: Create GitHub Actions workflow file
  - Files: `.github/workflows/ci.yml`
  - Tests: Workflow syntax validation; can parse YAML
  - Pass/Fail: ci.yml created; valid GitHub Actions workflow

- [ ] T2: Add eslint linting step
  - Files: `.github/workflows/ci.yml`
  - Tests: Configure eslint; run on all commits
  - Pass/Fail: Step executes; linting passes on main

- [ ] T3: Add TypeScript type-check step
  - Files: `.github/workflows/ci.yml`
  - Tests: Configure tsc --noEmit; run on all commits
  - Pass/Fail: Step executes; tsc passes on main

- [ ] T4: Add vitest testing step
  - Files: `.github/workflows/ci.yml`
  - Tests: Configure vitest run; run on all commits
  - Pass/Fail: Step executes; all tests pass on main

- [ ] T5: Add Next.js build step
  - Files: `.github/workflows/ci.yml`
  - Tests: Configure next build; run on all commits
  - Pass/Fail: Step executes; build succeeds on main

- [ ] T6: Configure triggers (push and PR to main)
  - Files: `.github/workflows/ci.yml`
  - Tests: Set on: [push, pull_request] to main branch
  - Pass/Fail: Workflow triggers on main branch events

- [ ] T7: Test workflow execution
  - Files: `.github/workflows/ci.yml`
  - Tests: Push dummy commit to main; verify all 4 steps run and pass
  - Pass/Fail: CI runs end-to-end; all steps pass

- [ ] T8: Add CI badge to README
  - Files: `README.md`
  - Tests: Add badge markdown showing ci.yml status
  - Pass/Fail: Badge displays green when CI passes

- [ ] T9: Document CI policy and local commands
  - Files: `CONTRIBUTING.md`
  - Tests: Document expected CI checks; show local equivalents
  - Pass/Fail: Contributors understand CI requirements

---

## Checklist

- [ ] dataset contract changes: None
- [ ] feature contract changes: None
- [ ] training + evaluation outputs: N/A
- [ ] export + ingestion validation: N/A
- [ ] parity test pass/fail: CI pipeline passes on main branch

---

## Artifacts

| File | Description |
|------|-------------|
| `.github/workflows/ci.yml` | 4-step CI pipeline (lint, type-check, test, build) |
| `README.md` | CI badge added |
| `CONTRIBUTING.md` | CI policy and local commands documented |

---

## Scope Note (2026-03-15)

Archived without full Crank-side verification. Crank has evolved significantly
(Phase 6 API ingestion complete, graceful error handling via Ok(None) pattern).
The specific .expect()/.unwrap() sites and file references in this PRD may be
stale. Re-audit against current Crank code before implementing any remaining items.
