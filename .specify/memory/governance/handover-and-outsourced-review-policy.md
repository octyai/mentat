# Handover and Outsourced Review Policy

**Load when:** using structured outsourced reviews, multi-agent PR review, or cheap-model routing.

## Purpose
This policy governs how review work is delegated, synthesized, and constrained when using external or low-cost model reviewers.

## Enablement
The handover pipeline may be toggled on or off. If disabled, handover commands are a no-op.

If the referenced toggle scripts or settings files do not exist yet, create them before depending on them operationally or remove stale references.

## Recommended reviewer domains
Use reviewer roles that cover:
- quant risk
- performance
- architecture
- tests
- DX or documentation
- in-house contrarian review after external synthesis

## Workflow
A standard handover pass should:
1. gather the diff and context
2. run parallel specialist reviews
3. run a contrarian pass after the initial consensus
4. synthesize a report into a durable review artifact

## Cheap-model restriction
Cheap or fast models MUST NOT be used for:
- trading logic
- financial calculations
- risk code
- fee, fill, or settlement semantics
- reconciliation behavior

Cheap models may be used for low-risk documentation or formatting tasks when the output is still reviewed.

## Skill routing
When implementing or reviewing trading logic, load the relevant quant and Rust review skills before relying on the review output.

## Related references
- @./ai-change-management-policy.md
