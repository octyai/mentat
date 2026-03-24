# Repo Overlay — Crank

## Identity
Crank is the live trading runtime. It owns venue adapters, execution, risk gating, reconciliation, runtime truth, and backend machine-readable contracts.

## Boundary reminders
- Crank-Control and TUIs consume Crank contracts; they do not replace them.
- Mentat produces research, features, models, and promotion evidence; Crank decides what reaches runtime via approved promotion paths.
- Runtime correctness, financial correctness, and determinism outrank feature velocity.

## Always-load reminders
- Use Gitnexus before meaningful refactors or cross-cutting changes.
- Use Dragonfly for in-memory coordination and Postgres/TimescaleDB for persistence.
- There is no SQLite in the platform.
- When changing any financial implementation, update governance and policy docs with approval in the same workstream.
- Debug with scripts, fixtures, replays, or targeted tests before changing code unless the issue is extremely obvious and very low impact.

## Useful references
- `@.specify/memory/governance/execution-policy.md`
- `@.specify/memory/governance/risk-policy.md`
- `@.specify/memory/governance/control-plane-api-boundary-policy.md`
- `@.specify/memory/governance/rust-implementation-doctrine.md`
