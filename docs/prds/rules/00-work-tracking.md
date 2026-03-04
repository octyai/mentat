# 00 — Work Tracking (Non-Negotiable)

## The Tracking Chain (required)
PRD (phase-scoped) → PRDM# (milestones) → checkbox tasks → PRDS (status rollup).

## Required files for any meaningful work
- A PRD exists for the work (or is created before coding)
- At least one PRDM# exists with checkbox tasks
- A PRDS exists that rolls up PRDM# completion

## Task granularity
Each checkbox must be:
- testable (pass/fail)
- small (avoid “implement X”; prefer “add endpoint Y + test Z”)
- traceable to files + tests

### Checkbox format (required)
- [ ] **Task:** …
  - Files: `...`
  - Tests: `...`
  - Pass/Fail: …

## Completion discipline
After implementing:
- mark the checkbox done
- record pass/fail outcome
- update PRDS rollup

## Repo rollup status (recommended)
Maintain a single `PRDS-repo-rollup-YYMMDD.md` listing:
- active PRDs
- milestone progress
- current blockers
