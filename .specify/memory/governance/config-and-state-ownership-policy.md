# Config and State Ownership Policy

**Load when:** adding config fields, introducing runtime state, or deciding where a value belongs.

## Ownership model
### 1. Static config
Use static config for:
- hard thresholds and size caps
- throttle profiles and feature flags
- tier definitions and environment-independent defaults
- immutable deployment-time parameters

### 2. Runtime state
Use runtime state for:
- health, heartbeat, auth, and connection status
- latency tier and reconnect state
- book freshness and replay or sequence counters
- gate state and active degrade state

### 3. Rolling metrics
Use rolling metrics for:
- median spread baselines
- slippage residuals and maturity or activity inputs
- concentration metrics and residual z-scores
- lag bucket statistics and historical aggregates

### 4. Per-market cache
Use per-market cache for:
- tick size and fee-schedule version
- market metadata and best bid/ask
- executable depth tables and freshness markers
- complement mappings and market-local rebuildable state

### 5. Model outputs
Use model outputs for:
- expected slippage and total cost estimates
- edge estimates and maturity or activity scores
- drift state, severity, and impact estimates
- confidence caps and prediction variance

## Prohibited placement
The following MUST NOT live in static config:
- rolling medians
- live-derived tiers
- freshness age
- model outputs
- market-condition-dependent thresholds
- runtime counters or ephemeral session data

## Decision rule
If a value changes because the market changed, the session changed, or inference changed, it is almost never static config.

## Related references
- @./storage-and-data-contract-policy.md
