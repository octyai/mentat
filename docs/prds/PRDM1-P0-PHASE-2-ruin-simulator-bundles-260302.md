# PRDM1 — Ruin Simulator Bundles

**PRD:** PRD-P0-PHASE-2-ruin-simulator-bundles-260228.md
**Milestone:** 1 of 1
**Last updated:** 2026-03-02

## Milestone goal

Build a ruin probability simulator that produces P(ruin) vs position fraction curves, scenario comparisons, and sizing recommendations. Output as a validated `ruin` bundle.

## Existing infrastructure (already done)

- `backtest/monte_carlo.py` — `run_monte_carlo()` resamples trade PnLs with replacement, produces PnL/Sharpe percentiles
- `backtest/runner.py` — `BacktestResult` with trade_pnls, equity_curve, win_rate, sharpe
- `export/bundle_writer.py` — `BundleWriter` writes artifact bundles
- `export/artifact_schema.py` — `BundleType.RUIN`, `REQUIRED_FILES` = [ruin_curve.json, scenario_bundle.json]

## Tasks

- [x] **Task:** Create `compute_binary_ruin_probability(win_rate, payoff_ratio, fraction)` — analytic P(ruin) using gambler's ruin formula
  - Files: `src/mentat/backtest/ruin.py`
  - Tests: `tests/test_ruin_bundle.py` — win_rate=0→1.0, win_rate=1→0.0, increases with fraction, bounded [0,1]
  - Pass/Fail: Pass (4/4)

- [x] **Task:** Create `simulate_ruin_curve(trade_pnls, fractions, equity, n_runs, block_length, seed)` — block bootstrap simulator computing P(ruin) + drawdown stats at each fraction
  - Files: `src/mentat/backtest/ruin.py`
  - Tests: `tests/test_ruin_bundle.py` — monotonic with fraction, deterministic, empty returns empty, drawdown stats present
  - Pass/Fail: Pass (4/4)

- [x] **Task:** Create `compute_sizing_bands(ruin_curve, thresholds)` — conservative (1%) / moderate (5%) / aggressive (10%) fractions
  - Files: `src/mentat/backtest/ruin.py`
  - Tests: `tests/test_ruin_bundle.py` — ordering correct, all in valid range
  - Pass/Fail: Pass (2/2)

- [x] **Task:** Create `build_ruin_bundle(trade_pnls, output_dir, ...)` — run simulation for baseline + optional stress scenarios, write via BundleWriter, validate
  - Files: `src/mentat/backtest/ruin.py`
  - Tests: `tests/test_ruin_bundle.py` — files present, validates, correct JSON keys, scenario support, deterministic
  - Pass/Fail: Pass (5/5)

- [x] **Task:** Generate `report.md` — trade stats, sizing bands table, ruin curve table, scenario comparison
  - Files: `src/mentat/backtest/ruin.py` (`generate_ruin_report()`)
  - Tests: `tests/test_ruin_bundle.py` — report contains expected section headers
  - Pass/Fail: Pass (1/1)

- [x] **Task:** Add CLI `mentat run-ruin --trade-pnls <json> --output <dir> [--starting-equity] [--n-runs] [--block-length] [--ruin-threshold] [--name] [--seed]`
  - Files: `src/mentat/cli.py`
  - Tests: manual — CLI subparser added, accepts JSON file or dict with trade_pnls key
  - Pass/Fail: Pass

## Test summary

- **16 new tests** in `tests/test_ruin_bundle.py`: all pass
- **162 total tests** (including all existing): all pass
- 0 regressions

## Definition of Done

- [x] `mentat run-ruin` produces a validated ruin bundle
- [x] Ruin curve is reproducible with same seed
- [x] Sizing bands recommend fractions for target P(ruin) thresholds
- [x] Bundle passes `validate_bundle` for ruin type
