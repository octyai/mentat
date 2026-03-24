# AI Change Management Policy

## Purpose
This document governs how AI proposes, validates, documents, and implements changes in the Crank ecosystem.

## Required flow
1. Read the constitution and relevant governance docs.
2. Use Gitnexus or equivalent tooling to map blast radius.
3. Classify the change: financial, persistence, API, quant, UI-only, observability, conventions, authentication, or documentation.
4. Determine whether approval is required before implementation.
5. Define validation: tests, replays, scripts, fixtures, or benchmarks.
6. Implement only the approved scope.
7. Update governance and policy docs in the same change set when behavior changes.
8. Update roadmap, PRD, PRDM#, PRDS, or README files when the change triggers documentation or work-tracking rules.
9. Verify rollback and disable paths.
10. Run a masking check for debugging-driven fixes.

## Approval-required changes
Approval is required before implementing changes that alter:
- execution semantics
- fill handling
- risk controls
- strategy behavior
- fee handling
- pricing or normalization
- position or exposure logic
- reconciliation logic
- settlement assumptions
- persisted contracts
- public API behavior
- promotion gates for quant artifacts
- authentication or authorization behavior
- frozen threshold values or gate structure

## Low-risk fast path
Direct implementation without additional approval is allowed for:
- documentation-only work
- log-only improvements with no behavior change
- typo fixes
- localized defects with obvious root cause and very low blast radius

Even under the fast path, the change must still be validated and checked for hidden side effects.

## External review routing
When a branch or change set needs outsourced or structured multi-reviewer analysis, use the handover pipeline policy and keep cheap models away from trading logic, financial calculations, or risk code.

## Prohibited behavior
AI MUST NOT:
- invent governance by code comment
- skip blast-radius analysis for non-trivial changes
- silently change financial behavior
- silently change auth, gate, or threshold behavior
- replace core infrastructure for convenience
- hide uncertainty behind broad refactors
- perform meaningful work without the required tracking chain unless a fast-path exception clearly applies

## Related references
- @./handover-and-outsourced-review-policy.md
- @./testing-and-debugging-policy.md
- @./documentation-and-roadmap-policy.md
- @./financial-safety-policy.md
- @./authentication-policy.md
- @./gate-framework-contract.md
- @./work-tracking-policy.md
