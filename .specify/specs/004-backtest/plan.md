# Implementation Plan: Backtest Module

**Branch**: `004-backtest` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

The backtest module provides 7 distinct backtesting modes for strategy validation, statistical comparison, and risk analysis. It is the quality gate between research and live trading — no model deploys without passing backtest validation. The module produces Crank-parity metrics and validated bundles consumed by the export pipeline.

## Technical Context

**Language/Version**: Python 3.12+, NumPy, Pandas, SciPy, scikit-learn, onnxruntime
**Primary Dependencies**:
- `mentat.features.pipeline` — feature computation per snapshot
- `mentat.features.config` — feature config loading for ONNX
- `mentat.training.trainer` — model training (walk-forward)
- `mentat.labeling.splits` — train/test splitting
- `mentat.export.bundle_writer` — validated bundle output
- `mentat.loaders` — Parquet data loading

**Performance Goals**: Core backtest < 1s for 10k snapshots. Monte Carlo 1k runs < 5s. Ruin simulation scales with fractions * n_runs.

## Architecture

### Module Structure

```
src/mentat/backtest/
+-- __init__.py             # Re-exports all public APIs
+-- runner.py               # Core ML backtest engine (BacktestConfig, BacktestResult, run_backtest)
+-- onnx_runner.py          # ONNX model backtest (run_backtest_onnx)
+-- ab_test.py              # A/B testing framework (ABTestConfig, run_ab_test)
+-- ab_stats.py             # Statistical tests (paired_ttest, bootstrap_ci, cohens_d)
+-- monte_carlo.py          # Bootstrap Monte Carlo (run_monte_carlo, MonteCarloResult)
+-- copy_trading.py         # Copy-trading portfolio backtest with 4-layer friction
+-- portfolio.py            # Multi-strategy portfolio backtest (equal/risk_parity/mean_variance)
+-- walk_forward.py         # Walk-forward optimization with parameter stability
+-- ruin.py                 # Risk-of-ruin analysis (analytic + block bootstrap)
+-- regime_sizing.py        # Regime-aware position sizing (DrawdownThrottle, RegimePositionSizer)
+-- convexity.py            # Convexity validation (gamma proxy, tail metrics, crisis alpha)
+-- cross_venue.py          # Cross-venue evaluation (staleness sensitivity)
+-- vol_transition.py       # Volatility regime transition forecast
+-- attribution.py          # Per-strategy attribution (PnL/risk contribution)
+-- scenarios.py            # Named scenario presets (high_slippage, low_liquidity)

src/mentat/api/routes/
+-- backtest.py             # 16+ API endpoints (router)
```

### Backtest Mode Taxonomy

```
Backtesting Modes
+-- Single-Model ML Backtest (runner.py)
|   +-- ONNX variant (onnx_runner.py)
|   +-- With scenario stress-testing (scenarios.py)
|
+-- Model Comparison
|   +-- A/B Test (ab_test.py + ab_stats.py)
|   +-- Monte Carlo Bootstrap (monte_carlo.py)
|
+-- Portfolio Simulation
|   +-- Copy-Trading Portfolio (copy_trading.py)
|   |   +-- 4-Layer Friction: gate_rejection, latency_decay, regime_sizing, drawdown_throttle
|   +-- Multi-Strategy Portfolio (portfolio.py)
|
+-- Optimization & Validation
|   +-- Walk-Forward (walk_forward.py)
|   +-- Regime-Aware Sizing (regime_sizing.py)
|
+-- Risk & Robustness
|   +-- Risk-of-Ruin (ruin.py)
|   +-- Convexity Validation (convexity.py)
|   +-- Cross-Venue Evaluation (cross_venue.py)
|   +-- Vol Transition Forecast (vol_transition.py)
```

### Copy-Trading Friction Pipeline

```
Raw Leader Returns
  |
  v
[1] Gate Rejection (rate=0.25)
  | Zero out rejected signals (seeded RNG)
  v
[2] Latency Decay (per temporal_arb_class)
  | robust=1.0x, copyable=0.70x, latency_arb=0.20x
  v
[3] Regime Sizing (rolling vol ratio)
  | >1.5x avg vol → 0.50x, <0.5x → 1.10x
  | (weights not renormalized: partial cash)
  v
[4] Drawdown Throttle (equity-curve aware)
  | Linear reduction: threshold→1.0, max→floor
  | (weights not renormalized: reduced exposure)
  v
Effective Returns → Equity Curve
```

### Key Design Decisions

1. **Crank metric parity**: Sharpe, Sortino, max_drawdown use identical formulas to Crank's Rust backtest_engine.rs. This enables direct comparison of Mentat backtest vs Crank live results.

2. **Balance-guaranteeing residuals**: Both copy-trading attribution ("other") and execution attribution ("correlation_cost") use the same algebraic pattern: residual = total - sum_of_known_factors. This guarantees decomposition always balances.

3. **Partial cash via non-renormalization**: When regime sizing or drawdown throttle reduce weights, the weights are NOT renormalized. Sum < 1 means the remainder is implicitly cash. This models real behavior where risk events reduce exposure to cash, not rebalance to smaller positions.

4. **Deterministic friction**: Gate rejection uses seed=42 to ensure identical results across runs. This is critical for A/B comparisons with vs without friction.

5. **Iterative redistribution for caps**: Venue and leader caps use multi-pass iterative redistribution because single-pass can violate caps when excess flows to other capped entries. 5 passes for venues, 10 for leaders — empirically sufficient.

6. **Block bootstrap for ruin**: Standard bootstrap breaks temporal dependence in trade sequences. Block bootstrap preserves contiguous stretches, giving more realistic ruin estimates for serially correlated trades.

## Project Structure

```text
src/mentat/backtest/
    __init__.py              ~30 lines   — re-exports
    runner.py               ~310 lines   — core engine
    onnx_runner.py          ~133 lines   — ONNX variant
    ab_test.py              ~262 lines   — A/B framework
    ab_stats.py             ~158 lines   — stat tests
    monte_carlo.py          ~124 lines   — bootstrap MC
    copy_trading.py         ~590 lines   — copy-trading sim
    portfolio.py            ~208 lines   — multi-strategy
    walk_forward.py         ~297 lines   — walk-forward opt
    ruin.py                 ~448 lines   — risk-of-ruin
    regime_sizing.py        ~187 lines   — adaptive sizing
    convexity.py            ~311 lines   — convexity validation
    cross_venue.py          ~266 lines   — cross-venue eval
    vol_transition.py       ~233 lines   — vol transition
    attribution.py           ~70 lines   — strategy attribution
    scenarios.py             ~37 lines   — presets

src/mentat/api/routes/
    backtest.py             ~665 lines   — 16+ endpoints

tests/
    test_backtest.py        ~152 lines   — core engine
    test_portfolio_backtest.py ~84 lines — portfolio + attribution
    test_copy_trading_backtest.py ~775 lines — comprehensive friction tests
```

## Dependencies

- **Spec 003 (Execution)**: retrain_executor uses backtest as validation gate
- **Spec 005 (Export)**: Bundle builders depend on export module
- **Crank (cross-repo)**: BacktestResult schema is the parity contract

## Testing

- **Unit tests**: ~100 tests across 3 test files
- **Critical invariants**: equity identity, attribution balance, cap enforcement, friction monotonicity
- **Copy-trading tests**: Most comprehensive — 35+ tests covering every friction mode, allocation method, and edge case

## Bundle Integration

| Bundle Type | Builder | Outputs |
|------------|---------|---------|
| `RUIN` | `build_ruin_bundle()` | ruin_curve.json, scenario_bundle.json, report.md |
| `CONVEXITY` | `build_convexity_bundle()` | convexity_metrics.json, report.md |
| `CROSS_VENUE` | `build_cross_venue_bundle()` | xvenue_metrics.json, report.md |
| `VOL_TRANSITION` | `build_vol_transition_bundle()` | vol_trans_model.json, predictions.parquet, report.md |
| `PORTFOLIO_BACKTEST` | (via routes) | JSON response |

## Future Considerations

- Walk-forward could support more estimators beyond logistic/random_forest.
- Cross-venue evaluation uses a simplified signal model (sign of prediction); could use the full fill-at-book model from runner.py.
- Ruin simulation scales O(fractions * n_runs * n_trades); for large datasets, could benefit from vectorization or parallel execution.
- Copy-trading correlation cost uses average-other-leader returns; could use full pairwise decomposition for more precise attribution.
- The module has no explicit Prometheus metrics — could add backtest_duration and backtest_count counters.
