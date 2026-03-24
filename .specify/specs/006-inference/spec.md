# Feature Specification: Strategy Inference Pipeline

**Feature Branch**: `006-inference`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation via `speckit.sync.backfill`

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

## User Scenarios & Testing

### User Story 1 — Submit Trade History for Strategy Inference (Priority: P0)

As a researcher, I want to submit a leader's trade history (CSV/JSON/Parquet) so that the system automatically infers repeatable trading patterns and produces a strategy inference bundle.

**Acceptance Scenarios**:

1. **Given** a CSV file with columns `timestamp, market_id, side, size, price`, **When** I submit it via API or CLI, **Then** the system normalizes trades into `TradeEvent` records, computes features, runs hypothesis tests, extracts rules, and produces a validated `STRATEGY_INFERENCE` bundle.
2. **Given** a Parquet file with Polymarket-specific columns (`asset_id`, `outcome`), **When** I submit it, **Then** `normalize_polymarket_trades()` maps columns correctly and the pipeline succeeds.
3. **Given** fewer than 30 trades, **When** I submit, **Then** the system still produces a bundle but skips rule extraction and walk-forward validation (graceful degradation).

### User Story 2 — Hypothesis Testing on Leader Behavior (Priority: P0)

As a researcher, I want the system to test statistical hypotheses about a leader's trading behavior so that I can identify exploitable patterns with controlled false-positive rates.

**Acceptance Scenarios**:

1. **Given** a set of trade events, **When** the hypothesis suite runs, **Then** it tests 4 attack vectors (TimeOfDayClustering, InterTradeInterval, InstrumentPreference, DirectionalSignalCoupling) and applies Bonferroni correction for multiple comparisons.
2. **Given** a leader whose trades cluster at specific hours, **When** TimeOfDayClustering runs, **Then** the chi-squared test detects non-uniformity with p < alpha/n_tests.
3. **Given** a leader with strong buy-before-price-rise correlation, **When** DirectionalSignalCoupling runs, **Then** the point-biserial correlation test detects the signal.

### User Story 3 — Extract Trading Rules from Patterns (Priority: P0)

As a researcher, I want the system to extract interpretable decision-tree rules from trade features so that I can understand what conditions trigger trades.

**Acceptance Scenarios**:

1. **Given** trade events with computed features, **When** `extract_rules_from_trades()` runs, **Then** it trains a DecisionTree on features → side and extracts rules as `ExtractedRule` objects with condition, prediction, support, confidence, and lift.
2. **Given** extracted rules, **When** `generate_candidates()` runs, **Then** it filters by minimum lift (>1.0) and support (>5%), selects top-N rules plus a composite candidate, and returns `StrategyCandidate` objects.
3. **Given** fewer than 30 trades, **When** rule extraction is attempted, **Then** it returns an empty list (not an error).

### User Story 4 — Walk-Forward Validation of Strategies (Priority: P0)

As a researcher, I want inferred strategies to be validated via walk-forward testing so that I can confirm out-of-sample predictive power before promotion.

**Acceptance Scenarios**:

1. **Given** trade events and extracted rules, **When** `walk_forward_validate()` runs, **Then** it uses expanding-window splits with DecisionTree models, computes per-fold accuracy/precision/recall, and reports OOS Sharpe and max drawdown.
2. **Given** a strategy candidate, **When** `placebo_test()` runs, **Then** it shuffles labels N times, computes accuracy each time, and returns an empirical p-value (fraction of shuffled runs >= real accuracy).
3. **Given** a strategy candidate, **When** `latency_sensitivity()` runs, **Then** it tests predictions with delayed feature windows and reports the decay curve and max tolerable delay.

### User Story 5 — Promote Strategy to Deployable Artifact (Priority: P0)

As a researcher, I want to promote a validated strategy inference into a deployable `STRATEGY_ARTIFACT` bundle so that Crank can execute the strategy live.

**Acceptance Scenarios**:

1. **Given** a completed strategy inference bundle, **When** I call the promote endpoint, **Then** the system builds a `StrategySpec` with rules, feature contract, thresholds, sizing parameters, and risk limits, wraps it in a `STRATEGY_ARTIFACT` bundle, and validates it.
2. **Given** a `StrategySpec`, **When** the artifact bundle is built, **Then** it contains `strategy_spec.json`, `feature_mapping.json`, `report.md`, and `bundle.json`.
3. **Given** a `StrategySpec`, **When** `validate_strategy()` dry-run executes, **Then** it checks required files, spec structure (rules, feature_contract, thresholds, sizing, risk_limits), feature mapping consistency, and status validity.

### User Story 6 — Strategy Lifecycle Management (Priority: P1)

As a researcher, I want strategies to follow a managed lifecycle (draft → validated → active → retired) so that only vetted strategies reach production.

**Acceptance Scenarios**:

1. **Given** a strategy in `draft` status, **When** I update its status, **Then** it can transition to `validated` but NOT directly to `active` or `retired`.
2. **Given** a strategy in `validated` status, **When** I update its status, **Then** it can transition to `active` or back to `draft`, but NOT directly to `retired`.
3. **Given** a strategy in `active` status, **When** I update its status, **Then** it can transition to `retired` only.

### User Story 7 — Feature Mapping for Crank Compatibility (Priority: P0)

As a researcher, I want each strategy artifact to include a feature mapping so that Crank knows which runtime features to extract and their vector indices.

**Acceptance Scenarios**:

1. **Given** a strategy spec, **When** `build_feature_mapping()` runs, **Then** it produces a `FeatureMapping` with strategy_name, compatibility_version, ordered feature_names, feature_indices dict, and normalization parameters.
2. **Given** a feature mapping, **When** `validate_feature_mapping()` runs, **Then** it verifies feature_names and feature_indices keys match, indices are contiguous from 0, and returns True/False.
3. **Given** a Crank inference runtime, **When** it loads the feature mapping, **Then** it can map strategy feature names to positions in the ONNX input tensor.

### User Story 8 — A/B Test Registry for Strategy Comparison (Priority: P1)

As a researcher, I want to register A/B tests between strategies so that I can track comparison results and make data-driven promotion decisions.

**Acceptance Scenarios**:

1. **Given** two strategy artifacts, **When** I create an A/B test, **Then** ABTestRegistry saves the test config and results as a JSON file with in-memory caching.
2. **Given** multiple A/B tests, **When** I list or scan, **Then** the registry returns all tests, with newest first.
3. **Given** a completed A/B test, **When** I query results, **Then** I get the full test record including both strategies and statistical outcomes.

### User Story 9 — Strategy Registry for Artifact Management (Priority: P1)

As a researcher, I want a registry of all strategy artifacts so that I can list, filter, update status, and assign A/B roles.

**Acceptance Scenarios**:

1. **Given** strategy artifact bundles on disk, **When** I call `StrategyRegistry.scan()`, **Then** it discovers all valid strategy artifacts and caches them in memory.
2. **Given** a strategy in the registry, **When** I call `update_status()` with an invalid transition, **Then** it raises `ValueError` (enforces VALID_TRANSITIONS).
3. **Given** strategies with A/B roles, **When** I call `list_by_role("control")`, **Then** it returns only strategies assigned the control role.

### User Story 10 — Spot Feature Integration (Priority: P1)

As a researcher, I want the system to incorporate spot/crypto market features alongside trade features so that strategy inference can detect correlations between leader trades and market movements.

**Acceptance Scenarios**:

1. **Given** trade events and a spot price DataFrame, **When** `compute_spot_features()` runs, **Then** it uses `searchsorted` to find the nearest spot price for each trade and computes 6 features: spot_return_1m, spot_return_5m, spot_return_15m, spot_volatility_5m, spot_zscore_15m, spot_momentum_ratio.
2. **Given** spot features, **When** they are included in hypothesis testing and rule extraction, **Then** rules may reference spot-linked conditions.

### User Story 11 — Inference Report Generation (Priority: P1)

As a researcher, I want the system to produce a comprehensive markdown report for each inference bundle so that I can review results without inspecting raw JSON.

**Acceptance Scenarios**:

1. **Given** a completed inference pipeline, **When** `generate_inference_report()` runs, **Then** it produces a markdown report with 7 sections: Summary, Account Statistics, Trade Features, Hypothesis Results, Strategy Candidates, Validation Results, Notes.
2. **Given** a report, **When** I read it, **Then** each hypothesis result shows test name, statistic, p-value, significance, and effect size.

### User Story 12 — API Integration for Inference Pipeline (Priority: P1)

As a researcher, I want API endpoints to submit trade histories, list inferences, get results, and promote strategies so that the workflow is accessible without CLI.

**Acceptance Scenarios**:

1. **Given** a POST to `/api/inference/submit` with a valid path, **When** the request completes, **Then** the system runs the full inference pipeline and returns a summary including bundle path and hypothesis results.
2. **Given** multiple completed inferences, **When** I GET `/api/inference/list`, **Then** I see all inferences sorted newest-first with name, status, and timestamps.
3. **Given** a completed inference, **When** I POST `/api/inference/{name}/promote`, **Then** the system builds and validates a STRATEGY_ARTIFACT bundle and returns its path.

## Requirements

### Functional Requirements — Trade Schema & Normalization

- **FR-001**: System MUST define a `TradeEvent` dataclass with fields: `timestamp` (datetime), `market_id` (str), `side` (str — "buy"/"sell"), `size` (float), `price` (float), `outcome` (optional str), `market_slug` (optional str).
- **FR-002**: System MUST provide `normalize_polymarket_trades(df)` that maps Polymarket-specific columns (`asset_id` → `market_id`, `outcome` retained) and returns a DataFrame with canonical column names.
- **FR-003**: `normalize_polymarket_trades()` MUST support flexible column mapping: `trade_size`/`amount`/`size` → `size`, `trade_price`/`price` → `price`.
- **FR-004**: System MUST provide `load_trade_events(path)` that loads CSV, JSON, or Parquet files and returns a list of `TradeEvent` objects.
- **FR-005**: System MUST provide `derive_time_fields(df)` that adds `hour`, `day_of_week`, and `minutes_since_midnight` columns from the timestamp.
- **FR-006**: `SESSION_BOUNDARIES` MUST define market session windows: asia (0–8), london (8–13), ny (13–21), late (21–24) as a dict mapping session names to (start_hour, end_hour) tuples.

### Functional Requirements — Trade Feature Engineering

- **FR-010**: System MUST compute 9 trade features via `compute_time_features()` and `compute_market_features()`: `hour_sin`, `hour_cos`, `dow_sin`, `dow_cos`, `minutes_norm`, `inter_trade_seconds`, `moneyness`, `implied_prob`, `log_size`.
- **FR-011**: Circular time encoding MUST use `sin(2π·hour/24)` and `cos(2π·hour/24)` for hour, and `sin(2π·dow/7)` and `cos(2π·dow/7)` for day-of-week.
- **FR-012**: `inter_trade_seconds` MUST be computed as seconds between consecutive trades, with the first trade having value 0.
- **FR-013**: `moneyness` MUST be `abs(price - 0.5)` (distance from 50/50 probability).
- **FR-014**: `implied_prob` MUST be the price itself (for binary markets, price = implied probability).
- **FR-015**: `log_size` MUST be `log1p(size)` (log-transform of trade size).
- **FR-016**: System MUST compute 6 spot features via `compute_spot_features()`: `spot_return_1m`, `spot_return_5m`, `spot_return_15m`, `spot_volatility_5m`, `spot_zscore_15m`, `spot_momentum_ratio`.
- **FR-017**: Spot feature alignment MUST use `np.searchsorted` on spot timestamps to find nearest spot observation for each trade event.
- **FR-018**: `TRADE_FEATURE_NAMES` MUST list exactly 9 names. `SPOT_FEATURE_NAMES` MUST list exactly 6 names.
- **FR-019**: `compute_all_trade_features()` MUST combine time, market, and (optional) spot features into a single DataFrame.

### Functional Requirements — Hypothesis Testing

- **FR-020**: System MUST implement an `AttackVector` protocol with method `test(events) → HypothesisResult`.
- **FR-021**: `HypothesisResult` MUST contain: `test_name` (str), `statistic` (float), `p_value` (float), `significant` (bool), `effect_size` (float), `details` (dict).
- **FR-022**: `HypothesisResult` MUST support `to_dict()` / `from_dict()` serialization roundtrip.
- **FR-023**: System MUST implement `TimeOfDayClustering` attack vector using chi-squared goodness-of-fit test against uniform distribution over 24 hourly bins.
- **FR-024**: System MUST implement `InterTradeInterval` attack vector using dispersion index (variance/mean of inter-trade seconds) and bootstrap confidence interval on coefficient of variation.
- **FR-025**: `InterTradeInterval` MUST use 1000 bootstrap resamples by default and report the CV 95% confidence interval in details.
- **FR-026**: System MUST implement `InstrumentPreference` attack vector using Herfindahl-Hirschman Index (HHI) and entropy against uniform distribution over traded instruments.
- **FR-027**: `InstrumentPreference` significance MUST be determined by `hhi > 1/n_instruments` (concentration above uniform baseline).
- **FR-028**: System MUST implement `DirectionalSignalCoupling` attack vector using point-biserial correlation between binary side (buy=1, sell=0) and price movement.
- **FR-029**: `DEFAULT_VECTORS` MUST contain all 4 attack vectors in a list.
- **FR-030**: `run_hypothesis_suite()` MUST apply Bonferroni correction: `adjusted_alpha = alpha / n_tests` where n_tests is the number of vectors tested.
- **FR-031**: Each vector's `significant` flag MUST be evaluated against the Bonferroni-adjusted alpha, not the raw alpha.

### Functional Requirements — Rule Extraction

- **FR-040**: `ExtractedRule` dataclass MUST contain: `condition` (str), `prediction` (str — "buy"/"sell"), `support` (float — fraction of samples), `confidence` (float — rule accuracy), `lift` (float — confidence / base_rate).
- **FR-041**: `StrategyCandidate` dataclass MUST contain: `name` (str), `rules` (list[ExtractedRule]), `expected_edge` (float), `sharpe_estimate` (float), `description` (str).
- **FR-042**: `extract_tree_rules()` MUST walk all paths from root to leaf in a fitted DecisionTree, converting each path into an `ExtractedRule` with the conjunction of node conditions as the rule condition.
- **FR-043**: `extract_rules_from_trades()` MUST: (a) require >= 30 trades (return empty list otherwise), (b) train a DecisionTree(max_depth=4) on trade features → side, (c) extract rules via `extract_tree_rules()`.
- **FR-044**: `generate_candidates()` MUST filter rules by `lift > 1.0` and `support >= 0.05`, select top-N by lift, and additionally create a composite candidate combining all qualifying rules.
- **FR-045**: The composite candidate MUST be named `"composite"` and include all qualifying rules with `expected_edge` = mean of individual edges.

### Functional Requirements — Validation

- **FR-050**: `walk_forward_validate()` MUST use expanding-window cross-validation with a minimum of 3 folds.
- **FR-051**: Each fold MUST train a `DecisionTreeClassifier(max_depth=4)` on the expanding training set and evaluate on the next test fold.
- **FR-052**: Per-fold metrics MUST include `accuracy`, `precision`, `recall`, and `f1`.
- **FR-053**: Walk-forward MUST compute aggregate metrics: mean accuracy, OOS Sharpe ratio (from fold accuracies), and max drawdown (from cumulative fold performance).
- **FR-054**: Walk-forward MUST require >= 50 samples; return None for insufficient data.
- **FR-055**: `placebo_test()` MUST shuffle labels `n_shuffles` times (default 100), compute accuracy for each, and return `p_value = (count of shuffled_accuracy >= real_accuracy) / n_shuffles`.
- **FR-056**: Placebo test MUST require >= 30 samples; return None for insufficient data.
- **FR-057**: `latency_sensitivity()` MUST test predictions with feature windows delayed by `[0, 1, 2, 5, 10, 15, 30, 60]` seconds (configurable), report per-delay accuracy, and identify max tolerable delay (last delay where accuracy > baseline + tolerance).
- **FR-058**: Latency sensitivity MUST return a decay curve (dict of delay → accuracy) and max_tolerable_delay_seconds.

### Functional Requirements — Strategy Specification

- **FR-060**: `StrategyStatus` enum MUST define 4 states: `draft`, `validated`, `active`, `retired`.
- **FR-061**: `VALID_TRANSITIONS` MUST define the state machine: draft→{validated}, validated→{active, draft}, active→{retired}. No other transitions are valid.
- **FR-062**: `StrategySpec` dataclass MUST contain: `name`, `version`, `status` (StrategyStatus), `rules` (list[dict]), `feature_contract` (dict with feature_names list and input_dim int), `thresholds` (dict with min_confidence, min_lift, min_support), `sizing` (dict with base_size, max_size, kelly_fraction), `risk_limits` (dict with max_drawdown, max_position, daily_loss_limit), `provenance` (dict with source_bundle, created_at, git_commit).
- **FR-063**: `build_strategy_spec()` MUST construct a StrategySpec from inference results, trade features, and candidate rules.
- **FR-064**: System MUST generate a markdown artifact report with sections: Overview, Rules, Feature Contract, Thresholds, Sizing, Risk Limits, Provenance.
- **FR-065**: `build_strategy_artifact_bundle()` MUST produce a STRATEGY_ARTIFACT bundle containing: `strategy_spec.json`, `feature_mapping.json`, `report.md`, and `bundle.json`.

### Functional Requirements — Feature Mapping

- **FR-070**: `FeatureMapping` dataclass MUST contain: `strategy_name` (str), `compatibility_version` (str), `feature_names` (list[str]), `feature_indices` (dict[str, int]), `normalization` (dict — mean/std per feature).
- **FR-071**: `build_feature_mapping()` MUST construct a mapping where `feature_indices` assigns contiguous indices starting from 0 matching the order in `feature_names`.
- **FR-072**: `validate_feature_mapping()` MUST verify: (a) `feature_names` and `feature_indices` keys are identical sets, (b) indices are contiguous 0..N-1, (c) return True/False.

### Functional Requirements — Dry-Run Validation

- **FR-080**: `validate_strategy()` MUST check: (a) strategy_spec.json exists, (b) feature_mapping.json exists, (c) spec contains all required sections (rules, feature_contract, thresholds, sizing, risk_limits), (d) feature mapping is internally consistent, (e) status is a valid StrategyStatus value.
- **FR-081**: `validate_strategy()` MUST return a list of validation errors (empty = valid).
- **FR-082**: `validate_strategy()` MUST NOT modify any files (read-only dry-run).

### Functional Requirements — Bundle Assembly

- **FR-090**: `build_strategy_inference_bundle()` MUST run the full pipeline: load trades → compute features → run hypothesis suite → extract rules → generate candidates → walk-forward validate → placebo test → latency sensitivity → assemble bundle.
- **FR-091**: The inference bundle MUST contain: `hypothesis_results.json`, `account_stats.json`, `trade_features.parquet`, `report.md`, `bundle.json`.
- **FR-092**: If rule extraction produces results, the bundle MUST additionally contain: `strategy_candidates.json` and `validation_results.json`.
- **FR-093**: `compute_account_stats()` MUST compute: `total_trades`, `unique_markets`, `date_range` (first to last trade), `buy_ratio`, `avg_size`, `avg_price`, `total_volume`, `active_days`.

### Functional Requirements — Registries

- **FR-100**: `ABTestRegistry` MUST persist A/B test records as individual JSON files in a configurable directory.
- **FR-101**: `ABTestRegistry` MUST provide: `save(name, data)`, `get(name)`, `list()`, `delete(name)`, `scan()` methods.
- **FR-102**: `ABTestRegistry.list()` MUST return test names sorted newest-first by file modification time.
- **FR-103**: `ABTestRegistry` MUST maintain an in-memory cache refreshed by `scan()`.
- **FR-104**: `StrategyRegistry` MUST discover strategy artifacts by scanning a configurable base directory for valid bundles.
- **FR-105**: `StrategyRegistry.update_status()` MUST enforce `VALID_TRANSITIONS` — raise `ValueError` for illegal transitions.
- **FR-106**: `StrategyRegistry` MUST support `set_ab_role(name, role)` and `list_by_role(role)` for A/B test assignment.

### Functional Requirements — API Endpoints

- **FR-110**: System MUST provide `POST /api/inference/submit` accepting a trade file path and optional configuration overrides.
- **FR-111**: System MUST provide `GET /api/inference/list` returning all inference results sorted newest-first.
- **FR-112**: System MUST provide `GET /api/inference/{name}` returning the full inference result for a named bundle.
- **FR-113**: System MUST provide `POST /api/inference/{name}/promote` that builds a STRATEGY_ARTIFACT bundle from a completed inference.
- **FR-114**: The submit endpoint MUST accept optional overrides for: `name`, `alpha`, `min_trades`, `include_spot`.
- **FR-115**: The promote endpoint MUST reject promotion of inferences that are not in "completed" status.

### Non-Functional Requirements

- **NFR-001**: Hypothesis testing MUST complete in < 2s for datasets up to 10,000 trades.
- **NFR-002**: Rule extraction MUST complete in < 1s for datasets up to 10,000 trades.
- **NFR-003**: Walk-forward validation MUST complete in < 5s for datasets up to 10,000 trades with 5 folds.
- **NFR-004**: All statistical tests MUST use reproducible seeds where randomness is involved (bootstrap, placebo shuffling).
- **NFR-005**: Feature computation MUST be deterministic — same input always produces same output.

## Key Entities

- **TradeEvent**: Normalized trade record with timestamp, market_id, side, size, price, and optional Polymarket fields.
- **HypothesisResult**: Statistical test outcome with test_name, statistic, p_value, significant flag, effect_size, and details dict.
- **AttackVector**: Protocol for statistical tests that take trade events and produce HypothesisResult.
- **ExtractedRule**: Decision-tree rule with condition string, prediction, support, confidence, and lift.
- **StrategyCandidate**: Named set of rules with expected edge and Sharpe estimate.
- **StrategySpec**: Deployable specification with rules, feature contract, thresholds, sizing, risk limits, and provenance.
- **StrategyStatus**: Lifecycle state enum (draft → validated → active → retired).
- **FeatureMapping**: Bridge between strategy feature names and runtime tensor indices with normalization params.
- **ABTestRegistry**: Flat-file registry for A/B test results with in-memory cache.
- **StrategyRegistry**: Disk-scanning registry for strategy artifacts with status transition enforcement.

## Dependencies

- **Spec 005 (Export)**: Uses `BundleWriter` and `validate_bundle()` for both STRATEGY_INFERENCE and STRATEGY_ARTIFACT bundles. Uses `BundleType.STRATEGY_INFERENCE` and `BundleType.STRATEGY_ARTIFACT` from artifact_schema.
- **Crank (cross-repo)**: `StrategySpec` and `FeatureMapping` are the deployment contract — Crank's inference runtime loads these artifacts to execute strategies. Changes require cross-repo coordination.
- **Spec 004 (Backtest)**: Walk-forward validation uses DecisionTree models similar to backtest runner patterns. Strategy candidates may be further validated via full backtesting.
- **Features module**: `TRADE_FEATURE_NAMES` and `SPOT_FEATURE_NAMES` define the feature contract that must be reproducible at inference time.

## Success Criteria

- **SC-001**: Full pipeline (load → features → hypothesis → rules → validation → bundle) completes without error for valid trade files with >= 50 trades.
- **SC-002**: Hypothesis suite applies Bonferroni correction correctly — false-positive rate across 4 tests stays below nominal alpha.
- **SC-003**: Walk-forward validation produces OOS metrics that are not data-snooped — each fold trains only on prior data.
- **SC-004**: Placebo test p-value is well-calibrated — under null hypothesis (shuffled labels), p < 0.05 occurs ~5% of the time.
- **SC-005**: Strategy lifecycle transitions are enforced — no path from draft directly to active, no reactivation of retired strategies.
- **SC-006**: Feature mapping roundtrip is lossless — build → serialize → deserialize → validate returns True.
- **SC-007**: Promoted strategy artifacts pass dry-run validation with zero errors.

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- `hypothesis.py` is the largest file (473 lines) and contains all 4 attack vectors plus the suite runner. Consider splitting vectors into separate files if more are added.
- `DirectionalSignalCoupling` uses the last 20% of trades as the "price movement" proxy when no external price data is available. This is a simplification that may bias results.
- `extract_tree_rules()` walks sklearn's `tree_.feature`, `tree_.threshold`, `tree_.children_left/right` arrays directly. This is coupled to sklearn's internal tree representation.
- `walk_forward_validate()` uses `DecisionTreeClassifier` hardcoded — does not accept alternative estimators. The backtest module's walk-forward (`walk_forward.py`) is more flexible.
- The composite candidate in `generate_candidates()` averages expected edges of qualifying rules — this may not be statistically meaningful if rules overlap.
- `StrategyRegistry` and `ABTestRegistry` are file-based with in-memory cache — no DB persistence and no concurrency safety.
- `dry_run.py` validates structure but does not validate rule semantics (e.g., whether rule conditions reference valid features).
- The API `promote` endpoint creates a STRATEGY_ARTIFACT but does not automatically register it in the StrategyRegistry — registration requires a separate scan.
