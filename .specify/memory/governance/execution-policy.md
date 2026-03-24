# Execution Policy

## Purpose
This document governs order submission, retries, cancellations, fills, and execution realism.

## Requirements
- execution semantics must remain venue-native
- submission, retry, and cancel logic must be idempotent
- freshness, liquidity, and venue capability checks are mandatory
- position truth comes from canonical execution state
- simulators must be honest enough to avoid false confidence
- financial values must not be defaulted or fabricated to preserve flow

## Venue semantics
- prediction venues are tick-native
- exchange venues are bps-native
- quant must label cross-domain conversions explicitly

## Gate and threshold rule
Execution gates must follow the gate framework contract, and threshold changes require freeze-document updates and approval.

## Change control
Behavior-changing execution work requires approval and governance updates.

## Related references
- @./gate-framework-contract.md
- @.specify/memory/freeze/frozen-thresholds.md
- @./financial-safety-policy.md
