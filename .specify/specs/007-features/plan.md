# Implementation Plan: Feature Engineering & Serving

**Branch**: `007-features` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

The features module is Mentat's core feature engineering layer — it transforms raw order book snapshots into numeric feature vectors consumed by ML models and Crank's inference runtime. The module spans four concerns: (1) a Crank-parity feature pipeline that computes order-book features matching Crank's Rust formulas exactly, (2) an OHLCV technical indicator pipeline for regime analysis, (3) feature importance analysis with fold stability and per-regime breakdowns, and (4) temporal feature preparation for sequence models. Supporting infrastructure includes feature config export (the Crank deployment contract), named feature sets for experimentation, and integration with the feature store for serving and point-in-time retrieval.

## Technical Context

**Language/Version**: Python 3.12+, NumPy, Pandas, SciPy, scikit-learn
**Primary Dependencies**:
- `numpy` — feature computation, array operations, temporal windowing
- `pandas` — batch feature computation, indicator pipeline
- `scipy.stats` — Spearman correlation for importance stability
- `scikit-learn` — LogisticRegression, Ridge, RandomForest, MLP for importance extraction
- `mentat.export` — BundleWriter, BundleType.FEATURE_IMPORTANCE for bundle packaging
- `mentat.labeling` — compute_forward_returns, label_direction, RegimeEvaluator for importance pipeline
- `mentat.loaders` — load_snapshots for data loading in importance pipeline

**Performance Goals**: `compute_features()` < 1ms per snapshot. `feature_pipeline()` scales linearly with OHLCV rows. Importance bundle build < 30s for typical datasets.

## Architecture

### Module Structure

```
src/mentat/features/
├── __init__.py          # Re-exports 8 public APIs
├── config.py            # Feature config export/load (Crank contract)
├── importance.py        # Feature importance + fold stability + bundle builder
├── indicators.py        # OHLCV technical indicators (ATR, ADX, RSI, Hurst)
├── pipeline.py          # Core feature pipeline (Crank-parity formulas)
└── temporal.py          # 3D temporal feature preparation

src/mentat/feature_store/  # Separate module — feature registry, serving, lineage
```

### Layered Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      CLI / API                               │
│  export-features, validate-bundle, /api/features/*           │
├─────────────────────────────────────────────────────────────┤
│                   Feature Serving                            │
│  FeatureCache (LRU+TTL), FeatureContractValidator,          │
│  FeatureNormalizer, /api/features/serving/metrics            │
├─────────────────────────────────────────────────────────────┤
│                   Feature Store                              │
│  Registry, feature_sets, point-in-time, range, lineage      │
├─────────────────────────────────────────────────────────────┤
│              Feature Engineering (this module)                │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │ Core Pipeline │  │ Indicators    │  │ Importance        │  │
│  │ pipeline.py   │  │ indicators.py │  │ importance.py     │  │
│  │ (Crank parity)│  │ (OHLCV→regime)│  │ (fold+regime)     │  │
│  └──────────────┘  └──────────────┘  └──────────────────┘  │
│  ┌──────────────┐  ┌──────────────┐                        │
│  │ Config Export │  │ Temporal      │                        │
│  │ config.py     │  │ temporal.py   │                        │
│  │ (Crank JSON)  │  │ (3D windows)  │                        │
│  └──────────────┘  └──────────────┘                        │
└─────────────────────────────────────────────────────────────┘
```

### Feature Computation Flow

```
Order Book Snapshot
  │  {bid_prices, bid_qtys, ask_prices, ask_qtys}
  │
  v
[1] Core Features (pipeline.py)
  │  imbalance = (bid_qty - ask_qty) / (bid_qty + ask_qty)
  │  spread_pct = (ask - bid) / mid * 100
  │  bid_depth_5 = Σ qty at best 5 bid levels
  │  ask_depth_5 = Σ qty at best 5 ask levels
  │
  v
[2] Windowed Features (if window_length > 1)
  │  imbalance_rolling_mean = mean(imbalance over window)
  │
  v
[3] Feature Vector → 1D float64 array
  │  Order matches FEATURE_NAMES (Crank contract)
  │
  v
[4] Export Config (config.py)
  │  JSON: feature_names, window_length, normalization, research_features
  │
  v
Crank FeaturePipe loads config → mirrors computation
```

### Importance Analysis Flow

```
Data (Parquet)
  │
  v
[1] Load Snapshots (loaders.py)
  │
  v
[2] Compute Features (pipeline.py / indicators.py)
  │
  v
[3] Compute Labels (labeling module)
  │  forward_returns → label_direction
  │
  v
[4] 70/30 Train-Test Split
  │
  v
[5] Overall Importance (compute_feature_importance)
  │  tree: feature_importances_
  │  linear: |coef_|
  │  MLP: mean abs first-layer weights
  │
  v
[6] Fold Importances (compute_fold_importances)
  │  expanding-window, skip folds < 10 samples
  │
  v
[7] Stability (compute_importance_stability)
  │  Spearman rank correlation across folds
  │  per_feature: 1 - (rank_std / max_std)
  │
  v
[8] Per-Regime Importances (optional)
  │  One model per regime, skip < 20 samples
  │
  v
[9] Bundle (BundleWriter → validate_bundle)
  │  feature_importance_bundle.json + report.md
```

### Consumer Map

| Consumer Module | What It Uses | Purpose |
|----------------|-------------|---------|
| `pipeline/run.py` | `compute_features`, `feature_names`, `export_feature_config` | Training pipeline feature computation |
| `backtest/runner.py` | `compute_features`, `feature_names` | Backtest feature computation |
| `export/onnx_export.py` | Feature count from `feature_names()` | ONNX input shape |
| `export/short_doc.py` | Feature names for documentation | Model documentation |
| `export/feature_stats.py` | Feature names for stats computation | Drift detection |
| `inference/trade_features.py` | (Independent feature set) | Strategy inference features |
| `labeling/regimes.py` | `feature_pipeline` from indicators | Regime labeling |
| `training/trainer.py` | `compute_features_batch` | Model training |
| `api/app.py` | Feature serving endpoints | API |

### Key Design Decisions

1. **Crank parity as contract**: Feature names, order, and formulas are documented as contracts. `imbalance`, `spread_pct`, `bid_depth_5`, `ask_depth_5` must match Crank's `order_book.rs` exactly. This is the fundamental guarantee that Mentat's training features match Crank's inference features.

2. **Named feature sets**: `FEATURE_SETS` enables experimentation (e.g., "imbalance_only" vs "default") without modifying the core pipeline. `resolve_feature_names()` handles deduplication and ordering.

3. **Expanding-window fold importance**: Unlike sliding windows, expanding windows use all available prior data — matching the production training scenario. Skip threshold (10 samples) prevents degenerate early folds.

4. **Spearman rank stability**: Uses rank correlation instead of raw value correlation because importance magnitudes vary across model types (tree vs linear). Rank stability answers "do the same features stay important?" regardless of scale.

5. **Research features as optional extension**: Phase 18C added `research_features` to the config without breaking the base contract. `get_research_feature_names()` fails safely (returns []) if the research module is unavailable.

6. **Wilder's smoothing in indicators**: ATR and ADX use Wilder's exponential smoothing (`ewm(alpha=1/window)`) rather than SMA. This is more resistant to price spikes and matches standard technical analysis conventions.

7. **Temporal label from last row**: When creating 3D sequences, labels come from the last row in each window. This prevents look-ahead bias — the model only sees past data when making predictions.

8. **Period-aware indicator scaling**: `feature_pipeline()` adapts window sizes based on `is_daily` flag (1 period/day vs 6 periods/day for 4h data). This ensures 30-day windows mean 30 calendar days regardless of bar frequency.

## Project Structure

```text
src/mentat/features/
    __init__.py          ~18 lines   — re-exports
    config.py            ~72 lines   — feature config export/load
    importance.py       ~507 lines   — importance + stability + bundle
    indicators.py       ~165 lines   — OHLCV technical indicators
    pipeline.py         ~188 lines   — core feature pipeline
    temporal.py          ~72 lines   — 3D temporal preparation

src/mentat/feature_store/             — separate module (registry, serving, lineage)

tests/
    test_features.py                 ~208 lines  — pipeline, config, importance, research
    test_feature_importance_bundle.py ~241 lines  — fold, stability, regime, bundle
    test_feature_serving.py           ~75 lines  — cache, contract, normalization, API
    test_feature_store.py            ~464 lines  — registry, PIT, range, lineage, sets
```

## Dependencies

- **Crank (cross-repo)**: Feature names, order, and formulas are the inference contract. Changes require updating Crank's `order_book.rs` and `FeaturePipe`.
- **Spec 005 (Export)**: BundleWriter + BundleType.FEATURE_IMPORTANCE for importance bundles.
- **Spec 008 (Polymarket)**: `config.py` optionally imports `VENUE_FEATURE_KEYS` for research features.
- **Labeling module**: Importance pipeline depends on `compute_forward_returns`, `label_direction`, `RegimeEvaluator`.
- **Loaders module**: Importance pipeline depends on `load_snapshots`.

## Testing

- **Unit tests**: ~65 tests across 4 test files
- **Critical invariants**: Crank formula parity (imbalance, spread_pct), feature name ordering, importance non-negativity, stability scores in [0,1], point-in-time no look-ahead, temporal label from last row
- **Pipeline tests**: Formula correctness, NaN handling, batch shapes, windowed features
- **Config tests**: Export/load roundtrip, research features inclusion/exclusion
- **Importance tests**: Model type support (tree, linear, MLP), fold computation, stability, regime, bundle validation, determinism
- **Feature store tests**: 15 test groups covering register, list, deprecate, sets, PIT, range, lineage, update, seed

## Future Considerations

- `indicators.py` mocks 3 features (funding, spread_pct, funding_flip_rapid) — should connect to real data sources.
- `compute_hurst()` uses simplified R/S analysis — may need more rigorous implementation.
- MLP importance via first-layer weights is an approximation — consider SHAP or integrated gradients.
- Feature store has no concurrency safety — concurrent writes could corrupt state.
- No feature drift monitoring (change in feature distributions over time) — `feature_stats.py` in export module handles this partially.
- `feature_pipeline()` outputs string-valued categorical features (trend labels) — these are not directly usable by numeric models without encoding.
