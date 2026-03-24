# Naming and Units Convention

**Load when:** naming fields, structs, metrics, DTOs, configs, or probability-market code.

## Core rule
Names MUST make units explicit. Ambiguous financial variables are defects.

## Field suffixes
| Suffix | Meaning | Example |
|---|---|---|
| `_pct` | decimal fraction | `max_drawdown_pct` |
| `_bps` | integer basis points | `spread_bps` |
| `_usd` | USD notional | `min_position_size_usd` |
| `_ms` | milliseconds | `book_age_ms` |
| `_ticks` | tick counts | `spread_ticks` |
| `_price` | token or venue price domain | `best_bid_price` |
| `_prob` | probability domain [0,1] | `implied_prob` |
| `_count` | integer count | `retry_count` |
| `_mult` | multiplier | `size_mult` |
| `_frac` | fraction [0,1] | `fill_frac` |

## Boolean prefixes
Use standard boolean prefixes:
- `is_`
- `can_`
- `enable_`
- `has_`

## Probability-market unit rules
- Probability-market token prices are in [0,1] token-price units.
- Ticks are primary discrete execution units.
- Bps are diagnostics or cross-venue reporting units, not primary decision variables for probability-market execution.
- Human-facing text may say cents, but implementation fields should not use cents as the primary canonical unit.

## Enum conventions
- gate decisions: `Pass`, `Degrade`, `Reject`
- latency tiers: `S`, `A`, `B`
- severity: `Info`, `Warning`, `Critical`

## Config section naming
Use clear TOML section paths and venue or domain prefixes rather than flat catch-all sections.

## Anti-patterns
Do not:
- use `_cents` as a canonical suffix in probability-market execution code
- mix [0,1] token price with [0,100] percentage in the same field family
- use raw `f64` for values whose units are not obvious
- name booleans without standard prefixes

## Related references
- @./metrics-and-observability-convention.md
- @./execution-policy.md
