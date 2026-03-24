# Repo Overlay — Crank-Control

## Identity
Crank-Control is the operator and control-plane UI. It owns presentation, operator workflows, dashboards, review surfaces, and control-plane interaction patterns.

## Boundary reminders
- Crank-Control consumes Crank APIs, events, and contracts.
- Crank-Control MUST NOT invent backend proxies, duplicate trading logic, or become a shadow runtime.
- If the UI needs more data or control, extend Crank contracts first.
- Crank-Control must render financial and risk state honestly; no fabricated values, silent client-side patching, or implicit semantic conversion.

## Always-load reminders
- Treat API, event, config, and metric contracts as owned by Crank.
- Coordinate cross-repo changes explicitly with Crank PRDs/tasks when UI work depends on new backend capability.
- Preserve unit clarity across ticks, bps, percentages, probabilities, price, and notional.
- Prefer thin clients over duplicated server behavior.

## Useful references
- `@.specify/memory/governance/control-plane-api-boundary-policy.md`
- `@.specify/memory/governance/repo-runtime-boundaries-policy.md`
- `@.specify/memory/governance/naming-and-units-convention.md`
- `@.specify/memory/governance/metrics-and-observability-convention.md`
