# Feature Specification: Feature Engineering & Serving

**Feature Branch**: `007-features`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation via `speckit.sync.backfill`

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

## User Scenarios & Testing

### User Story 1 — Compute Features from Order Book Snapshots (Priority: P0)

As a researcher, I want to compute a feature vector from a raw order book snapshot so that models receive consistent, Crank-parity inputs.

**Acceptance Scenarios**:

1. **Given** a snapshot with `bid_prices, bid_qtys, ask_prices, ask_qtys`, **When** `compute_features(row)` runs, **Then** it returns a 1D float64 array of exactly 4 features: `[imbalance, spread_pct, bid_depth_5, ask_depth_5]`.
2. **Given** a snapshot with empty order book (no bids or asks), **When** `compute_features(row)` runs, **Then** `imbalance` and `spread_pct` are NaN, and depths are 0.
3. **Given** the formula `imbalance = (bid_qty - ask_qty) / (bid_qty + ask_qty)`, **When** bid_qty=2 and ask_qty=1, **Then** imbalance = 1/3 (matching Crank's `OrderBook::imbalance()`).

### User Story 2 — Batch Feature Computation with Windowed Features (Priority: P0)

As a researcher, I want to compute features for a DataFrame of snapshots, optionally with windowed aggregations, so that I can train models on historical data.

**Acceptance Scenarios**:

1. **Given** a DataFrame of N snapshots and `window_length=1`, **When** `compute_features_batch(df)` runs, **Then** it returns a 2D array of shape `(N, 4)`.
2. **Given** `window_length=5`, **When** `compute_features_batch(df)` runs, **Then** it returns shape `(N-4, 5)` with `imbalance_rolling_mean` as the 5th feature.
3. **Given** `window_length > 1`, **When** `feature_names(window_length)` is called, **Then** it returns `["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5", "imbalance_rolling_mean"]`.

### User Story 3 — Export Feature Config for Crank (Priority: P0)

As a researcher, I want to export a feature configuration JSON so that Crank's FeaturePipe can reconstruct the exact same feature vector at inference time.

**Acceptance Scenarios**:

1. **Given** feature names and optional normalization stats, **When** `export_feature_config(path)` runs, **Then** it writes a JSON file with `feature_names`, `window_length`, and optionally `normalization` and `research_features` sections.
2. **Given** `research_entity_id="polymarket"`, **When** the config is exported, **Then** the JSON includes a `research_features` section with fully qualified names like `"research.polymarket.brier_score"`.
3. **Given** a previously exported config, **When** `load_feature_config(path)` runs, **Then** it returns an identical dict (roundtrip fidelity).

### User Story 4 — Compute Feature Importance from Trained Models (Priority: P1)

As a researcher, I want to extract feature importance from trained models so that I can understand which features drive predictions.

**Acceptance Scenarios**:

1. **Given** a fitted RandomForest model, **When** `compute_feature_importance(model, feature_names)` runs, **Then** it returns a dict mapping each feature name to its `feature_importances_` value.
2. **Given** a fitted LogisticRegression model, **When** importance is computed, **Then** it uses absolute coefficient values.
3. **Given** an MLP model, **When** importance is computed, **Then** it uses mean absolute first-layer weights.
4. **Given** an unsupported model type, **When** importance is computed, **Then** it returns None.

### User Story 5 — Build Feature Importance Bundle with Stability Analysis (Priority: P1)

As a researcher, I want a full feature importance pipeline that computes overall importance, fold-level stability, and per-regime breakdowns, packaged as a validated bundle.

**Acceptance Scenarios**:

1. **Given** a Parquet data file, **When** `build_feature_importance_bundle()` runs, **Then** it loads data, computes features/labels, trains models, computes fold importances, stability, per-regime importances, writes a validated FEATURE_IMPORTANCE bundle.
2. **Given** 5-fold expanding-window importance, **When** stability is computed, **Then** `compute_importance_stability()` returns per-feature Spearman rank stability scores in [0, 1].
3. **Given** regime definitions, **When** per-regime importance is computed, **Then** `compute_regime_importances()` trains a model per regime and returns per-regime importance dicts.

### User Story 6 — Prepare Temporal Feature Sequences (Priority: P1)

As a researcher, I want to convert batch features into 3D temporal sequences so that I can train attention/RNN models.

**Acceptance Scenarios**:

1. **Given** a DataFrame with features and labels, **When** `prepare_temporal_features(df, feature_names, window_length=10)` runs, **Then** it returns a 3D array of shape `(n_samples, 10, n_features)`.
2. **Given** the output, **When** labels are extracted, **Then** each label corresponds to the last row in its window (no look-ahead).
3. **Given** a 3D array, **When** `flatten_temporal_features(X_3d)` runs, **Then** it returns shape `(n_samples, window_length * n_features)`.

### User Story 7 — Compute Regime-Oriented Technical Indicators (Priority: P1)

As a researcher, I want an OHLCV-based indicator pipeline so that regime labeling has rich technical features.

**Acceptance Scenarios**:

1. **Given** a DataFrame with `open, high, low, close, volume`, **When** `feature_pipeline(df)` runs, **Then** it computes 17 features including `ret, rv_24h, rv_pctl, adx_14, rsi_14, volume_z, bb_width, drawdown_30d, hurst, trend_slope_1d`.
2. **Given** daily data (`is_daily=True`), **When** the pipeline runs, **Then** period calculations use 1 period per day.
3. **Given** 4-hour data (`is_daily=False`), **When** the pipeline runs, **Then** period calculations use 6 periods per day.

### User Story 8 — Resolve Named Feature Sets (Priority: P2)

As a researcher, I want to reference named feature subsets so that I can easily experiment with different feature combinations.

**Acceptance Scenarios**:

1. **Given** `feature_sets=["imbalance_spread"]`, **When** `resolve_feature_names()` runs, **Then** it returns `["imbalance", "spread_pct"]`.
2. **Given** `feature_sets=["default"]` with `window_length=5`, **When** resolved, **Then** it includes `imbalance_rolling_mean`.
3. **Given** an unknown set name, **When** resolved, **Then** it raises `ValueError`.

### User Story 9 — Feature Serving with Cache and Contract Validation (Priority: P1)

As an operator, I want features served with caching, contract validation, and normalization so that inference requests are fast and correct.

**Acceptance Scenarios**:

1. **Given** a feature cache with `max_size=100`, **When** 101 entries are inserted, **Then** LRU eviction removes the oldest entry.
2. **Given** a registered model config, **When** `FeatureContractValidator.validate(features)` runs, **Then** it returns `{valid: True}` if all required features are present.
3. **Given** normalization params (mean, std), **When** `FeatureNormalizer.normalize(features)` runs, **Then** each feature is z-scored: `(value - mean) / std`.

### User Story 10 — Feature Store Registry and Point-in-Time Retrieval (Priority: P1)

As a researcher, I want a feature store with registration, versioning, point-in-time retrieval, and lineage tracking so that features are discoverable and reproducible.

**Acceptance Scenarios**:

1. **Given** a registered feature, **When** I query `get_point_in_time(entity_id, feature_names, as_of_ms)`, **Then** it returns the most recent value at or before `as_of_ms` (no look-ahead).
2. **Given** a feature with lineage, **When** I query lineage, **Then** I get source_type, source_id, and transformation metadata.
3. **Given** a feature update, **When** description or metadata changes, **Then** the version is automatically bumped.

## Requirements

### Functional Requirements — Core Feature Pipeline

- **FR-001**: `FEATURE_NAMES` MUST be `["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5"]`. This is a Crank contract — changes require cross-repo coordination.
- **FR-002**: `WINDOW_LENGTH` MUST default to 1 (no history).
- **FR-003**: `imbalance` MUST be computed as `(bid_qty - ask_qty) / (bid_qty + ask_qty)` at best bid/ask. Returns NaN when order book is empty.
- **FR-004**: `spread_pct` MUST be computed as `(best_ask - best_bid) / mid * 100`. Returns NaN when order book is incomplete.
- **FR-005**: `bid_depth_5` and `ask_depth_5` MUST be the sum of quantities at the best 5 levels. Returns 0 for empty books.
- **FR-006**: When `window_length > 1`, `imbalance_rolling_mean` MUST be appended as the last feature (rolling mean of imbalance over the window).
- **FR-007**: `compute_features(row, window, window_length)` MUST return a 1D float64 numpy array matching the order of `feature_names(window_length)`.
- **FR-008**: `compute_features_batch(df, window_length)` MUST return a 2D array of shape `(len(df) - window_length + 1, n_features)` when `window_length > 1`.
- **FR-009**: `FEATURE_SETS` MUST define named subsets: `default`, `imbalance`, `spread`, `depth`, `imbalance_spread`.
- **FR-010**: `resolve_feature_names(sets, window_length)` MUST expand set names, deduplicate preserving first-occurrence order, and raise `ValueError` for unknown sets.

### Functional Requirements — Feature Config

- **FR-020**: `export_feature_config(path)` MUST write a JSON file with keys: `feature_names` (list), `window_length` (int), and optionally `normalization` (dict) and `research_features` (dict).
- **FR-021**: `normalization` schema MUST be `{feature_name: {"mean": float, "std": float}}`.
- **FR-022**: When `research_feature_names` is provided, the config MUST include a `research_features` section with `{"names": [...], "entity_id": str}`.
- **FR-023**: `load_feature_config(path)` MUST load and return the config dict with all sections.
- **FR-024**: `get_research_feature_names(entity_id)` MUST return `["research.{entity_id}.{key}" for key in VENUE_FEATURE_KEYS]`. Returns empty list if the research module is unavailable.

### Functional Requirements — Feature Importance

- **FR-030**: `compute_feature_importance(model, feature_names)` MUST support tree ensembles (`feature_importances_`), linear models (`|coef_|`), and MLP models (mean absolute first-layer weights). Returns None for unsupported models.
- **FR-031**: All importance values MUST be non-negative.
- **FR-032**: `compute_fold_importances(X, y, feature_names, n_folds)` MUST use expanding-window splits and return one importance dict per fold.
- **FR-033**: Folds with fewer than 10 training samples MUST be skipped.
- **FR-034**: `compute_importance_stability(fold_importances, feature_names)` MUST compute per-feature stability as `1 - (rank_std / max_std)` using Spearman rank correlation. Returns values in [0, 1].
- **FR-035**: `compute_regime_importances(X, y, feature_names, regime_ids)` MUST train per-regime models and return `{regime_name: {feature: importance}}`. Skips regimes with < 20 samples.
- **FR-036**: `generate_importance_report()` MUST produce markdown with sections: Method, Top-K, Stability Across Folds, and optional Per-Regime.
- **FR-037**: `build_feature_importance_bundle()` MUST produce a validated FEATURE_IMPORTANCE bundle with `feature_importance_bundle.json`, `report.md`, and `bundle.json`.
- **FR-038**: Bundle JSON MUST contain: `method`, `model_type`, `estimator`, `n_folds`, `n_features`, `feature_names`, `top_k`, `overall_importance`, `fold_importances`, `stability`, and optionally `regime_importances`.
- **FR-039**: Bundle build MUST use 70/30 train-test split for fold CV.

### Functional Requirements — Technical Indicators

- **FR-040**: `compute_atr(high, low, close, window)` MUST compute Average True Range using Wilder's smoothing.
- **FR-041**: `compute_adx(high, low, close, window)` MUST compute Average Directional Index with +DI/-DI via Wilder's smoothing.
- **FR-042**: `compute_rsi(close, window)` MUST compute RSI using exponential moving average. Returns values in [0, 100].
- **FR-043**: `compute_hurst(prices, max_lag)` MUST compute rolling Hurst exponent via R/S analysis with log-log regression.
- **FR-044**: `feature_pipeline(df_ohlcv, is_daily)` MUST compute 17 regime features from OHLCV data, adjusting period calculations based on `is_daily`.
- **FR-045**: Mocked features (`funding`, `spread_pct`, `funding_flip_rapid`) MUST be present as placeholders with documented mock values.

### Functional Requirements — Temporal Features

- **FR-050**: `prepare_temporal_features(df, feature_names, window_length, stride)` MUST produce a 3D array of shape `(n_samples, window_length, n_features)`.
- **FR-051**: Labels MUST be extracted from the last row of each window (no look-ahead bias).
- **FR-052**: Return tuple MUST include original DataFrame indices for traceability.
- **FR-053**: `flatten_temporal_features(X_3d)` MUST reshape from `(n, w, f)` to `(n, w*f)`.

### Functional Requirements — Feature Serving

- **FR-060**: `FeatureCache` MUST implement LRU eviction with configurable `max_size`.
- **FR-061**: `FeatureCache` MUST support TTL-based expiration.
- **FR-062**: `FeatureCache` MUST track hit/miss statistics.
- **FR-063**: `FeatureContractValidator` MUST validate feature dicts against registered model configs.
- **FR-064**: `FeatureNormalizer` MUST z-score features using registered per-model normalization params.
- **FR-065**: System MUST provide `GET /api/features/serving/metrics` returning serving and cache statistics.

### Functional Requirements — Feature Store

- **FR-070**: Feature store MUST support `register_feature()` returning a feature_id.
- **FR-071**: Feature store MUST support `list_features()` with optional status filter (active/deprecated).
- **FR-072**: Feature store MUST support `deprecate_feature()` changing status to "deprecated".
- **FR-073**: Feature store MUST support `create_feature_set()` grouping features by name.
- **FR-074**: `get_point_in_time(entity_id, feature_names, as_of_ms)` MUST return the most recent value at or before `as_of_ms` (no look-ahead guarantee).
- **FR-075**: `get_range(entity_id, feature_names, start_ms, end_ms)` MUST return sorted `[{timestamp_ms, value}]`.
- **FR-076**: Feature store MUST support lineage recording: `source_type`, `source_id`, `transformation`.
- **FR-077**: Feature updates MUST auto-bump version on change.
- **FR-078**: `seed_defaults()` MUST be idempotent — second call registers 0 new features.

### Non-Functional Requirements

- **NFR-001**: Feature computation MUST be deterministic — same input always produces same output.
- **NFR-002**: Feature names and order are Crank contracts — changes require cross-repo coordination documented in DATA_CONTRACTS.md.
- **NFR-003**: `compute_features()` MUST complete in < 1ms per snapshot for real-time inference.
- **NFR-004**: Point-in-time retrieval MUST guarantee no look-ahead (value <= as_of_ms).
- **NFR-005**: Feature importance bundle build MUST use `random_state` for reproducibility.

## Key Entities

- **FEATURE_NAMES**: Canonical ordered list of feature names (Crank contract).
- **FEATURE_SETS**: Named subsets for experimentation (default, imbalance, spread, depth, imbalance_spread).
- **FeatureCache**: LRU cache with TTL for serving.
- **FeatureContractValidator**: Validates feature dicts against model configs.
- **FeatureNormalizer**: Z-score normalization with registered params.
- **Feature Store**: Registry with definitions, sets, values, and lineage — PG-backed.

## Dependencies

- **Crank (cross-repo)**: Feature names, order, and formulas are the inference contract. Crank's `order_book.rs` mirrors `compute_features()`. Crank's `FeaturePipe` loads `feature_config.json`.
- **Spec 005 (Export)**: `importance.py` uses BundleWriter and BundleType.FEATURE_IMPORTANCE.
- **Spec 006 (Inference)**: `TRADE_FEATURE_NAMES` in inference/trade_features.py is a separate feature set for strategy inference (not order-book features).
- **Spec 008 (Polymarket)**: `config.py` conditionally imports `VENUE_FEATURE_KEYS` from polymarket/research_context.py for Phase 18C research features.
- **Labeling module**: `importance.py` imports `compute_forward_returns`, `label_direction`, `RegimeEvaluator`.
- **Loaders module**: `importance.py` imports `load_snapshots`, `load_snapshots_from_directory`.

## Success Criteria

- **SC-001**: Feature vector computed by `compute_features()` matches Crank's `OrderBook::imbalance()` for identical inputs.
- **SC-002**: Feature config roundtrip (export → load) is lossless.
- **SC-003**: Feature importance bundle passes `validate_bundle()` with zero errors.
- **SC-004**: Point-in-time retrieval never returns values after the requested timestamp.
- **SC-005**: Temporal feature preparation produces correct 3D shapes with labels from last row only.
- **SC-006**: Importance stability scores correctly identify stable vs unstable features across folds.

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- `indicators.py` mocks 3 features (`funding`, `spread_pct`, `funding_flip_rapid`) with placeholder values. These should be connected to real data sources.
- `compute_hurst()` uses a simplified R/S analysis approximation — may not match more rigorous implementations.
- `feature_pipeline()` outputs some derived categorical features (e.g., `bb_width_trend` as "expanding"/"stable") — these are string-valued, not numeric.
- The feature store tests use `_FSMockBackend` (in-memory dict/list) rather than real PG, so SQL edge cases may not be fully covered.
- `compute_feature_importance()` MLP support uses mean absolute first-layer weights — this is an approximation, not a proper attribution method.
- Feature serving components (`FeatureCache`, `FeatureContractValidator`, `FeatureNormalizer`) appear in tests but their production implementations live in `feature_store/` or are inline in the API app.
