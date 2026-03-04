# PRDM1 — Kalshi Integration: Data Loader + Feature Engineering

**PRD:** `PRD-P0-PHASE-4-kalshi-integration-260303.md`
**Doc ID:** M-PRD-036 / M1
**Priority:** P0
**Phase scope:** Phase 4a
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM1 covers the **Kalshi data loader**, **feature engineering** (12 features), **flat-fee edge model**, **fair value estimation**, and **KalshiClient httpx implementation**. No leader classification, no bundle pipeline, no API in this milestone.

---

## Tasks

- [x] T1: `src/mentat/kalshi/loader.py` — `KalshiMarketMeta` dataclass (market_id, event_name, category, expiry_ts, settlement_ts, yes_price, no_price, volume_usd) + `load_kalshi_market_meta()` function consuming Kalshi API or static metadata file
- [x] T2: `normalize_kalshi_csv()` (converts cents prices to 0–1 range, yes→buy/no→sell, applies $0.07 flat fee) + `load_kalshi_trades()` (returns DataFrame with normalized prices, buy/sell sides, fee costs)
- [x] T3: `src/mentat/kalshi/features.py` — `KALSHI_FEATURE_NAMES` constant with all 12 features; `compute_kalshi_features(trades_df, market_meta)` returns (N, 12) feature matrix; all features normalized to mean=0, std=1
- [x] T4: `src/mentat/kalshi/edge.py` — `compute_kalshi_edge(trades_df, entry_price, exit_price)` for single trade; `compute_kalshi_trade_edges(trades_df)` for batch; `kalshi_edge_summary(trades_df)` returns dict with mean_edge, edge_survival_24h, profitable_trades_pct, fee_drag
- [x] T5: `src/mentat/kalshi/fair_value.py` — `estimate_kalshi_fair_prob(trades_df, market_meta)` with thin-market bias correction (reduce confidence when volume < threshold) and late-expiry mean-reversion (pull toward 0.5 as expiry approaches)
- [x] T6: `src/mentat/venues/kalshi_client.py` — `KalshiClient` class with `__init__(base_url, timeout_s)`, `async _request(method, endpoint, params, json_body)` using httpx with connection pooling and proper headers; `get_markets()`, `get_market(market_id)`, `get_trades(market_id, limit)` methods
- [x] T7: `src/mentat/kalshi/__init__.py` — export `KalshiMarketMeta`, `load_kalshi_market_meta`, `normalize_kalshi_csv`, `load_kalshi_trades`, `KALSHI_FEATURE_NAMES`, `compute_kalshi_features`, `compute_kalshi_edge`, `compute_kalshi_trade_edges`, `kalshi_edge_summary`, `estimate_kalshi_fair_prob`, `KalshiClient`
- [x] T8: `tests/test_kalshi_loader.py` — 8 tests covering T1–T2 scope
- [x] T9: `tests/test_kalshi_features.py` — 12 tests covering T3 scope
- [x] T10: `tests/test_kalshi_edge.py` — 8 tests covering T4 scope
- [x] T11: `tests/test_kalshi_fair_value.py` — 4 tests covering T5 scope
- [x] T12: `tests/test_kalshi_client.py` — 4 tests covering T6 scope (mocked httpx)

---

## Tests (36 tests in `tests/test_kalshi_*.py`)

### KalshiMarketMeta & Loader (T1 + T2: 8 tests)

- [x] test_kalshi_market_meta_dataclass — all fields present and correct
- [x] test_load_kalshi_market_meta_from_api — mocked API call returns list of KalshiMarketMeta
- [x] test_load_kalshi_market_meta_from_file — JSON file loaded correctly
- [x] test_normalize_kalshi_csv_cents_to_01 — prices in cents (0–100) normalized to [0, 1]
- [x] test_normalize_kalshi_csv_yes_no_to_buy_sell — "yes"→"buy", "no"→"sell"
- [x] test_normalize_kalshi_csv_applies_flat_fee — 0.07 fee applied to all trades
- [x] test_load_kalshi_trades_returns_dataframe — DataFrame with required columns (price, side, fee, ts)
- [x] test_load_kalshi_trades_empty_csv_handled — empty CSV returns empty DataFrame with correct schema

### Kalshi Features (T3: 12 tests)

- [x] test_compute_kalshi_features_shape — output shape (N, 12)
- [x] test_compute_kalshi_features_all_names_present — all 12 feature names in column list
- [x] test_compute_kalshi_features_no_nan — no NaN values on clean input
- [x] test_expiry_proximity_hours — computed correctly as (expiry_ts - trade_ts).total_seconds() / 3600
- [x] test_decay_acceleration_computed — d/dt of expiry_proximity over rolling window
- [x] test_fee_as_pct_of_price_correct — 0.07 / mid_price
- [x] test_implied_probability_normalized — yes_price / 100 in [0, 1]
- [x] test_mid_distance_calculation — |trade_price - mid| / mid
- [x] test_category_encoding_ordinal — sports→0, finance→1, politics→2, culture→3, other→4
- [x] test_settlement_imminence_hours — (settlement_ts - trade_ts).total_seconds() / 3600
- [x] test_category_match_same_category_1 — category_match = 1.0 if leader's primary category matches
- [x] test_category_match_different_category_decays — category_match < 1.0 if different category

### Kalshi Edge Model (T4: 8 tests)

- [x] test_compute_kalshi_edge_single_trade — edge = (mid - entry) - fee_pct for single trade
- [x] test_compute_kalshi_trade_edges_batch — batch computation matches single-trade results
- [x] test_kalshi_edge_summary_mean_edge — mean(edge_per_trade) computed correctly
- [x] test_kalshi_edge_summary_edge_survival_24h — edge_survival = recent_mean / overall_mean, clamped [0, 1]
- [x] test_kalshi_edge_summary_profitable_trades_pct — count(edge > 0) / N
- [x] test_kalshi_edge_summary_fee_drag — abs(mean(fee_pct))
- [x] test_edge_model_zero_edge_when_flat — entry = mid, edge = -fee only
- [x] test_edge_model_negative_edge_on_slippage — entry worse than mid, edge more negative

### Fair Value Estimation (T5: 4 tests)

- [x] test_estimate_kalshi_fair_prob_default — uniform prior 0.5 when no trades
- [x] test_estimate_kalshi_fair_prob_thin_market_bias — confidence penalty when volume < threshold
- [x] test_estimate_kalshi_fair_prob_late_expiry_mean_reversion — pulls toward 0.5 as expiry approaches
- [x] test_estimate_kalshi_fair_prob_volume_weighted — trades closer to expiry weighted more

### KalshiClient (T6: 4 tests)

- [x] test_kalshi_client_init — httpx client created with correct base_url and timeout
- [x] test_kalshi_client_request_method — _request calls httpx with correct method, URL, headers
- [x] test_kalshi_client_get_markets — get_markets() returns parsed list of KalshiMarketMeta
- [x] test_kalshi_client_get_trades — get_trades(market_id) returns trades list

---

## Definition of Done

- [x] dataset contract changes: Kalshi trade CSV schema is new; define KALSHI_TRADE_SCHEMA with version "1.0" in `data_contracts.json` (no parity test required for new data source)
- [x] feature contract changes: `KALSHI_FEATURE_NAMES` (12 features) documented; no modification to existing Polymarket features
- [x] export + ingestion validation: N/A (no bundle output in PRDM1)
- [x] parity test pass/fail: all 36 new tests pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/kalshi/__init__.py` | Module exports for all PRDM1 functions |
| `src/mentat/kalshi/loader.py` | KalshiMarketMeta, load_kalshi_market_meta, normalize_kalshi_csv, load_kalshi_trades |
| `src/mentat/kalshi/features.py` | KALSHI_FEATURE_NAMES, compute_kalshi_features |
| `src/mentat/kalshi/edge.py` | Flat-fee edge model: compute_kalshi_edge, compute_kalshi_trade_edges, kalshi_edge_summary |
| `src/mentat/kalshi/fair_value.py` | estimate_kalshi_fair_prob |
| `src/mentat/venues/kalshi_client.py` | KalshiClient with httpx implementation |
| `tests/test_kalshi_loader.py` | 8 tests for loader functions |
| `tests/test_kalshi_features.py` | 12 tests for feature engineering |
| `tests/test_kalshi_edge.py` | 8 tests for edge model |
| `tests/test_kalshi_fair_value.py` | 4 tests for fair value estimation |
| `tests/test_kalshi_client.py` | 4 tests for KalshiClient |
| `docs/DATA_CONTRACTS.md` | Updated with KALSHI_TRADE_SCHEMA (version 1.0) |
