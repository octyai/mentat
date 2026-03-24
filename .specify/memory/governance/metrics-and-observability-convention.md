# Metrics and Observability Convention

**Load when:** adding, renaming, or reviewing Prometheus metrics, Grafana dashboards, labels, alerts, or structured decision telemetry.

## Namespace prefixes
Use explicit namespace prefixes by domain:
- `crank_polymarket_*`
- `crank_copytrade_polymarket_*`
- `crank_quant_polymarket_*`

Short-form dashboard aliases may use:
- `crank_pm_*`
- `crank_copytrade_pm_*`
- `crank_quant_pm_*`

## Required metric families
### Gate metrics
- `*_gate_decisions_total{gate_id, decision}`
- `*_gate_reject_total{gate_id, reason}`
- `*_gate_degrade_total{gate_id, reason}`
- `*_gate_eval_latency_ms{gate_id}`
- `*_gate_size_mult{gate_id}`

### Required system metrics
Emit and preserve clear semantics for metrics such as:
- `book_age_ms`
- `leader_lag_ms`
- `spread_ticks`
- `slip_abs`
- `cost_total`
- `edge_net`
- `open_exposure_pct`
- `single_market_exposure_pct`
- `free_collateral_pct`
- `ttr_bucket_exposure_pct`
- `category_exposure_pct`
- `latency_ms`
- `throttle_total`

## Label rules
Use stable labels:
- `gate_id`, not `gate`
- `decision` using `Pass`, `Degrade`, `Reject`
- `tier` using `S`, `A`, `B`
- `bucket` for frozen TTR sets
- `verdict` only when the metric truly expresses a higher-level final decision

## Dashboard variables
Prefer stable dashboard variables such as:
- `$gate`
- `$ttr_bucket`
- `$interval`

## Naming rules
Metric names should preserve the same suffix and unit conventions used in code and config.

## Notes
- Category exposure is observe-only unless governance explicitly promotes it into enforcement.
- Placeholder metrics should be marked clearly and not confused with emitted production telemetry.

## Related references
- @./naming-and-units-convention.md
