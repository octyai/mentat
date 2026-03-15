# PRD — Quantitative API Wiring (Kelly, CVaR, Exec-Algo)

**Doc ID:** M-PRD-069
**Priority:** P0
**Phase scope:** Phase 8 — Track B
**Status:** Partial (archived 2026-03-15)
**Owner:** Crank (spec authored by Mentat)
**Platforms:** Crank (Rust trading engine)
**Last updated:** 2026-03-04

**Scope:** Wire three Mentat quantitative APIs into Crank's trading loop: Kelly criterion sizing, CVaR-based position limits, and optimal-split execution. These APIs were implemented in Phase 6 (M-PRD-052, M-PRD-053, M-PRD-055) but not yet consumed by Crank.

---

## Context

Phase 6 added three advanced analytics modules with HTTP APIs:

1. **Kelly criterion** (`POST /api/kelly/sizing`) — computes optimal position size as a fraction of bankroll given win rate, payoff ratio, and optional ruin constraint.
2. **Tail risk / CVaR** (`POST /api/tail-risk/cvar`) — computes Conditional Value-at-Risk for a return series, providing tail-loss bounds.
3. **Execution algorithms** (`POST /api/exec-algos/optimal-split`) — computes optimal order splitting given total size and Kyle's lambda.

These are fully tested and documented. Crank needs to call them at the right points in the trading loop.

---

## Requirements

### Kelly Criterion Wiring

1. **Integration point:** Position sizing module in Crank.
2. **When:** Before opening a new position, call `POST /api/kelly/sizing` with:
   - `win_probability`: from model prediction confidence
   - `win_loss_ratio`: from backtest or live metrics
   - `bankroll`: current portfolio value
3. **Usage:** Use returned `kelly_fraction` as position size multiplier. Apply half-Kelly by default (configurable).
4. **Fallback:** If API unavailable, fall back to fixed fraction sizing (configurable default).

### CVaR Position Limits

1. **Integration point:** Risk management module in Crank.
2. **When:** Periodically (configurable interval, default 5 minutes) or before opening positions.
3. **Call:** `POST /api/tail-risk/cvar` with recent return series.
4. **Usage:** If CVaR exceeds configured threshold, reduce max position size proportionally. If CVaR exceeds critical threshold, halt new position openings.
5. **Fallback:** If API unavailable, use last known CVaR value (cache with TTL).

### Optimal-Split Execution

1. **Integration point:** Order execution module in Crank.
2. **When:** Before executing orders larger than configured threshold (e.g., > 5% of daily volume).
3. **Call:** `POST /api/exec-algos/optimal-split` with `total_size`, `kyle_lambda` (from microstructure module), `n_slices`.
4. **Usage:** Split order into `optimal_slice_sizes` array, execute each slice with configured delay between slices.
5. **Response fields used:** `optimal_slice_sizes`, `expected_total_impact_bps`, `impact_savings_bps`.
6. **Fallback:** If API unavailable, use simple TWAP (equal slices).

---

## Non-goals

- No changes to Mentat APIs (they are stable from Phase 6).
- No real-time streaming of quant metrics (batch/request-response is sufficient).
- No portfolio-level optimization (per-position only).

---

## Interfaces / Contracts

### POST /api/kelly/sizing (Mentat)

**Request:**
```json
{
  "win_probability": 0.55,
  "win_loss_ratio": 1.5,
  "bankroll": 100000,
  "max_fraction": 0.25
}
```

**Response:**
```json
{
  "kelly_fraction": 0.1833,
  "half_kelly": 0.0917,
  "expected_growth_rate": 0.0084
}
```

### POST /api/tail-risk/cvar (Mentat)

**Request:**
```json
{
  "returns": [-0.01, 0.02, -0.03, 0.01, ...],
  "confidence_level": 0.95
}
```

**Response:**
```json
{
  "cvar_95": -0.045,
  "var_95": -0.032,
  "expected_shortfall": -0.045
}
```

### POST /api/exec-algos/optimal-split (Mentat)

**Request (query params):** `total_size`, `kyle_lambda`, `n_slices`, `reference_price`

**Response:**
```json
{
  "total_size": 10000.0,
  "n_slices": 10,
  "kyle_lambda": 0.0001,
  "optimal_slice_sizes": [1000.0, 1000.0, ...],
  "expected_total_impact_bps": 4.5,
  "naive_impact_bps": 50.0,
  "impact_savings_bps": 45.5
}
```

---

## Acceptance Criteria

- Kelly fraction used in position sizing with half-Kelly default
- CVaR threshold gates position sizes and can halt trading
- Optimal-split used for large orders with configurable threshold
- All three have graceful fallbacks when Mentat API unavailable
- Configuration via Crank config file (`[mentat.kelly]`, `[mentat.cvar]`, `[mentat.exec_algo]`)

---

## Risks

| Risk | Mitigation |
|------|------------|
| Mentat API latency delays trading decisions | Cache results with TTL; async pre-fetch on timer |
| Kelly fraction too aggressive | Half-Kelly default; configurable max_fraction cap |
| CVaR threshold too conservative in volatile markets | Regime-aware thresholds (future enhancement) |

---

## Cross-Repo Work Items

- `[repo: crank]` Implement Kelly/CVaR/exec-algo wiring in trading loop modules
- `[repo: mentat]` APIs already implemented and stable (Phase 6)
- Independent of M-PRD-067 (SSE) — uses request-response, not events
