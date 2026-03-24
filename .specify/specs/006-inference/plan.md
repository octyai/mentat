# Implementation Plan: Strategy Inference Pipeline

**Branch**: `006-inference` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

The inference module is Mentat's automated strategy discovery engine. Given a leader's trade history, it normalizes trades, engineers features, runs statistical hypothesis tests to detect exploitable patterns, extracts interpretable decision-tree rules, validates strategies via walk-forward/placebo/latency testing, and packages results as validated bundles. Promoted strategies become `STRATEGY_ARTIFACT` bundles — the contract Crank uses to execute inferred strategies live. The module bridges the gap between raw trade data and deployable trading logic.

## Technical Context

**Language/Version**: Python 3.12+, NumPy, Pandas, SciPy, scikit-learn
**Primary Dependencies**:
- `scipy.stats` — chi-squared (time clustering), point-biserial (directional coupling)
- `sklearn.tree` — DecisionTreeClassifier for rule extraction and walk-forward validation
- `numpy` — circular encoding, searchsorted for spot alignment, bootstrap resampling
- `pandas` — trade data loading (CSV/JSON/Parquet), feature DataFrames
- `mentat.export.bundle_writer` — BundleWriter for both bundle types
- `mentat.export.bundle_validator` — validate_bundle() for fail-closed validation
- `mentat.export.artifact_schema` — BundleType.STRATEGY_INFERENCE, BundleType.STRATEGY_ARTIFACT

**Performance Goals**: Hypothesis suite < 2s for 10k trades. Rule extraction < 1s. Walk-forward validation < 5s for 5 folds on 10k trades. Full pipeline < 15s for typical datasets.

## Architecture

### Module Structure

```
src/mentat/inference/
├── __init__.py              # Module docstring only (~1 line)
├── schema.py                # TradeEvent, normalize, load, derive_time_fields
├── trade_features.py        # 9 trade features + 6 spot features
├── hypothesis.py            # 4 AttackVectors + suite runner + Bonferroni
├── rules.py                 # ExtractedRule, StrategyCandidate, tree rule extraction
├── validation.py            # walk_forward, placebo_test, latency_sensitivity
├── bundle.py                # account_stats, report, full pipeline bundle builder
├── artifact.py              # StrategySpec, StrategyStatus, artifact bundle builder
├── feature_mapping.py       # FeatureMapping build + validate
├── dry_run.py               # validate_strategy() read-only validation
├── ab_registry.py           # ABTestRegistry (flat JSON files + cache)
└── registry.py              # StrategyRegistry (disk scan + status transitions)
```

### Pipeline Flow

```
Trade File (CSV/JSON/Parquet)
  │
  v
[1] Schema Normalization (schema.py)
  │ normalize_polymarket_trades() → canonical columns
  │ load_trade_events() → List[TradeEvent]
  │ derive_time_fields() → hour, dow, minutes
  │
  v
[2] Feature Engineering (trade_features.py)
  │ compute_time_features() → 5 circular-encoded time features
  │ compute_market_features() → 4 market structure features
  │ compute_spot_features() → 6 spot-linked features (optional)
  │ compute_all_trade_features() → combined DataFrame
  │
  v
[3] Hypothesis Testing (hypothesis.py)
  │ 4 AttackVectors:
  │   TimeOfDayClustering (chi-squared)
  │   InterTradeInterval (dispersion + bootstrap CV)
  │   InstrumentPreference (HHI + entropy)
  │   DirectionalSignalCoupling (point-biserial)
  │ run_hypothesis_suite() → List[HypothesisResult]
  │ Bonferroni correction: alpha/4
  │
  v
[4] Rule Extraction (rules.py)
  │ extract_rules_from_trades() → List[ExtractedRule]
  │   DecisionTree(max_depth=4) on features → side
  │   extract_tree_rules() → walk tree paths
  │ generate_candidates() → List[StrategyCandidate]
  │   filter: lift > 1.0, support >= 5%
  │   top-N + composite candidate
  │
  v
[5] Validation (validation.py)
  │ walk_forward_validate() → per-fold metrics, OOS Sharpe
  │ placebo_test() → empirical p-value (label shuffling)
  │ latency_sensitivity() → decay curve, max delay
  │
  v
[6] Bundle Assembly (bundle.py)
  │ compute_account_stats() → summary dict
  │ generate_inference_report() → markdown (7 sections)
  │ build_strategy_inference_bundle() → STRATEGY_INFERENCE bundle
  │   Files: hypothesis_results.json, account_stats.json,
  │          trade_features.parquet, strategy_candidates.json,
  │          validation_results.json, report.md, bundle.json
  │
  v
[7] Promotion (artifact.py)
  │ build_strategy_spec() → StrategySpec
  │ build_feature_mapping() → FeatureMapping
  │ build_strategy_artifact_bundle() → STRATEGY_ARTIFACT bundle
  │   Files: strategy_spec.json, feature_mapping.json,
  │          report.md, bundle.json
  │
  v
[8] Lifecycle Management (registry.py, dry_run.py)
  │ StrategyRegistry.update_status() → enforces transitions
  │ validate_strategy() → dry-run validation
  │ draft → validated → active → retired
```

### Hypothesis Engine Architecture

```
AttackVector (Protocol)
  │
  ├── TimeOfDayClustering
  │   └── chi-squared goodness-of-fit vs uniform(24 bins)
  │       statistic: χ², p_value: chi2.sf, effect_size: cramers_v
  │
  ├── InterTradeInterval
  │   └── dispersion index (var/mean) of inter-trade seconds
  │       + bootstrap CI on coefficient of variation (1000 resamples)
  │       statistic: dispersion_index, effect_size: cv
  │
  ├── InstrumentPreference
  │   └── HHI (Σpi²) + entropy vs uniform
  │       significant: hhi > 1/n_instruments
  │       statistic: hhi, effect_size: entropy_ratio
  │
  └── DirectionalSignalCoupling
      └── point-biserial correlation (buy=1, sell=0) vs price_move
          price_move: last 20% of trades as proxy
          statistic: correlation, p_value: from pointbiserialr
```

### Strategy Lifecycle State Machine

```
  ┌──────────┐
  │  draft   │◄────────────┐
  └────┬─────┘             │
       │ validate           │ revoke
       v                    │
  ┌──────────┐             │
  │validated │─────────────┘
  └────┬─────┘
       │ activate
       v
  ┌──────────┐
  │  active  │
  └────┬─────┘
       │ retire
       v
  ┌──────────┐
  │ retired  │ (terminal)
  └──────────┘
```

### Consumer Map

| Consumer Module | What It Uses | Purpose |
|----------------|-------------|---------|
| `api/app.py` | `build_strategy_inference_bundle`, `build_strategy_artifact_bundle`, `StrategyRegistry`, `ABTestRegistry`, `validate_strategy` | API endpoints for inference pipeline |
| `polymarket/discovery.py` | Inference results | Links discovered leaders to strategy inference |
| `cli.py` | Bundle building functions | CLI commands for inference |

### Key Design Decisions

1. **Bonferroni correction**: Conservative multiple-testing correction (alpha/n_tests) chosen over Holm-Bonferroni or FDR for simplicity and interpretability. Trades false-negative risk for strong false-positive control — appropriate since false positives lead to deploying non-strategies.

2. **DecisionTree for rule extraction**: Trees are used specifically because they produce interpretable rules (if X > threshold AND Y < threshold → buy). Random forests or gradient boosting would improve accuracy but sacrifice interpretability. Max depth=4 limits rule complexity to ~4 conditions per rule.

3. **Walk-forward with expanding window**: Expanding (not sliding) window ensures all available history is used for training. This matches the production scenario where models are retrained with all historical data. Minimum 3 folds prevents overfitting to a single train/test split.

4. **Placebo testing**: Label shuffling provides a non-parametric significance test that doesn't assume any distribution on returns. The empirical p-value is more robust than parametric alternatives for small samples or non-normal distributions.

5. **Composite candidate**: Combining all qualifying rules into a single candidate tests whether the ensemble of patterns is stronger than any individual rule. The name "composite" is fixed and expected by downstream consumers.

6. **File-based registries**: ABTestRegistry and StrategyRegistry use flat JSON files instead of database tables. This matches the research workflow where artifacts are inspected directly on disk. The in-memory cache avoids repeated filesystem scans.

7. **Strict lifecycle transitions**: The state machine (draft→validated→active→retired) prevents skipping validation. No path from draft to active, no reactivation of retired strategies. This is a safety gate for live trading.

8. **Spot feature integration via searchsorted**: Using numpy's searchsorted for time-alignment is O(n log m) and avoids expensive merge operations. This allows spot data at any frequency (1s, 1m, etc.) to be aligned with trade events.

## Project Structure

```text
src/mentat/inference/
    __init__.py              ~1 line    — module docstring
    schema.py               ~187 lines  — TradeEvent, normalization, loading
    trade_features.py       ~201 lines  — 9 trade + 6 spot features
    hypothesis.py           ~473 lines  — 4 attack vectors + suite
    rules.py                ~292 lines  — rule extraction + candidates
    validation.py           ~347 lines  — walk-forward, placebo, latency
    bundle.py               ~339 lines  — account stats + inference bundle
    artifact.py             ~381 lines  — StrategySpec + artifact bundle
    feature_mapping.py       ~71 lines  — FeatureMapping build/validate
    dry_run.py              ~107 lines  — read-only validation
    ab_registry.py           ~69 lines  — A/B test file registry
    registry.py             ~134 lines  — strategy artifact registry

tests/
    test_strategy_inference.py      ~408 lines  — 22 tests (schema, features, hypothesis, bundle)
    test_strategy_inference_prdm2.py ~351 lines — 15 tests (rules, validation, extended bundles)
    test_inference_api.py           ~227 lines  — 13 tests (API endpoints)
```

## Dependencies

- **Spec 005 (Export)**: BundleWriter, validate_bundle, BundleType — the packaging layer for all inference outputs.
- **Crank (cross-repo)**: StrategySpec + FeatureMapping are the deployment contract. Crank loads these to execute inferred strategies.
- **Spec 004 (Backtest)**: Validated strategies may be further tested via full backtesting before promotion to active.

## Testing

- **Unit tests**: ~50 tests across 3 test files
- **Critical invariants**: Bonferroni correction (alpha/n_tests), rule extraction (support + confidence + lift), walk-forward (expanding window, no future data), placebo (shuffled labels), lifecycle transitions (VALID_TRANSITIONS enforcement)
- **Schema tests**: TradeEvent construction, column normalization, flexible mapping, time field derivation
- **Feature tests**: Circular encoding ranges, inter-trade seconds monotonicity, spot feature alignment
- **Hypothesis tests**: HypothesisResult serialization, all 4 vectors produce valid results, suite applies Bonferroni
- **Bundle tests**: File existence, validation passes, hypothesis JSON structure, report sections, spot integration, Parquet output
- **API tests**: Submit (valid, invalid), list (empty, after submit, sort order), get (exists, 404), promote (success, wrong status, 404), persistence, discovery link

## Future Considerations

- `hypothesis.py` could be split into per-vector files if more attack vectors are added.
- Walk-forward validation is locked to DecisionTree — could accept pluggable estimators like the backtest module's walk-forward.
- `DirectionalSignalCoupling` uses last-20%-of-trades as price proxy — should use actual price data when available.
- Registries have no concurrency safety — concurrent reads/writes could corrupt JSON files.
- No Prometheus metrics for inference pipeline (run count, duration, hypothesis pass rate).
- `generate_candidates()` averaging expected edges may not be meaningful for overlapping rules — consider proper ensemble scoring.
- Composite candidate naming is hardcoded — downstream consumers depend on the "composite" name.
- No bundle versioning strategy — if StrategySpec schema evolves, existing artifacts need migration.
