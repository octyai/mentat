# Feature Specification: Backtest Module

**Feature Branch**: `004-backtest`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation via `speckit.sync.backfill`

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

---

## Overview

The backtest module is Mentat's strategy validation engine. Every model, allocation, and sizing decision is backtested before live deployment. The module provides 7 distinct backtesting modes — from single-model ML backtests to copy-trading portfolio simulation with 4-layer execution friction modeling — plus statistical A/B testing, Monte Carlo bootstrap, walk-forward optimization, risk-of-ruin analysis, convexity validation, and cross-venue evaluation.

All metrics are aligned with Crank's `BacktestResult` for parity comparison. The module produces validated bundles consumed by the export pipeline (Spec 005).

---

## User Scenarios & Testing

### User Story 1 - ML Model Backtest (Priority: P0)

As a quant, I want to backtest an ML model on historical snapshots
so that I can measure Sharpe, PnL, win rate, and drawdown before live deployment.

**Acceptance Scenarios**:

1. **Given** a DataFrame of snapshots with bid/ask books and a predict function, **When** `run_backtest()` is called, **Then** a `BacktestResult` is returned with total_pnl, total_fees, net_pnl, max_drawdown, num_trades, win_rate, sharpe_ratio, sortino_ratio, final_equity.
2. **Given** a model that predicts 0 for all rows, **When** backtest runs, **Then** num_trades=0, total_pnl=0, and final_equity=starting_equity.
3. **Given** `return_equity_curve=True`, **When** backtest runs, **Then** equity_curve (len = rows + 1) and trade_pnls are populated.
4. **Given** `latency_snapshots=N > 0`, **When** a signal fires, **Then** fill occurs N snapshots later at that bar's book (Crank parity).
5. **Given** `position_size_mode="fixed_fraction"`, **When** trades occur, **Then** size = equity * fraction / fill_price, capped by book availability.
6. **Given** `position_size_mode="kelly"`, **When** trades occur, **Then** size = equity * kelly_fraction / fill_price.
7. **Given** all metric computations, **When** comparing against Crank's BacktestResult, **Then** Sharpe, Sortino, and max_drawdown use identical formulas (annualized sqrt(252)).

### User Story 2 - ONNX Model Backtest (Priority: P0)

As a quant, I want to backtest an exported ONNX model on Parquet data
so that I can validate the export artifact matches training-time performance.

**Acceptance Scenarios**:

1. **Given** ONNX model path, data Parquet, and feature config JSON, **When** `run_backtest_onnx()` is called, **Then** backtest runs with the ONNX session and feature normalization.
2. **Given** `output_path` specified, **When** backtest completes, **Then** metrics (no equity curve) are written to JSON.
3. **Given** `output_equity_curve_path` specified, **When** backtest completes, **Then** equity_curve + trade_pnls are written to separate JSON.
4. **Given** feature config has normalization section, **When** ONNX runner loads, **Then** a StandardScaler is reconstructed from mean/std per feature.

### User Story 3 - Model A/B Testing (Priority: P0)

As a quant, I want statistically rigorous A/B comparison between champion and challenger
so that promotion decisions are evidence-based, not anecdotal.

**Acceptance Scenarios**:

1. **Given** two models and a DataFrame, **When** `run_ab_test()` is called, **Then** both models are backtested on identical data and per-trade PnL arrays are statistically compared.
2. **Given** `stat_method="paired_ttest"`, **When** enough trades exist, **Then** a paired t-test is run on per-trade PnLs with p-value and significance at configured alpha.
3. **Given** `stat_method="bootstrap_ci"`, **When** enough trades exist, **Then** bootstrap confidence interval for mean PnL difference is computed (significant if CI excludes 0).
4. **Given** `promotion_policy="all"`, **When** challenger wins all metrics, **Then** recommendation is "promote_challenger". When challenger loses any metric, **Then** "inconclusive".
5. **Given** `promotion_policy="any"`, **When** challenger wins at least one metric and stat test is significant, **Then** recommendation is "promote_challenger".
6. **Given** net_pnl stat test is not significant, **When** recommendation is computed, **Then** result is "inconclusive" regardless of metric deltas.
7. **Given** metric is "max_drawdown", **When** delta is computed, **Then** sign is inverted (lower drawdown = better, positive delta).

### User Story 4 - Monte Carlo Bootstrap (Priority: P1)

As a quant, I want Monte Carlo bootstrap on backtest results
so that I can quantify confidence intervals around PnL and Sharpe.

**Acceptance Scenarios**:

1. **Given** a BacktestResult with trade_pnls, **When** `run_monte_carlo()` is called with num_runs=1000, **Then** pnl_percentiles (p5/p50/p95), sharpe_percentiles, and 95% CI are returned.
2. **Given** num_trades=0, **When** Monte Carlo runs, **Then** percentiles are single-point at the observed value.
3. **Given** a fixed seed, **When** Monte Carlo runs twice, **Then** results are identical (reproducibility).

### User Story 5 - Copy-Trading Portfolio Backtest (Priority: P0)

As a portfolio manager, I want to simulate the copy-trading pipeline on historical leader trades
so that I can evaluate allocation strategies, execution friction, and per-leader attribution.

**Acceptance Scenarios**:

1. **Given** leader trade streams with quality scores, **When** `run_copy_trading_backtest()` is called, **Then** equity_curve, metrics (Sharpe/Sortino/Calmar/max_dd), per-leader attribution, and rebalance_log are returned.
2. **Given** `allocation_method="equal_weight"`, **When** weights are computed, **Then** all eligible leaders get 1/N weight.
3. **Given** `allocation_method="quality_weighted"`, **When** weights are computed, **Then** higher quality leaders get higher weight.
4. **Given** `allocation_method="edge_weighted"`, **When** weights are computed, **Then** weight = quality * log1p(n_trades).
5. **Given** `max_venue_pct=0.60`, **When** all leaders are on one venue, **Then** venue cap has no effect. When multiple venues, **Then** per-venue exposure <= 60%.
6. **Given** `max_weight_per_leader=0.15`, **When** any leader's uncapped weight exceeds 0.15, **Then** weight is capped and excess redistributed iteratively.
7. **Given** `rebalance_every_n_trades=50`, **When** period 50 is reached, **Then** weights are recomputed from recent Sharpe and logged.
8. **Given** per-leader 5-factor attribution, **When** factor_sum = alpha + fee_drag + timing + correlation + other, **Then** factor_sum == pnl_contribution (balance guaranteed by "other" residual).

### User Story 6 - Execution Friction Modeling (Priority: P0)

As a portfolio manager, I want realistic friction in copy-trading backtests
so that I can distinguish idealized returns from achievable returns.

**Acceptance Scenarios**:

1. **Given** `gate_rejection_rate=0.25`, **When** backtest runs, **Then** 25% of trade signals are randomly zeroed (seeded RNG for reproducibility).
2. **Given** `gate_rejection_rate=1.0`, **When** all signals zeroed, **Then** equity stays flat (total_return ~0%).
3. **Given** `latency_decay_enabled=True` and leader is `latency_arb`, **When** returns are computed, **Then** returns multiplied by 0.20 (80% edge decay).
4. **Given** `latency_decay_enabled=True` and leader is `copyable`, **When** returns are computed, **Then** returns multiplied by 0.70 (30% decay).
5. **Given** `latency_decay_enabled=True` and leader is `robust`, **When** returns are computed, **Then** no decay (multiplier 1.0).
6. **Given** `regime_sizing_enabled=True`, **When** rolling vol > 1.5x average, **Then** effective weights halved (volatile regime).
7. **Given** `drawdown_throttle_enabled=True` and portfolio in drawdown, **When** drawdown > threshold, **Then** effective weights reduced linearly to floor at max drawdown.
8. **Given** monotonically profitable stream, **When** throttle enabled, **Then** throttle never activates (no effect).

### User Story 7 - Walk-Forward Optimization (Priority: P1)

As a quant, I want walk-forward validation with parameter stability analysis
so that I know if model performance is robust across time windows.

**Acceptance Scenarios**:

1. **Given** DataFrame, feature_names, and WalkForwardConfig, **When** `run_walk_forward()` is called, **Then** per-window OOS metrics, aggregate OOS stats, consistency_ratio, and param_stability are returned.
2. **Given** `window_mode="anchored"`, **When** splits are generated, **Then** training window expands forward (anchored walk-forward).
3. **Given** `window_mode="sliding"`, **When** splits are generated, **Then** fixed-size sliding windows are used.
4. **Given** param_grid with multiple values, **When** grid search runs, **Then** best params per window are tracked and stability is reported (CV < 0.2 = stable, < 0.5 = moderate, else unstable).

### User Story 8 - Risk-of-Ruin Analysis (Priority: P1)

As a risk manager, I want P(ruin) curves and sizing bands from historical PnLs
so that I can set position sizes that keep ruin probability within tolerance.

**Acceptance Scenarios**:

1. **Given** trade_pnls, **When** `simulate_ruin_curve()` is called, **Then** P(ruin) is computed at each fraction via block bootstrap Monte Carlo.
2. **Given** `compute_binary_ruin_probability()`, **When** edge > 0, **Then** P(ruin) computed analytically via classical gambler's ruin formula.
3. **Given** `compute_binary_ruin_probability()`, **When** edge <= 0, **Then** P(ruin) = 1.0.
4. **Given** a ruin curve, **When** `compute_sizing_bands()` is called, **Then** conservative (P(ruin)<=1%), moderate (<=5%), aggressive (<=10%) fractions are returned.
5. **Given** `build_ruin_bundle()`, **When** analysis completes, **Then** a validated ruin bundle with JSON + markdown report is written.

### User Story 9 - Convexity Validation (Priority: P2)

As a quant, I want gamma proxy, tail metrics, and crisis alpha analysis
so that I can verify strategy convexity profile before deployment.

**Acceptance Scenarios**:

1. **Given** strategy and benchmark returns, **When** `compute_gamma_proxy()` is called, **Then** quadratic regression R_s = alpha + beta*R_b + gamma*R_b^2 returns coefficients with R-squared.
2. **Given** gamma > 0, **Then** strategy exhibits positive convexity (benefits from large moves).
3. **Given** returns array, **When** `compute_tail_metrics()` is called, **Then** skewness, excess kurtosis, tail ratio (95/5), VaR(5%), and CVaR(5%) are returned.
4. **Given** strategy and benchmark returns, **When** `compute_crisis_alpha()` is called, **Then** crisis windows (benchmark cumulative return < threshold) are identified and strategy alpha during those windows is computed.

### User Story 10 - Cross-Venue Evaluation (Priority: P2)

As a quant, I want to compare strategy performance across venues with different fee structures and latency
so that I can identify the optimal venue for deployment.

**Acceptance Scenarios**:

1. **Given** predictions and prices for multiple venues, **When** `evaluate_venue()` is called per venue, **Then** net_pnl, Sharpe, hit_rate, and cost metrics are returned per venue.
2. **Given** `staleness_sensitivity()`, **When** staleness sweeps 0 to max, **Then** performance degradation curve is generated.
3. **Given** venue metrics, **When** `compare_venue_strategies()` is called, **Then** best venue by Sharpe is identified with sharpe_delta and fee_drag_delta.
4. **Given** `build_cross_venue_bundle()`, **Then** a validated cross-venue bundle is written.

### User Story 11 - Portfolio-Level Backtest (Priority: P1)

As a portfolio manager, I want multi-strategy portfolio backtesting with allocation methods
so that I can evaluate combined strategy performance with rebalancing and correlation awareness.

**Acceptance Scenarios**:

1. **Given** multiple strategy equity curves, **When** `run_portfolio_backtest()` is called, **Then** combined equity curve, metrics, per-strategy attribution, and correlation matrix are returned.
2. **Given** `allocation_method="equal_weight"`, **Then** 1/N allocation.
3. **Given** `allocation_method="risk_parity"`, **Then** inverse-volatility weighting.
4. **Given** `allocation_method="mean_variance"`, **Then** Sharpe-maximizing weights (long-only constraint, regularized covariance).

### User Story 12 - Regime-Aware Position Sizing (Priority: P1)

As a quant, I want position sizing that adapts to volatility regime and drawdown
so that exposure is automatically reduced during hostile market conditions.

**Acceptance Scenarios**:

1. **Given** `RegimePositionSizer` with default config, **When** regime is "crisis", **Then** size multiplied by 0.2.
2. **Given** drawdown > threshold, **When** `DrawdownThrottle.get_multiplier()` is called, **Then** multiplier decreases linearly from 1.0 to min_multiplier.
3. **Given** `use_per_regime_kelly=True` and 10+ trades per regime, **When** `update_per_regime_kelly()` is called, **Then** Kelly fraction is computed per regime.
4. **Given** `use_vol_forecast=True`, **When** vol forecast is available, **Then** regime multiplier is blended with vol-based adjustment.

### User Story 13 - Volatility Transition Forecast (Priority: P2)

As a quant, I want to predict next-period volatility regime from current features
so that I can preemptively adjust position sizing before regime changes.

**Acceptance Scenarios**:

1. **Given** regime IDs and features, **When** `train_transition_model()` is called, **Then** a classifier (logistic/random_forest) is trained on (current_features + current_regime) -> next_regime transitions.
2. **Given** a trained model, **When** `calibrate_and_predict()` is called, **Then** accuracy, Brier score, and ECE are computed.
3. **Given** `build_vol_transition_bundle()`, **Then** a validated bundle with predictions + calibration is written.

---

## Requirements

### Functional Requirements

#### Core Backtest Engine

- **FR-001**: `BacktestConfig` MUST support: starting_equity, taker_fee_rate, slippage_ticks, size, position_size_mode (fixed/fixed_fraction/kelly/regime_aware), position_fraction, kelly_fraction, regime_sizing_config, latency_snapshots.
- **FR-002**: `BacktestResult` MUST contain: total_pnl, total_fees, net_pnl, max_drawdown, num_trades, win_rate, sharpe_ratio, sortino_ratio, final_equity (Crank parity fields).
- **FR-003**: `run_backtest()` MUST compute features per snapshot via `compute_features()`, apply model predict, generate signal via threshold comparison, and fill at book with fee/slippage.
- **FR-004**: Sharpe MUST be computed as (mean return / std return) * sqrt(252). Sortino MUST use downside deviation (target 0).
- **FR-005**: Latency simulation: when `latency_snapshots > 0`, fills queue to N snapshots later and execute at that bar's book (Crank parity).
- **FR-006**: `final_equity = starting_equity + realized_pnl - total_fees`. This identity MUST hold.

#### ONNX Backtest

- **FR-010**: `run_backtest_onnx()` MUST load ONNX via onnxruntime, reconstruct scaler from feature config normalization, and delegate to `run_backtest()`.
- **FR-011**: Feature config MUST have `feature_names` and optional `normalization` (per-feature mean/std).

#### Statistical A/B Testing

- **FR-020**: `run_ab_test()` MUST run both models on identical data with identical config.
- **FR-021**: `paired_ttest()` MUST use scipy.stats.ttest_rel on per-trade PnL arrays. Handle NaN (identical arrays) by returning p=1.0.
- **FR-022**: `bootstrap_ci()` MUST resample trade PnL differences with replacement, compute percentile-based CI, and derive two-sided p-value from bootstrap distribution.
- **FR-023**: `cohens_d()` MUST compute effect size as mean(diff) / std(diff). Cap at 10.0 when std is zero but mean is nonzero.
- **FR-024**: Recommendation logic: "inconclusive" if net_pnl stat test not significant. "promote_challenger" if all (or any, per policy) metric deltas favor challenger.
- **FR-025**: `max_drawdown` delta MUST be inverted: positive delta = challenger has lower drawdown = better.

#### Monte Carlo

- **FR-030**: `run_monte_carlo()` MUST resample trade_pnls with replacement to build synthetic equity curves per run.
- **FR-031**: Percentiles MUST include p5, p50, p95 for both net_pnl and sharpe_ratio.
- **FR-032**: 95% CI MUST use 2.5th and 97.5th percentiles of bootstrap PnL distribution.
- **FR-033**: Seed MUST be respected for reproducibility.

#### Copy-Trading Backtest

- **FR-040**: Eligible leaders MUST pass quality_score >= min_quality AND len(trades) >= min_trades_per_leader.
- **FR-041**: Three allocation methods: equal_weight (1/N), quality_weighted (quality / sum), edge_weighted (quality * log1p(trades) / sum).
- **FR-042**: Venue cap: iterative redistribution, max 5 passes, renormalize to sum=1.
- **FR-043**: Leader cap: iterative redistribution, max 10 passes, renormalize to sum=1.
- **FR-044**: Rebalancing: every N periods, recompute weights from recent Sharpe, log old/new weights and weight_shift.
- **FR-045**: Per-leader 5-factor attribution: leader_alpha, fee_drag, timing_slippage, correlation_cost, other (residual guaranteeing balance).
- **FR-046**: Metrics: total_return_pct, annualized_return_pct, max_drawdown_pct, sharpe_ratio, sortino_ratio, calmar_ratio, win_rate, final_equity, n_periods.

#### Execution Friction (Copy-Trading)

- **FR-050**: Gate rejection: zero out `gate_rejection_rate` fraction of return signals with seeded RNG (seed=42).
- **FR-051**: Latency decay: multiply returns by temporal_arb_class multiplier (robust=1.0, copyable=0.70, latency_arb=0.20).
- **FR-052**: Regime sizing: rolling 20-period vol ratio vs expanding-window vol. >1.5x = halve, <0.5x = +10%, else no change. Do NOT renormalize (partial cash).
- **FR-053**: Drawdown throttle: linear interpolation from threshold to max. Do NOT renormalize (partial cash = reduced exposure).
- **FR-054**: All friction toggles MUST default to off/disabled for backward compatibility.

#### Walk-Forward Optimization

- **FR-060**: Two window modes: "anchored" (expanding train) and "sliding" (fixed window size with step).
- **FR-061**: Grid search over param_grid per window with best params selected by val_f1.
- **FR-062**: Parameter stability: CV of numeric params across windows (stable < 0.2, moderate < 0.5, unstable >= 0.5).
- **FR-063**: Consistency ratio: fraction of windows where OOS f1 > 0.5.

#### Risk-of-Ruin

- **FR-070**: `compute_binary_ruin_probability()` MUST use classical gambler's ruin formula. P(ruin)=1 when edge<=0.
- **FR-071**: `simulate_ruin_curve()` MUST use block bootstrap (contiguous trade chunks) with configurable block_length.
- **FR-072**: Sizing bands: conservative (1%), moderate (5%), aggressive (10%) P(ruin) thresholds.
- **FR-073**: `build_ruin_bundle()` MUST produce validated bundle with ruin_curve.json, scenario_bundle.json, and markdown report.

#### Convexity Validation

- **FR-080**: Gamma proxy via quadratic regression: R_s = alpha + beta*R_b + gamma*R_b^2. gamma > 0 = positive convexity.
- **FR-081**: Tail metrics: skewness, excess kurtosis, tail ratio (95/5), VaR(5%), CVaR(5%).
- **FR-082**: Crisis alpha: rolling window detection where cumulative benchmark return < threshold. Non-overlapping windows.

#### Cross-Venue Evaluation

- **FR-090**: `evaluate_venue()` MUST apply signal staleness (np.roll) and trade costs (taker_fee_rate * trade changes).
- **FR-091**: `staleness_sensitivity()` MUST sweep 0..max_staleness and return performance at each step.
- **FR-092**: `compare_venue_strategies()` MUST sort by Sharpe, report sharpe_delta (best - worst) and fee_drag_delta.

#### Portfolio Backtest

- **FR-100**: Three allocation methods: equal_weight, risk_parity (inverse vol), mean_variance (regularized OLS, long-only).
- **FR-101**: Rebalancing at configurable frequency with correlation-lookback window.
- **FR-102**: Per-strategy attribution: PnL contribution, risk contribution, standalone Sharpe.
- **FR-103**: Pairwise correlation matrix.

#### Regime-Aware Position Sizing

- **FR-110**: `RegimePositionSizer.compute_size()` = base_size * regime_mult * drawdown_throttle * kelly_mult.
- **FR-111**: `DrawdownThrottle.get_multiplier()`: 1.0 below threshold, linear to min_multiplier at max drawdown.
- **FR-112**: Per-regime Kelly: computed from win_rate and avg_win/avg_loss per regime (min 10 trades).
- **FR-113**: Vol-forecast blending: regime_mult * ((1-w) + w * (historical_vol / vol_forecast)).

#### Volatility Transition Forecast

- **FR-120**: Train classifier on (current_features + current_regime) -> next_regime.
- **FR-121**: Calibration: accuracy, multi-class Brier score, Expected Calibration Error (10 bins).
- **FR-122**: Bundle output: model metadata JSON + predictions Parquet + markdown report.

#### Scenarios

- **FR-130**: `BACKTEST_SCENARIOS`: named config overrides (default, high_slippage, low_liquidity).
- **FR-131**: `apply_scenario()` MUST return new BacktestConfig with overrides applied. Unknown scenarios return base unchanged.

### API Endpoints

- **FR-140**: POST `/api/backtest/run` — run ML backtest with model/data/config.
- **FR-141**: POST `/api/backtest/ml/run` — run ML backtest (ONNX variant).
- **FR-142**: POST `/api/backtest/copy-trading` — run copy-trading portfolio backtest.
- **FR-143**: POST `/api/backtest/walk-forward` — run walk-forward optimization.
- **FR-144**: POST `/api/backtest/regime-sizing` — run regime-aware sizing backtest.
- **FR-145**: POST `/api/backtest/portfolio` — run portfolio-level backtest.
- **FR-146**: Job tracking: submit/list/get/compare for both legacy and ML backtests.
- **FR-147**: Parameter search: submit/list/get for both legacy and ML parameter grid search.

### Non-Functional Requirements

- **NFR-001**: All metric formulas MUST match Crank's implementations for parity comparison.
- **NFR-002**: All random operations MUST accept a seed parameter for reproducibility.
- **NFR-003**: Bundle outputs MUST pass `validate_bundle()` from the export module.
- **NFR-004**: numpy, pandas, scipy, sklearn are core dependencies (not optional).

---

## Key Entities

- **BacktestConfig / BacktestResult**: Core config and result aligned with Crank.
- **ABTestConfig / ABTestResult / ModelMetrics / StatTestResult**: Statistical A/B testing framework.
- **MonteCarloResult**: Bootstrap percentiles and confidence intervals.
- **LeaderTradeStream**: Historical trade stream per leader with temporal arb classification.
- **CopyTradingBacktestConfig / CopyTradingBacktestResult**: Copy-trading simulation with 4-layer friction.
- **WalkForwardConfig / WindowResult**: Walk-forward optimization with parameter stability.
- **RuinCurvePoint / SizingBands**: Risk-of-ruin analysis outputs.
- **RegimeSizingConfig / DrawdownThrottle / RegimePositionSizer**: Adaptive position sizing.
- **VenueConfig / VenueComparisonResult**: Cross-venue evaluation.
- **PortfolioBacktestConfig**: Multi-strategy portfolio configuration.
- **CrisisWindow**: Crisis alpha analysis period.

---

## Dependencies

- **Spec 003 (Execution)**: Execution module uses BacktestResult in live-vs-backtest comparison. retrain_executor.py runs backtests as part of the validation pipeline.
- **Spec 005 (Export, planned)**: Bundle builders (ruin, convexity, cross_venue, vol_transition) use `BundleWriter` and `validate_bundle()` from the export module.
- **Feature pipeline**: `mentat.features.pipeline.compute_features()` — feature computation per snapshot.
- **Training pipeline**: `mentat.training.trainer.train_classifier()` — used by walk-forward grid search.
- **Labeling pipeline**: `mentat.labeling.splits` — walk-forward and sliding window splits.
- **Feature config**: `mentat.features.config.load_feature_config()` — used by ONNX runner.
- **Data loaders**: `mentat.loaders.load_snapshots()` — Parquet data loading.

---

## Success Criteria

- **SC-001**: BacktestResult fields match Crank's definition exactly (parity requirement).
- **SC-002**: `final_equity = starting_equity + realized_pnl - total_fees` holds for all backtests.
- **SC-003**: Copy-trading 5-factor attribution balances to pnl_contribution per leader.
- **SC-004**: Statistical tests handle edge cases: identical arrays (p=1), <2 trades (no test), NaN (safe defaults).
- **SC-005**: All friction toggles default to off — enabling friction always reduces (or equals) idealized returns.
- **SC-006**: All bundle outputs pass `validate_bundle()`.
- **SC-007**: All ~100 backtest-related tests pass.

---

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- The "other" factor in copy-trading attribution is a balance-guaranteeing residual: `other = weighted_pnl - (alpha + fee_drag + timing + correlation)`. Same algebraic pattern as `correlation_cost` in Spec 003.
- `_apply_venue_cap()` and `_apply_leader_cap()` use iterative redistribution (5/10 passes) because single-pass redistribution can violate caps when excess flows to already-capped entries.
- Regime sizing in copy-trading does NOT renormalize weights after scaling — reduced weights mean partial cash, which is the intended behavior.
- Drawdown throttle similarly does NOT renormalize — reduced sizing means reduced exposure, not rebalanced exposure.
- The copy-trading backtester uses a fixed RNG seed (42) for gate rejection to ensure deterministic results across runs.
- Walk-forward optimization filters out windows with <20 train or <5 test samples.
- Monte Carlo uses `random.randint()` (Python stdlib) not numpy — this is intentional for the specific bootstrap pattern used.
- Vol transition model augments features with `current_regime` as an additional input column.
