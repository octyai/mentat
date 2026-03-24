# Documentation and Roadmap Policy

## Purpose
This document governs PRD hygiene, roadmap maintenance, README churn control, milestone rollups, cross-repo task tracking, and document lifecycle.

## Scope
This policy applies to PRDs, PRDM# milestones, PRDS rollups, repo roadmaps, README files, and any implementation-tracking documents that direct engineering work.

## Canonical location
All PRD-related planning documents live under `/docs/prds/` unless an approved repo-local exception exists.

## Naming convention
Required filename format:

`[DOCTYPE]-[PRIORITY]-[PHASE]-[N]-[WORK-DESCRIPTION]-[YYMMDD].md`

Where:
- `DOCTYPE` is `PRD`, `PRDM#`, or `PRDS`
- `PRIORITY` is `MVP`, `P0`, `P1`, `P2`, or `P3`
- `PHASE` is `PHASE-1` through `PHASE-6`
- `WORK-DESCRIPTION` is kebab-case
- `YYMMDD` matches the file header last-updated date

Clarifications:
- `.plan.md` is not a valid PRD extension; use `.md`
- master or cross-phase PRDs use the anchor phase
- completed or superseded work moves to `docs/prds/archive/`
- PRDS rollups omit a fake milestone number and should stay concise

## Required sections
### PRD
- Context / Problem
- Phase scope
- Non-goals
- Requirements by priority
- Interfaces / Contracts
- Acceptance Criteria
- Risks / Open Questions
- Cross-repo work items

### PRDM#
- Milestone goal
- Checkbox task list
- Definition of Done

### PRDS
- Links to PRD and PRDM# docs
- Milestones and status
- Completed tasks summary
- Remaining tasks / blockers
- Post-merge notes when relevant

## Work-tracking rule
Meaningful work MUST follow the tracking chain described in `@./work-tracking-policy.md`:

`PRD -> PRDM# -> checkbox tasks -> PRDS`

Planning docs are not optional paperwork. They are the execution ledger for scoped work.

## Roadmap update rule
Any proposed feature, even before implementation, MUST be added to the roadmap under the correct phase with acceptance criteria.

## README update rule
Update `README.md` only when there is:
- a new endpoint
- a new config key
- a behavioral or contract-breaking change

Do not churn README for incidental work.

## Cross-repo dependency rule
Cross-repo work is origin-repo driven by default.

If work in this repo requires changes in another repo:
- do not create a new PRD in the other repo by default
- record the dependency as tasks inside this repo's PRD / PRDM#
- prefix each task with the target repo marker, such as `[repo: crank-control]`
- link both the source contract section and the target repo path(s)

Optional exception:
- create a mirror-stub PRD in the target repo only when local tracking is explicitly needed

## Quality-gate rules for planning docs
Do:
- keep PRDs focused on intent and acceptance
- keep PRDM# docs operational and checkbox-driven
- keep PRDS docs as concise rollups
- make contract changes explicit and versionable
- update acceptance criteria when scope changes

Do not:
- silently change API, config, schema, or artifact shapes
- merge implementation work without updating the active PRDM# and PRDS docs
- add features ad hoc without first placing them in the roadmap phase
- perform meaningful work without a valid PRD / PRDM# / PRDS chain unless a documented fast-path exception applies

## Contract delta protocol
Any contract change requires:
- PRD update for interfaces/contracts and acceptance
- PRDM# parity task updates
- explicit PRDS mention in a contract-delta section or equivalent
- downstream consumer review when applicable

## Freshness and maintenance rules
- the YYMMDD in the filename must match the file header last-updated date
- if content changes, update both the header date and filename
- active docs older than 14 days should be reviewed or archived unless they are truly queued and not started
- stale completed docs should not remain in the active directory

## Archive triggers
Move a document to `docs/prds/archive/` when any of the following are true:
- all PRDM# checkboxes are done and pass/fail is recorded
- the PRDS rollup marks the program completed
- a newer version supersedes it
- the header marks it superseded or archived

## Supersession protocol
1. Add a `SUPERSEDED by ...` header to the old file.
2. Move the old file to archive in the same session.
3. Update rollup links.
4. Never leave two active versions of the same document.

## Stale and orphan detection
At the start of a new phase or milestone:
1. flag files where YYMMDD and header date disagree
2. flag completed or superseded docs still in active directories
3. flag orphaned PRDs, PRDM# docs, or PRDS rollups with broken linkage
4. report and fix before proceeding with new scope

## Cross-repo tracking table
Maintain a cross-repo table in the repo rollup when dependencies exist:

`| Origin PRD | Target Repo | Task | Status | Phase |`

Allowed status values:
- `PLANNED`
- `IN PROGRESS`
- `BLOCKED`
- `DONE`
- `N/A`

## Related references
- @./ai-change-management-policy.md
- @./repo-runtime-boundaries-policy.md
- @./work-tracking-policy.md
