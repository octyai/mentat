# Storage and Data Contract Policy

## Persistent stores
- Postgres and TimescaleDB are the durable stores.
- Dragonfly is the in-memory coordination and fast-state layer.
- SQLite is not part of the platform architecture.

## Source of truth
Facts must have one writable source of truth. Derived views must be rebuildable.

## Config and state ownership
### Static config
Static config contains deployment-time defaults, hard thresholds, feature flags, throttle profiles, immutable parameters, and environment-independent sizing or limit caps.

### Runtime state
Runtime state contains health, connection state, auth state, freshness, sequence tracking, reconnect state, gate state, degrade state, and other session-bound execution truth.

### Rolling metrics
Rolling metrics contain live medians, historical aggregates, residuals, z-scores, lag buckets, and other continuously recomputed statistics.

### Per-market cache
Per-market cache contains market metadata, tick size, fee-schedule version, complement mappings, executable depth tables, best bid/ask snapshots, and other rebuildable market-local state.

### Model outputs
Model outputs contain predictions, expected slippage, impact estimates, drift state, edge estimates, confidence limits, and inference-time diagnostics.

## Must not live in static config
Do not store the following as static config:
- rolling medians and live baselines
- current tier derived from runtime conditions
- freshness age, runtime counters, or session-local state
- model outputs or live inference artifacts
- dynamic thresholds that depend on current market conditions

## Contract discipline
Schema, event, and API changes require:
- migration plan
- compatibility review
- rollback stance
- index strategy
- cardinality consideration
- downstream consumer review

## Related references
- @./config-and-state-ownership-policy.md
- @./naming-and-units-convention.md
