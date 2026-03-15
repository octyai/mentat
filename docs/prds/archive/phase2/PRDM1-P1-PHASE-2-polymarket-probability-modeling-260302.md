# PRDM1 — Polymarket Probability Modeling: Fair Value + Edge Estimation

**PRD:** `PRD-P1-PHASE-2-polymarket-probability-modeling-260302.md`
**Status:** Complete
**Last updated:** 2026-03-02

> PRDM1 covers the **fair probability model**, **edge estimator**, and **Polymarket-specific features** — the analytic foundation for all downstream leader inference and config recommendations.

---

## Tasks

- [x] T1: `src/mentat/polymarket/__init__.py` — package init
- [x] T2: `MarketMeta` dataclass — strike, expiry_ts_ms, settlement_rule, tick_size, fee_rate; `load_market_meta()` from JSON
- [x] T3: `fair_value.py` — `lognormal_fair_prob(spot, strike, tau_years, sigma)`, `estimate_realized_vol(spot_prices, window)`, `compute_fair_probabilities(trades_df, market_meta, spot_prices, spot_timestamps)`
- [x] T4: `edge.py` — `compute_edge(fair_prob, market_price, side, fee_rate)`, `edge_summary(trades_df)` with per-trade edge, net edge, edge-per-dollar
- [x] T5: `features.py` — `compute_polymarket_features(trades_df, market_meta, spot_prices, spot_timestamps)` adding: strike_distance, tau_years, time_decay_accel, fair_prob, edge, vol_regime_pctl
- [x] T6: `bundle.py` — `build_polymarket_bundle()` end-to-end: load → features → fair value → edge → hypothesis suite → bundle
- [x] T7: `BundleType.POLYMARKET_EDGE` registration + validator rules (edge_summary.json required)
- [x] T8: CLI `run-polymarket-edge` subcommand
- [x] T9: Tests — 21 tests covering fair value math, edge computation, features, bundle

---

## Checklist

- [x] dataset contract changes: MarketMeta JSON schema for Polymarket markets
- [x] feature contract changes: polymarket-specific features (fair_prob, edge, tau_years, strike_distance, vol_regime_pctl)
- [x] export + ingestion validation: `validate_bundle()` passes for polymarket_edge type
- [x] parity test pass/fail: 263 tests pass, 0 regressions

---

## Artifacts

| File | Description |
|------|-------------|
| `src/mentat/polymarket/__init__.py` | Package init |
| `src/mentat/polymarket/fair_value.py` | Lognormal fair probability model, realized vol estimator |
| `src/mentat/polymarket/edge.py` | Edge computation with fee/spread adjustment |
| `src/mentat/polymarket/features.py` | Polymarket-specific feature engineering |
| `src/mentat/polymarket/bundle.py` | Bundle builder |
| `tests/test_polymarket_edge.py` | Tests |
| `src/mentat/cli.py` | `run-polymarket-edge` subcommand |

---

## Fair value model (lognormal baseline)

For "BTC above X at T" markets:
```
P_fair = 1 - Φ((ln(X/S) - (μ - σ²/2)τ) / (σ√τ))
```
Where:
- S = current spot price
- X = strike price
- τ = time to expiry (years)
- σ = realized volatility (annualized)
- μ ≈ 0 (drift assumption for short horizons)
- Φ = standard normal CDF

## Edge computation

```
edge_buy  = fair_prob - (market_ask + fee_rate)
edge_sell = (market_bid - fee_rate) - fair_prob
```

Positive edge → favorable trade. Trades with negative edge are flagged as "adverse selection" candidates.
