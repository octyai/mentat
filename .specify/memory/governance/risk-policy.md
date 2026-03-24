# Risk Policy

## Core stance
Capital preservation outranks throughput, convenience, and feature speed.

## Runtime requirements
- all order paths require pre-trade validation
- runtime controls are authoritative
- exposure, concentration, and kill-switch behavior must be explicit
- degraded operation must be intentional and visible
- financial truth must not be fabricated to keep the system moving

## Required control families
- instrument and venue eligibility
- order-size sanity
- slippage and liquidity sufficiency
- stale data rejection
- duplicate-order prevention
- session and account limits
- market-state gating
- reconciliation health gating
- portfolio risk caps and pause semantics
- auth and operator override safety where route mutations can affect money

## Gate contract rule
Risk gates must conform to the canonical gate framework contract. Structural gate behavior belongs in the gate contract; approved numeric values belong in freeze documents.

## Governance rule
Any change to runtime risk behavior requires approval and corresponding governance review.

## Related references
- @./gate-framework-contract.md
- @.specify/memory/freeze/frozen-thresholds.md
- @./financial-safety-policy.md
