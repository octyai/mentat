# PRDM1 — Model A/B Testing: Statistical Engine + A/B Orchestrator

**PRD:** `PRD-P0-PHASE-4-model-ab-testing-260303.md`
**Doc ID:** M-PRD-035 / M1
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Complete
**Last updated:** 2026-03-03

> PRDM1 covers the **statistical test engine** (`paired_ttest`, `bootstrap_ci`, `cohens_d`, `compute_stat_test`), the core dataclasses (`ABTestConfig`, `ModelMetrics`, `ABTestResult`, `StatTestResult`), the **A/B test orchestrator** (`run_ab_test()`), and the **flat-file registry** (`ABTestRegistry`) with full CRUD. No API endpoints, no strategy registry integration, no bundle validation in this milestone.

---

## Tasks

- [x] T1: `src/mentat/backtest/ab_stats.py` — Statistical test functions: `paired_ttest(x, y)` returns (t_stat, p_value); `bootstrap_ci(x, y, n_bootstrap=10000, ci=0.95)` returns (lower, mean, upper); `cohens_d(x, y)` returns float and classification; `compute_stat_test(champion_trades, challenger_trades, config)` orchestrates all three and returns `StatTestResult` with p_value, t_statistic, cohens_d, ci_lower, ci_mean, ci_upper, mean_diff, recommendation
- [x] T2: `src/mentat/backtest/ab_test.py` — Dataclasses: `ABTestConfig` (champion_model_id, challenger_model_id, backtest_start, backtest_end, data_source, metric, confidence_level=0.95, min_trades=30); `ModelMetrics` (model_id, total_trades, mean_pnl, std_pnl, sharpe, max_drawdown, win_rate, realized_edge, total_return); `ABTestResult` (test_id, created_at, config, champion_metrics, challenger_metrics, stat_test_result, notes="")
- [x] T3: `src/mentat/backtest/ab_test.py` — `run_ab_test(config, data_loader, registry)` orchestrator: load champion and challenger models; run backtest on identical data; extract per-trade metrics for both; align trade results; compute `StatTestResult` via `compute_stat_test()`; create `ABTestResult` with uuid4 test_id; persist via `registry.save()`; return result; handle errors (model not found, insufficient trades, backtest failure) with descriptive messages
- [x] T4: `src/mentat/inference/ab_registry.py` — `ABTestRegistry` class: `__init__(registry_dir)` creates `ab_tests/` if missing; `save(result)` writes to `ab_tests/{test_id}.json` with JSON serialization; `load(test_id)` deserializes and returns `ABTestResult`; `scan()` lists all test_ids sorted descending; `list()` loads and returns all results; `get(test_id)` alias for load; `delete(test_id)` removes file; all methods handle missing files with KeyError
- [x] T5: `src/mentat/backtest/__init__.py` — Export `paired_ttest`, `bootstrap_ci`, `cohens_d`, `compute_stat_test`, `ABTestConfig`, `ModelMetrics`, `ABTestResult`, `run_ab_test`
- [x] T6: `src/mentat/inference/__init__.py` — Export `ABTestRegistry`

---

## Tests (32 tests in `tests/test_ab_test.py`)

### Statistical functions (T1)

- [x] test_paired_ttest_known_example — Paired t-test on synthetic data matches scipy.stats result
- [x] test_paired_ttest_perfect_agreement — Two identical arrays produce t_stat=0, p_value=1.0
- [x] test_paired_ttest_one_sample_difference — Known difference produces correct t-stat and p-value
- [x] test_bootstrap_ci_mean_in_interval — Bootstrap CI includes sample mean
- [x] test_bootstrap_ci_symmetric — Symmetric data produces approximately symmetric CI
- [x] test_bootstrap_ci_n_bootstrap_respected — n_bootstrap parameter controls sample count
- [x] test_cohens_d_negligible — d in [0.0, 0.2) classified as negligible
- [x] test_cohens_d_small — d in [0.2, 0.5) classified as small
- [x] test_cohens_d_medium — d in [0.5, 0.8) classified as medium
- [x] test_cohens_d_large — d in [0.8, inf) classified as large
- [x] test_cohens_d_zero_effect — Two identical arrays produce d ≈ 0
- [x] test_compute_stat_test_orchestrates_all_three — Returns StatTestResult with all fields populated

### Dataclasses (T2)

- [x] test_abtestconfig_defaults — Default fields match PRD spec (confidence_level=0.95, min_trades=30)
- [x] test_abtestconfig_fields_required — Missing champion_model_id raises TypeError
- [x] test_modelmetrics_all_fields — All 9 fields required; instantiation succeeds with valid values
- [x] test_abtestresult_test_id_required — test_id field is mandatory
- [x] test_abtestresult_created_at_iso8601 — created_at is ISO 8601 string
- [x] test_abtest_result_stat_test_result_nested — stat_test_result is nested StatTestResult object

### ABTestRegistry CRUD (T4)

- [x] test_registry_init_creates_directory — `ABTestRegistry(dir)` creates `ab_tests/` subdir
- [x] test_registry_save_writes_json — `save(result)` creates `ab_tests/{test_id}.json` with valid JSON
- [x] test_registry_load_deserializes — `load(test_id)` returns equivalent `ABTestResult`
- [x] test_registry_load_missing_raises_keyerror — `load(nonexistent)` raises KeyError
- [x] test_registry_scan_returns_all_ids — `scan()` returns list of all test_ids
- [x] test_registry_scan_sorted_desc — `scan()` sorts by created_at descending
- [x] test_registry_list_returns_all_results — `list()` loads and returns all results
- [x] test_registry_get_alias_for_load — `get(test_id)` returns same as `load(test_id)`
- [x] test_registry_delete_removes_file — `delete(test_id)` removes file; subsequent load raises KeyError
- [x] test_registry_delete_missing_raises_keyerror — `delete(nonexistent)` raises KeyError

### A/B Test Orchestrator (T3)

- [x] test_run_ab_test_loads_both_models — Orchestrator loads champion and challenger from artifact registry
- [x] test_run_ab_test_runs_backtests — Both models run on identical data; results returned
- [x] test_run_ab_test_aligns_trades — Same trades analyzed by both models
- [x] test_run_ab_test_computes_stats — Statistical tests run; StatTestResult populated
- [x] test_run_ab_test_persists_result — ABTestResult saved to registry; retrievable via registry.get()
- [x] test_run_ab_test_model_not_found — Raises ValueError when champion or challenger not in artifact registry
- [x] test_run_ab_test_insufficient_trades — Raises ValueError when fewer than config.min_trades

---

## Definition of Done

- [x] dataset contract changes: N/A (no Parquet or feature vector changes; A/B tests operate on existing metrics)
- [x] feature contract changes: N/A (statistical tests are parameter-agnostic; work on any metric stream)
- [x] export + ingestion validation: N/A (no model bundle output in PRDM1; AB_TEST bundle defined in PRDM2)
- [x] parity test pass/fail: all 32 new tests pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/backtest/ab_stats.py` | Statistical test functions: paired_ttest, bootstrap_ci, cohens_d, compute_stat_test |
| `src/mentat/backtest/ab_test.py` | ABTestConfig, ModelMetrics, ABTestResult, StatTestResult dataclasses; run_ab_test orchestrator |
| `src/mentat/inference/ab_registry.py` | ABTestRegistry class with save, load, scan, list, get, delete CRUD methods |
| `src/mentat/backtest/__init__.py` | Exports: paired_ttest, bootstrap_ci, cohens_d, compute_stat_test, ABTestConfig, ModelMetrics, ABTestResult, run_ab_test |
| `src/mentat/inference/__init__.py` | Exports: ABTestRegistry |
| `tests/test_ab_test.py` | 32 tests covering statistical functions, dataclasses, registry CRUD, and orchestrator |
