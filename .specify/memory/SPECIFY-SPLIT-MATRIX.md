# Specify Split Matrix

This file classifies the current `specify` set into shared platform docs and repo-local overlays.

## Shared across all repos
These should usually be copied unchanged into each repo under `.specify/memory/`.

- `constitution.md`
- `governance/ai-change-management-policy.md`
- `governance/authentication-policy.md`
- `governance/config-and-state-ownership-policy.md`
- `governance/documentation-and-roadmap-policy.md`
- `governance/execution-policy.md`
- `governance/financial-safety-policy.md`
- `governance/gate-framework-contract.md`
- `governance/handover-and-outsourced-review-policy.md`
- `governance/metrics-and-observability-convention.md`
- `governance/naming-and-units-convention.md`
- `governance/platform-and-domain-doctrine.md`
- `governance/quant-promotion-policy.md`
- `governance/repo-runtime-boundaries-policy.md`
- `governance/risk-policy.md`
- `governance/rust-good-vs-antipatterns.md`
- `governance/rust-implementation-doctrine.md`
- `governance/security-and-incident-policy.md`
- `governance/storage-and-data-contract-policy.md`
- `governance/testing-and-debugging-policy.md`
- `governance/venue-and-market-semantics-policy.md`
- `governance/venue-capability-matrix.md`
- `governance/work-tracking-policy.md`
- `freeze/README.md`
- `freeze/frozen-thresholds.md`

## Repo-local overlays
Exactly one of these should exist in each repo.

- Crank: `repo/crank.md`
- Crank-Control: `repo/crank-control.md`
- Mentat: `repo/mentat.md`

## Files that must differ per repo
- `claude.md`
- `specify/memory/repo/<repo-name>.md`

## Why this split works
The shared docs define platform truth. The repo overlay supplies the local identity, boundary reminders, and common task-loading hints that would otherwise make the shared constitution ambiguous.
