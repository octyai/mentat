# 10 — Documentation Standards

## Location
- `/docs/plans/` — Staging area for rough plans before they are decomposed into PRDs.
- `/docs/prds/` — Finalized PRDs, PRDM# milestones, PRDS rollups.
- `/docs/prds/archive/` — Completed milestones and legacy docs.

## Naming convention (required)
`[DOCTYPE]-[PRIORITY]-[PHASE]-[N]-[WORK-DESCRIPTION]-[YYMMDD].md`

PRIORITY: `MVP | P0 | P1 | P2 | P3`
DOCTYPE: `PRD | PRDM# | PRDS`
PHASE-[N]: `PHASE-1 | PHASE-2 | PHASE-3 | PHASE-4 | PHASE-5`
WORK-DESCRIPTION: kebab-case
YYMMDD: last-updated date from the file header (not creation date)

### Clarifications
- `.plan.md` extension is **not valid**; always use `.md`.
- For master/cross-phase PRDs, use the **anchor phase** (earliest phase the PRD covers).
- Completed/legacy work goes in `docs/prds/archive/`.

### Plans (staging)
- `docs/plans/` is for early-stage plans, notes, and drafts that have not yet been decomposed into formal PRDs.
- No naming convention enforced; files here are temporary.
- Once a plan is ready, decompose it into PRD(s) in `docs/prds/` and delete or archive the source plan.

### Archive
- `docs/prds/archive/` holds completed milestones and legacy docs.
- Archived files keep the same naming convention; only the directory changes.

## PRD template (required sections)
- Context / Problem
- Phase scope (this PRD covers Phase X only)
- Non-goals
- Requirements by priority (MVP, P0, P1…)
- Interfaces / Contracts (APIs, schemas, artifacts)
- Acceptance Criteria (explicit pass/fail)
- Risks / Open Questions
- Cross-repo work items (see 30-cross-repo)

## PRDM# template (required sections)
- Milestone goal (1 paragraph)
- Checkbox task list (required format)
- Definition of Done

## PRDS template (required sections)
- Links: PRD + PRDM# list
- Milestones + status
- Completed tasks summary
- Remaining tasks / blockers
- Post-merge notes (if relevant)
