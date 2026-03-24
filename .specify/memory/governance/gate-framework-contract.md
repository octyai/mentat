# Gate Framework Contract

## Purpose
This document defines the canonical gate contract for eligibility, degrade, and reject logic across execution and risk paths.

## When to load
Load this document when implementing, modifying, wiring, testing, or reviewing any gate.

## Canonical decision type
Every gate returns one of:
- `Pass`
- `Degrade(DegradeAction)`
- `Reject(RejectReason)`

No active gate may return ad hoc booleans, hidden side effects, or mutate downstream state directly.

## DegradeAction contract
Mutation is allowed only through explicit degrade fields. Conservative aggregation is mandatory.

Recommended contract fields:
- `size_mult`: minimum wins
- `latency_tier_cap`: worst tier wins
- `confidence_cap`: minimum wins
- `spread_ticks_cap`: minimum wins
- `drift_tol_cap`: minimum wins
- `retry_policy`: most conservative wins
- `order_policy`: most conservative wins
- `eligibility_mode`: most conservative wins
- `severity`: explicit severity
- `reason_code`: accumulate
- `reason_detail`: accumulate

## Aggregation rule
- any `Reject` wins immediately
- otherwise accumulate all `Degrade` actions conservatively
- all reasons must be emitted to metrics and operator-visible diagnostics

## Gate classifications
Each gate must be classified as one of:
- `hard_reject_only`
- `degrade_or_reject`
- `observe_only`
- `not_implemented`
- `feature_flagged`

Classification must be documented and test-covered.

## Hard-reject-only families
The following always reject with no degrade path:
- malformed or non-finite payload fields
- price, qty, or notional less than or equal to zero
- locked or crossed books where execution truth cannot be trusted
- stale book data beyond hard max
- unresolved reconnect state or unrecoverable sequence issues
- inactive, resolved, or non-tradable markets
- unknown or missing fee schedule when fee knowledge is required
- invalid tick-size, lot-size, min-notional, or quantization outcomes
- missing required order metadata
- unsupported outcome or venue capability for the active path
- tick-size changes between signal capture and final submit when the path is not re-evaluated safely

## Operational rules
- every active gate must be wired into the production path
- every active gate must be observable through metrics and diagnostics
- every active gate must be consumable by Crank-Control or operator tooling
- gates must not silently fail open
- fallback models may be used only when governance explicitly permits the fallback behavior

## Fallback rule
If a preferred model or data source is invalid:
- use an approved fallback only if the fallback is documented and conservative
- otherwise reject explicitly

## Threshold ownership rule
The gate contract defines how gates behave. Frozen threshold docs define current approved values. Do not mix structural gate-contract changes with threshold tuning casually.

## Source-of-truth order
1. freeze documents for the relevant gate scope
2. this gate framework contract
3. risk and execution policies
4. approved implementation guidance

## Related references
- @./risk-policy.md
- @./execution-policy.md
- @.specify/memory/freeze/frozen-thresholds.md
