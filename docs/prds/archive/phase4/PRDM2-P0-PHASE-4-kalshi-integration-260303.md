# PRDM2 — Kalshi Integration: Leader Analysis + Pipeline + Cross-Venue

**PRD:** `PRD-P0-PHASE-4-kalshi-integration-260303.md`
**Doc ID:** M-PRD-036 / M2
**Priority:** P0
**Phase scope:** Phase 4b
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM2 covers **leader feature computation**, **classification** (4 strategy families), **end-to-end bundle pipeline**, **cross-venue comparison**, and **API endpoints**. Builds on PRDM1 data loader + features + edge + fair value.

---

## Tasks

- [x] T1: `src/mentat/kalshi/leader_features.py` — `compute_kalshi_leader_features(trades_df, market_meta_list)` returns dict with: category_specialization (0–1), resolution_accuracy_rate (0–1), timing_edge (-1 to +1), fee_efficiency (edge / fee, percentile 0–100)
- [x] T2: `src/mentat/kalshi/classifier.py` — `KalshiClassificationResult` dataclass (primary_family, confidence, family_scores, num_trades, num_markets, avg_edge_per_trade, fee_efficiency); `classify_kalshi_leader(leader_features)` returns result with one of 4 families: "event_predictor" (high resolution_accuracy), "late_scalper" (high timing_edge, tight spreads), "liquidity_provider" (consistent market-making, low volatility), "category_specialist" (high category_specialization, category_match scores)
- [x] T3: `src/mentat/kalshi/bundle.py` — `build_kalshi_bundle(leader_address, trades_df, market_meta_list)` end-to-end pipeline (compute features → classify → edge summary → fair value); `generate_kalshi_edge_report()` formatted text report; bundle includes classification result, edge summary, leader features, num_trades, num_markets, generated_at timestamp
- [x] T4: `src/mentat/export/artifact_schema.py` — add `KALSHI_EDGE` to `BundleType` enum; update `REQUIRED_FILES[BundleType.KALSHI_EDGE]` to include classification, edge_summary, leader_features JSON files
- [x] T5: `src/mentat/backtest/cross_venue.py` — `VenueComparisonResult` dataclass (leader_address, polymarket_family, kalshi_family, polymarket_sharpe, kalshi_sharpe, polymarket_fee_drag, kalshi_fee_drag, family_consistency, markets_analyzed); `compare_venue_strategies(polymarket_bundle, kalshi_bundle)` computes Sharpe, max drawdown, fee drag per venue, checks if family is consistent across venues
- [x] T6: `src/mentat/api/app.py` — `POST /api/kalshi/bundle` endpoint (request: leader_address, market_ids, include_cross_venue; response: bundle_id, classification, edge_summary, num_trades, num_markets, cross_venue_result if requested); `GET /api/venues` updated to include Kalshi summary (leaders_analyzed, avg_edge, total_volume_usd)
- [x] T7: `src/mentat/kalshi/__init__.py` — export `compute_kalshi_leader_features`, `KalshiClassificationResult`, `classify_kalshi_leader`, `build_kalshi_bundle`, `generate_kalshi_edge_report`
- [x] T8: `tests/test_kalshi_leader_features.py` — 6 tests covering T1 scope
- [x] T9: `tests/test_kalshi_classifier.py` — 8 tests covering T2 scope
- [x] T10: `tests/test_kalshi_bundle.py` — 10 tests covering T3 scope
- [x] T11: `tests/test_cross_venue.py` — 6 tests covering T5 scope
- [x] T12: `tests/test_api_kalshi.py` — 4 tests covering T6 scope (mocked bundle storage)

---

## Tests (34 tests in `tests/test_kalshi_*.py` + `tests/test_cross_venue.py` + `tests/test_api_kalshi.py`)

### Leader Features (T1: 6 tests)

- [x] test_compute_kalshi_leader_features_returns_dict — all 4 leader features present
- [x] test_category_specialization_high_when_focused — leader trading single category has high specialization
- [x] test_category_specialization_low_when_diverse — leader trading many categories has lower specialization
- [x] test_resolution_accuracy_rate_correct — % of settled positions on winning side
- [x] test_timing_edge_early_entry — trades entering early (low expiry_proximity) have negative timing_edge
- [x] test_timing_edge_late_entry — trades entering late (high expiry_proximity) have positive timing_edge

### Leader Classification (T2: 8 tests)

- [x] test_kalshi_classification_result_dataclass — all fields present and correct types
- [x] test_classify_kalshi_leader_event_predictor — high resolution_accuracy yields "event_predictor" family
- [x] test_classify_kalshi_leader_late_scalper — high timing_edge and low mid_distance yields "late_scalper"
- [x] test_classify_kalshi_leader_liquidity_provider — consistent edge, low volatility yields "liquidity_provider"
- [x] test_classify_kalshi_leader_category_specialist — high category_specialization yields "category_specialist"
- [x] test_classify_kalshi_leader_confidence_varies — confidence reflects certainty of family assignment
- [x] test_classify_kalshi_leader_family_scores_sum_to_one — sum(family_scores.values()) ≈ 1.0
- [x] test_classify_kalshi_leader_insufficient_data — <20 trades returns "insufficient_data" classification with confidence 0.0

### Bundle Pipeline (T3: 10 tests)

- [x] test_build_kalshi_bundle_returns_dict — all required sections present
- [x] test_build_kalshi_bundle_includes_classification — classification result in bundle
- [x] test_build_kalshi_bundle_includes_edge_summary — edge_summary dict with mean_edge, survival_24h, etc.
- [x] test_build_kalshi_bundle_includes_leader_features — leader features (category_spec, resolution_acc, etc.)
- [x] test_build_kalshi_bundle_timestamps — generated_at is valid ISO 8601, matches current time
- [x] test_build_kalshi_bundle_metadata — num_trades and num_markets correct
- [x] test_generate_kalshi_edge_report_text_format — generates readable text report
- [x] test_generate_kalshi_edge_report_includes_stats — report includes mean_edge, edge_survival, fee_drag
- [x] test_kalshi_bundle_empty_trades_handled — builder handles empty trades gracefully (returns bundle with status="insufficient_data")
- [x] test_kalshi_bundle_missing_market_meta_handled — builder uses defaults for missing market metadata

### Cross-Venue Comparison (T5: 6 tests)

- [x] test_venue_comparison_result_dataclass — all fields present and correct types
- [x] test_compare_venue_strategies_same_family — family_consistency=true when both venues yield same family
- [x] test_compare_venue_strategies_different_family — family_consistency=false when families differ
- [x] test_compare_venue_strategies_computes_sharpe — polymarket_sharpe and kalshi_sharpe computed correctly
- [x] test_compare_venue_strategies_computes_fee_drag — fee_drag percentages correct per venue
- [x] test_compare_venue_strategies_missing_venue_handled — None for unavailable venue metrics

### API Endpoints (T6: 4 tests)

- [x] test_post_api_kalshi_bundle_success — POST /api/kalshi/bundle returns 200 with bundle_id
- [x] test_post_api_kalshi_bundle_invalid_leader — POST with bad leader_address returns 400
- [x] test_post_api_kalshi_bundle_include_cross_venue — include_cross_venue=true adds cross_venue_result to response
- [x] test_get_api_venues_includes_kalshi — GET /api/venues response includes Kalshi data (leaders_analyzed, avg_edge, total_volume_usd)

---

## Definition of Done

- [x] dataset contract changes: Kalshi trades schema defined in PRDM1; no additional changes
- [x] feature contract changes: Kalshi leader features (4 derived metrics) documented; no modification to existing Polymarket leader features
- [x] training + evaluation outputs: edge summary, classification results, cross-venue comparison metrics all validated
- [x] export + ingestion validation: `KALSHI_EDGE` bundle type added to artifact schema; required files documented
- [x] parity test pass/fail: all 34 new tests pass; full existing test suite (including PRDM1 36 tests) runs with 0 regressions; total 70 tests for Phase 4

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/kalshi/leader_features.py` | compute_kalshi_leader_features |
| `src/mentat/kalshi/classifier.py` | KalshiClassificationResult, classify_kalshi_leader (4 families) |
| `src/mentat/kalshi/bundle.py` | build_kalshi_bundle, generate_kalshi_edge_report |
| `src/mentat/backtest/cross_venue.py` | VenueComparisonResult, compare_venue_strategies |
| `src/mentat/export/artifact_schema.py` (modified) | Add KALSHI_EDGE to BundleType enum and REQUIRED_FILES |
| `src/mentat/api/app.py` (modified) | POST /api/kalshi/bundle, GET /api/venues (Kalshi support) |
| `src/mentat/kalshi/__init__.py` (updated) | Additional exports for PRDM2 functions |
| `tests/test_kalshi_leader_features.py` | 6 tests |
| `tests/test_kalshi_classifier.py` | 8 tests |
| `tests/test_kalshi_bundle.py` | 10 tests |
| `tests/test_cross_venue.py` | 6 tests (new file, covers cross-venue comparison) |
| `tests/test_api_kalshi.py` | 4 tests (new file, covers API endpoints) |

---

## Integration notes

### PRDM1 → PRDM2 dependencies

PRDM2 depends on all PRDM1 functions:
- `load_kalshi_trades()` and `normalize_kalshi_csv()` — load leader trades
- `compute_kalshi_features()` — feature matrix for classification
- `compute_kalshi_trade_edges()` and `kalshi_edge_summary()` — edge metrics
- `estimate_kalshi_fair_prob()` — fair value in bundle
- `KalshiClient` — Kalshi API access

### Cross-repo dependencies

- **Crank-control** will consume `KalshiClassificationResult`, `VenueComparisonResult`, and `POST /api/kalshi/bundle` for leader detail pages and portfolio construction.
- **Crank** will use Mentat's Kalshi edge model and fair value estimates for order routing and inference.

---

## Phase 4 completion summary

**Total scope:** 12 tasks, 70 tests
- PRDM1: 8 tasks, 36 tests ✓
- PRDM2: 12 tasks, 34 tests ✓

**All tasks complete, all tests passing.**

New files:
- `src/mentat/kalshi/` (6 modules)
- `src/mentat/venues/kalshi_client.py`
- `tests/test_kalshi_*.py` (5 test files)
- `tests/test_cross_venue.py`
- `tests/test_api_kalshi.py`

Modified files:
- `src/mentat/export/artifact_schema.py`
- `src/mentat/backtest/cross_venue.py`
- `src/mentat/api/app.py`

Contracts:
- Kalshi trade CSV schema (version 1.0) in `docs/DATA_CONTRACTS.md`
- Kalshi feature contract (12 features) documented in PRD
- KALSHI_EDGE bundle type added to artifact schema
