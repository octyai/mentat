# Venue and Market Semantics Policy

## Purpose
Preserves venue-native behavior across prediction, exchange, and quant domains.

## Core rule
AI must preserve venue-native semantics and must not flatten materially different market structures into a fake universal abstraction.

## Unit rules
- Prediction uses **ticks** as the primary discrete price increment unit.
- Exchange uses **bps** as the primary spread, slippage, and execution-quality unit.
- Quant may use both, but conversions must be explicit, labeled, and test-covered.

## Precision rule
Do not use floating-point shortcuts where exactness or deterministic rounding matters. Prefer integer ticks, integer cents, fixed-point, decimals, or clearly bounded floating usage with documented rounding rules.

## Prediction-market rules
- model discrete tick movement explicitly
- preserve payout and resolution semantics
- do not treat probability pricing as ordinary exchange percentages without explicit translation
- model lifecycle, settlement, invalidation, and fill-policy assumptions where relevant

## Exchange-market rules
- use bps-native reasoning for spread and slippage controls
- account for queueing, depth, replenishment, adverse selection, and venue flags where material
- model leverage, margin, and liquidation semantics explicitly where relevant

## Quant rules
- quant logic must preserve whether a variable is in ticks, bps, price, return, probability, contracts, or normalized score
- venue-specific microstructure features remain venue-specific unless the methodology explicitly uses cross-venue confirmation

## Capability rule
Order types, fill policies, risk semantics, settlement behavior, and market-data fields must be modeled per venue capability rather than assumed globally.

## Related references
- `@.specify/memory/governance/naming-and-units-convention.md`
- `@.specify/memory/governance/venue-capability-matrix.md`
- `@.specify/memory/governance/execution-policy.md`
- `@.specify/memory/governance/quant-promotion-policy.md`
