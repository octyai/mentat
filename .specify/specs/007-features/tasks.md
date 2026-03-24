# Tasks: 007-features

## Review Backfilled Spec

- [ ] **TASK-007-001**: Review 10 user stories for accuracy — confirm all reflect intended behavior, not just current implementation. Pay special attention to the Crank feature name contract and formula parity claims.
- [ ] **TASK-007-002**: Verify feature formula parity with Crank — cross-reference `pipeline.py` formulas against Crank's `order_book.rs`. Confirm `imbalance`, `spread_pct`, `bid_depth_5`, `ask_depth_5` match exactly.
- [ ] **TASK-007-003**: Confirm `indicators.py` mocked features (funding, spread_pct, funding_flip_rapid) are intentional placeholders and document when they should be connected to real data.
- [ ] **TASK-007-004**: Review whether MLP first-layer weight importance is an acceptable approximation or should be replaced with SHAP/integrated gradients.
- [ ] **TASK-007-005**: Mark spec status as "Draft" or "Approved" after review.

## Identified Gaps (from backfill analysis)

- [ ] **TASK-007-010**: **Missing test coverage for indicators.py** — no dedicated test file for `compute_atr()`, `compute_adx()`, `compute_rsi()`, `compute_hurst()`, or `feature_pipeline()`. These functions produce 17 regime features consumed by the labeling module. No tests for: formula correctness, NaN handling at boundaries, Wilder's smoothing accuracy, Hurst exponent range, daily vs 4h period scaling. Priority: P1 (regime labeling depends on these).
- [ ] **TASK-007-011**: **Missing test coverage for temporal.py** — no dedicated test file for `prepare_temporal_features()` or `flatten_temporal_features()`. Only exercised indirectly. No tests for: 3D shape correctness, label-from-last-row guarantee, stride parameter, edge cases (window > data length), index traceability. Priority: P1 (attention model training depends on this).
- [ ] **TASK-007-012**: **Missing test for batch feature computation edge cases** — `compute_features_batch()` with `window_length > 1` tested only indirectly. No tests for: output shape when N < window_length, NaN propagation in rolling mean, alignment of output rows to input rows. Priority: P2.
- [ ] **TASK-007-013**: **Missing test for feature set resolution edge cases** — `resolve_feature_names()` tested for basic cases but missing: multiple overlapping sets, duplicate feature names across sets, empty sets list. Priority: P2.
- [ ] **TASK-007-014**: **Feature serving components untested in production context** — `test_feature_serving.py` tests isolated components (FeatureCache, FeatureContractValidator, FeatureNormalizer) but these appear to be inline implementations. No integration test verifying the serving API endpoint uses the actual cache and validates contracts. Priority: P2.
- [ ] **TASK-007-015**: **No test for importance fold skip behavior** — `compute_fold_importances()` skips folds with < 10 samples, but no test verifies this boundary condition. Priority: P2.
- [ ] **TASK-007-016**: **No test for regime importance with insufficient data** — `compute_regime_importances()` skips regimes with < 20 samples or insufficient label variance, but no test covers these edge cases. Priority: P2.
- [ ] **TASK-007-017**: **No Prometheus metrics** — the features module has no Prometheus counters for: feature computation calls, cache hit rates, importance bundle builds, config exports. Priority: P3.
- [ ] **TASK-007-018**: **Feature store concurrency safety** — feature store registry and value tables have no locking or optimistic concurrency. Concurrent writes could produce inconsistent state. Priority: P3 (currently single-process usage).

## Cross-Spec Dependencies

- [ ] **TASK-007-019**: Validate feature name contract with Crank — `FEATURE_NAMES = ["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5"]` must match Crank's `order_book.rs` feature extraction. Cross-reference with Crank repo.
- [ ] **TASK-007-020**: Validate feature_config.json schema with Crank — confirm `feature_names`, `window_length`, `normalization`, `research_features` sections are all consumed correctly by Crank's `FeaturePipe`. Cross-reference TASK-005-020.
- [ ] **TASK-007-021**: Ensure FEATURE_IMPORTANCE bundle type has correct REQUIRED_FILES entry in `export/artifact_schema.py` (Spec 005 dependency). Cross-reference TASK-005-021.
- [ ] **TASK-007-022**: Verify research feature names (`research.{entity_id}.{key}`) match Crank's `research_features.rs` lookup keys (Phase 18C cross-repo contract).
