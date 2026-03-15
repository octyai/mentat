# PRDM1 — Convexity Validation Bundles

**PRD:** PRD-P0-PHASE-2-convexity-validation-bundles-260228.md
**Milestone:** 1 of 1
**Last updated:** 2026-03-02

## Milestone goal

Produce convexity validation artifacts: gamma proxy (quadratic regression), skew/kurtosis/tail metrics, crisis alpha by window, and cost sensitivity. Output as a validated `convexity` bundle.

## Tasks

- [x] **Task:** Create `compute_gamma_proxy(strategy_returns, benchmark_returns)` — quadratic regression R_s = α + β·R_b + γ·R_b² + ε
  - Files: `src/mentat/backtest/convexity.py`
  - Tests: `tests/test_convexity_bundle.py` — returns dict with alpha/beta/gamma, gamma > 0 for convex strategy, R² in [0,1]
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `compute_tail_metrics(returns)` — skewness, kurtosis, tail ratio, VaR/CVaR at 5%
  - Files: `src/mentat/backtest/convexity.py`
  - Tests: `tests/test_convexity_bundle.py` — all keys present, VaR < 0, CVaR ≤ VaR
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `compute_crisis_alpha(strategy_returns, benchmark_returns, crisis_threshold)` — identify crisis windows, compute strategy alpha during crises
  - Files: `src/mentat/backtest/convexity.py`
  - Tests: `tests/test_convexity_bundle.py` — finds crises on crash data, calm market → 0 crises, has mean_crisis_alpha
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Create `build_convexity_bundle(strategy_returns, benchmark_returns, output_dir)` — run all metrics, write convexity_metrics.json + report.md via BundleWriter, validate
  - Files: `src/mentat/backtest/convexity.py`
  - Tests: `tests/test_convexity_bundle.py` — files present, validates, correct JSON keys
  - Pass/Fail: Pass (3/3)

- [x] **Task:** Generate `report.md` and add CLI `mentat run-convexity`
  - Files: `src/mentat/backtest/convexity.py`, `src/mentat/cli.py`
  - Tests: `tests/test_convexity_bundle.py` — report contains section headers; CLI subparser added
  - Pass/Fail: Pass (1/1)

## Test summary

- **13 new tests** in `tests/test_convexity_bundle.py`: all pass
- **175 total tests** (including all existing): all pass
- 0 regressions

## Definition of Done

- [x] Bundle passes `validate_bundle` for convexity type
- [x] Gamma proxy, tail metrics, and crisis alpha documented in report.md
- [x] CLI `mentat run-convexity` produces validated bundle
