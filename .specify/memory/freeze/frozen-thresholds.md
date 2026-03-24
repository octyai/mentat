# Frozen Thresholds

## Status
Frozen thresholds are approval-bound values. They supersede general policy for the exact scopes they cover until replaced by a newer approved freeze document.

## When to load
Load this document when reviewing or modifying threshold parameters, throttle profiles, readiness gates, or computation logic tied to approved operating values.

## Freeze rules
- values in this document are frozen from the approved implementation baseline
- changes require explicit approval and a decision-register or freeze update entry
- do not change code values without updating this document in the same approved change set
- structural logic belongs in the gate framework contract; numeric approvals belong here

## Frozen areas
The current frozen areas include:
- copy-detection latency tiers
- book freshness tiers
- fill-policy drift tiers
- spread-tick thresholds and widening tolerance
- micro-jump thresholds
- quant signal freshness
- directional drift caps and upside compression rules
- market-context modifiers
- spread and friction tolerances
- depth gating values
- venue-integrity limits
- copytrade and quant throttle profiles
- copytrade sizing values
- fee-enabled midpoint rules
- portfolio risk caps
- time-to-resolution buckets
- leader concentration observe-only caps
- feature-flag default states
- Grafana alert rules
- shadow readiness gates and supporting minima

## Canonical approved values
For the current approved values, keep the detailed threshold table in this file or in an adjacent versioned freeze attachment. The imported threshold set from the approved master guide remains authoritative for these numeric values.

### Current imported set
This freeze covers the approved values from the existing threshold schedule, including the tier tables and formulas for latency, freshness, drift, spread, throttles, portfolio caps, TTR buckets, and shadow-readiness KPIs.

Because these values are long and operationally dense, they should remain as a dedicated freeze artifact rather than being duplicated into the constitution.

## Maintenance rule
When any threshold changes:
1. obtain approval
2. update this freeze doc first or in the same change set
3. update linked policies and dashboards as needed
4. note migration, rollout, and observability implications

## Related references
- @.specify/governance/gate-framework-contract.md
- @.specify/governance/risk-policy.md
- @.specify/governance/execution-policy.md
