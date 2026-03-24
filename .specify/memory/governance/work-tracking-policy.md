# Work Tracking Policy

## Purpose
This document governs mandatory work decomposition, milestone tracking, status rollups, and completion discipline for meaningful implementation work.

## Core chain
The required tracking chain is:

`PRD (phase-scoped) -> PRDM# (milestones) -> checkbox tasks -> PRDS (status rollup)`

Work is not considered properly tracked unless this chain exists or an explicit approved exception is recorded.

## Required files for meaningful work
For any meaningful engineering, platform, quant, API, storage, governance, or cross-repo work:
- a PRD MUST exist before coding starts, unless a low-risk fast path explicitly applies
- at least one PRDM# MUST exist with actionable checkbox tasks
- a PRDS MUST exist to roll up milestone completion, blockers, and current status

Meaningful work includes any change that affects runtime behavior, financial logic, persistence, APIs, schemas, observability shape, governance, auth, control-plane behavior, or cross-repo coordination.

## Fast-path exception
A separate PRD / PRDM# / PRDS chain may be skipped only for:
- typo-only edits
- comment-only edits
- strictly local docs-only edits with no policy or contract effect
- extremely small, obvious, low-blast-radius fixes already allowed by governance

If the scope grows beyond that boundary, tracking documents MUST be created before continuing.

## Checkbox granularity
Each checkbox MUST be:
- testable with a pass/fail result
- small enough to complete and validate independently
- traceable to files, interfaces, tests, scripts, or fixtures
- specific enough to avoid hiding multiple behaviors behind one vague line item

Avoid tasks like `implement X` when they hide multiple contracts, files, or validations.
Prefer tasks like `add endpoint Y`, `wire DTO Z`, `add migration M`, or `add replay test R`.

## Required checkbox format
Each checkbox SHOULD use this shape:

```md
- [ ] **Task:** ...
  - Files: `...`
  - Tests: `...`
  - Pass/Fail: ...
```

Equivalent structured formats are allowed only if they preserve the same information density.

## Completion discipline
After implementation:
- mark the checkbox done
- record the validation result
- note any deviations, follow-ups, or known constraints
- update the PRDS rollup in the same work session

A task is not complete merely because code was written. It is complete only when validation and rollup state are updated.

## Rollup discipline
Each active workstream SHOULD maintain a repo rollup such as:

`PRDS-repo-rollup-YYMMDD.md`

The repo rollup SHOULD list:
- active PRDs
- milestone progress
- current blockers
- cross-repo dependencies
- pending approvals
- freeze or governance dependencies when relevant

## Cross-repo work tracking
When work spans Crank, Crank-Control, Mentat, or shared governance:
- the origin repo PRD remains the primary source of tracking truth by default
- PRDM# tasks MUST identify target repo ownership when work leaves the origin repo
- PRDS rollups MUST surface blocked downstream work explicitly
- mirrored tracking in another repo is optional unless local execution requires it

## Governance and policy coupling
If work changes financial behavior, market semantics, gate behavior, thresholds, storage contracts, auth behavior, or control-plane/runtime boundaries, the tracking chain MUST include explicit tasks for:
- governance review
- policy update or confirmation of no change
- approval collection when required
- downstream consumer validation when applicable

## No hidden work rule
AI MUST NOT perform meaningful implementation work without updating or creating the required tracking artifacts.
Do not hide real scope inside a small docs task, a generic milestone, or an untracked prompt.

## Closure rule
A workstream closes only when:
- PRDM# tasks are complete or explicitly deferred
- PRDS status reflects reality
- superseded or completed docs are archived according to documentation policy
- follow-up work is spun out into new tracked items instead of being left implicit

## Related references
- @./documentation-and-roadmap-policy.md
- @./ai-change-management-policy.md
