# PRD (P0) — Model A/B Testing (Mentat)

**Doc ID:** M-PRD-035
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Complete
**Owner:** Mentat
**Component:** `mentat` (backtest / model comparison)
**Feeds:** Phase 2/3 trained models (ONNX artifacts), backtest data pipelines
**Consumes:** Strategy registry, model artifacts, backtest results
**Last updated:** 2026-03-03

---

## 1. Problem statement

Phase 3 training and strategy inference produces multiple candidate models — sometimes through hyperparameter sweeps, ensemble combinations, or novel feature engineering approaches. Operators currently have no principled way to:

1. **Compare two models statistically** — which model is truly better, or are they equivalent within noise?
2. **Quantify effect size** — how much better is the champion vs challenger, and is the difference practically meaningful?
3. **Bootstrap confidence intervals** — what is the range of plausible performance gains given finite backtest data?
4. **Orchestrate A/B tests** — run both models on identical data in a single, reproducible operation.
5. **Track test history** — store and query A/B test results, including test date, metadata, and recommendation.
6. **Assign model roles** — mark models as champion (production) or challenger (candidate) within the strategy registry.

Without statistical comparison, deployment decisions rely on point-estimate metrics and intuition, risking poor model selection and regret.

---

## 2. Goals

### 2.1 Phase 4 goals (this PRD)

1. **[P0]** Statistical test engine with three core methods:
   - `paired_ttest()` — paired t-test on per-trade or per-period metrics; return p-value and t-statistic.
   - `bootstrap_ci()` — percentile bootstrap confidence intervals for mean difference; return lower, mean, upper.
   - `cohens_d()` — Cohen's d effect size; classify as negligible, small, medium, large.
2. **[P0]** `StatTestResult` dataclass: p_value, t_stat, cohens_d, ci_lower, ci_mean, ci_upper, mean_diff, recommendation ("champion_wins", "challenger_wins", "no_significant_difference").
3. **[P0]** `ABTestConfig`, `ModelMetrics`, `ABTestResult` dataclasses representing test configuration, per-model metrics, and final test outcome.
4. **[P0]** `run_ab_test()` orchestrator: load champion and challenger models, run backtests on identical data (same splits, same trades), compute per-trade/period metrics, run statistical tests, persist result.
5. **[P0]** `ABTestRegistry` — flat-file JSON-backed registry of A/B tests in `ab_tests/` directory. Methods: save, load, scan, list, get, delete by test ID.
6. **[P0]** Four API endpoints: POST (create test), GET (list tests), GET (get one test by ID), DELETE (remove test).
7. **[P0]** Strategy registry integration: set_ab_role(strategy_id, role) and list_by_role() — track champion/challenger status per strategy.
8. **[P0]** `AB_TEST` bundle type in BundleType enum + REQUIRED_FILES validation.

### 2.2 Non-goals

- Bayesian A/B testing or sequential stopping rules (frequentist methods sufficient for initial scope).
- Multi-armed bandit or continuous optimization (single champion vs challenger comparison only).
- Real-time traffic splitting or live model deployment (offline backtests only; Crank handles online routing).
- A/B test result visualization UI (API data consumed by Crank dashboard).

---

## 3. Data requirements

### 3.1 Inputs (from Phase 2/3)

- **Champion model artifact** (ONNX) — trained model with known acceptance metrics.
- **Challenger model artifact** (ONNX) — candidate model to compare against champion.
- **Backtest data** — identical data feeds, time windows, and trade streams for both models.
- **Per-trade metrics** — entry price, exit price, hold period, slippage, commission, realized PnL, edge estimate.
- **Per-period metrics** — daily/weekly returns, Sharpe, drawdown, max loss, win rate.

### 3.2 Persistence (ABTestRegistry — flat-file JSON)

Directory: `ab_tests/`

Per-test file: `ab_tests/{test_id}.json`

Schema:
```json
{
  "test_id": "test-20260303-001",
  "created_at": "2026-03-03T10:00:00Z",
  "champion_model_id": "model-20260228-v1.0",
  "challenger_model_id": "model-20260302-exp2",
  "backtest_config": {...},
  "champion_metrics": {...},
  "challenger_metrics": {...},
  "stat_test_result": {...},
  "recommendation": "challenger_wins",
  "notes": "Challenger edge 2.3% higher; p-value 0.031"
}
```

---

## 4. Module design

### 4.1 Locations

- `src/mentat/backtest/ab_stats.py` — statistical test functions: `paired_ttest()`, `bootstrap_ci()`, `cohens_d()`, `compute_stat_test()`.
- `src/mentat/backtest/ab_test.py` — `ABTestConfig`, `ModelMetrics`, `ABTestResult`, `ABTest` orchestrator, `run_ab_test()`.
- `src/mentat/inference/ab_registry.py` — `ABTestRegistry` class with full CRUD.
- `src/mentat/api/app.py` — POST/GET/DELETE endpoints for A/B tests.
- `src/mentat/inference/registry.py` — add `ab_role` field to StrategyRegistry; `set_ab_role()`, `list_by_role()` methods.

### 4.2 Dataclasses

```python
@dataclass
class StatTestResult:
    p_value: float                              # p-value from paired t-test
    t_statistic: float                          # t-statistic
    cohens_d: float                             # Cohen's d effect size
    ci_lower: float                             # Bootstrap CI lower (e.g., 2.5%)
    ci_mean: float                              # Bootstrap CI mean
    ci_upper: float                             # Bootstrap CI upper (e.g., 97.5%)
    mean_diff: float                            # Mean difference (challenger - champion)
    recommendation: Literal["champion_wins", "challenger_wins", "no_significant_difference"]

@dataclass
class ModelMetrics:
    model_id: str
    total_trades: int
    mean_pnl: float                             # Mean per-trade PnL
    std_pnl: float                              # Std dev of per-trade PnL
    sharpe: float                               # Sharpe ratio (annualized if daily data)
    max_drawdown: float                         # Max drawdown %
    win_rate: float                             # % of profitable trades
    realized_edge: float                        # Mean edge %
    total_return: float                         # Total cumulative return

@dataclass
class ABTestConfig:
    champion_model_id: str
    challenger_model_id: str
    backtest_start: str                         # ISO 8601
    backtest_end: str                           # ISO 8601
    data_source: str                            # e.g., "parquet", "csv"
    metric: str                                 # Primary metric for comparison: "pnl", "sharpe", "edge"
    confidence_level: float = 0.95              # For bootstrap CI
    min_trades: int = 30                        # Minimum trades to run test

@dataclass
class ABTestResult:
    test_id: str                                # uuid4
    created_at: str                             # ISO 8601
    config: ABTestConfig
    champion_metrics: ModelMetrics
    challenger_metrics: ModelMetrics
    stat_test_result: StatTestResult
    notes: str = ""
```

### 4.3 Statistical functions (ab_stats.py)

| Function | Description |
|----------|-------------|
| `paired_ttest(x, y)` | Perform paired t-test on two arrays; return (t_stat, p_value) |
| `bootstrap_ci(x, y, n_bootstrap=10000, ci=0.95)` | Compute bootstrap CI for mean(y - x); return (lower, mean, upper) |
| `cohens_d(x, y)` | Compute Cohen's d effect size; classify: "negligible" / "small" / "medium" / "large" |
| `compute_stat_test(champion_trades, challenger_trades, config)` | Orchestrate all three tests; return `StatTestResult` |

### 4.4 ABTestRegistry methods (ab_registry.py)

| Method | Description |
|--------|-------------|
| `__init__(registry_dir)` | Initialize registry; create `ab_tests/` dir if missing |
| `save(result)` | Write `ABTestResult` to `ab_tests/{test_id}.json` |
| `load(test_id)` | Load `ABTestResult` from file; return `ABTestResult` or raise KeyError |
| `scan()` | Return all test_ids in registry (sorted by created_at desc) |
| `list()` | Load and return all `ABTestResult` objects |
| `get(test_id)` | Return `ABTestResult` for given test_id |
| `delete(test_id)` | Remove test file; raise KeyError if missing |

### 4.5 A/B Test Orchestrator

```python
def run_ab_test(
    config: ABTestConfig,
    data_loader,           # Function to load backtest data
    registry: ABTestRegistry,
) -> ABTestResult
```

**Steps:**
1. Load champion and challenger model artifacts (ONNX).
2. Load backtest data (identical for both models).
3. Run backtest for champion model; extract per-trade/period metrics.
4. Run backtest for challenger model; extract per-trade/period metrics.
5. Align per-trade results (ensure same trades analyzed).
6. Compute `StatTestResult` via `compute_stat_test()`.
7. Create and persist `ABTestResult` via `registry.save()`.
8. Return `ABTestResult`.

### 4.6 StrategyRegistry integration

```python
class StrategyRegistry:
    ...
    def set_ab_role(self, strategy_id: str, model_id: str, role: Literal["champion", "challenger"]):
        """Associate a model with a role in this strategy."""

    def list_by_role(self, role: Literal["champion", "challenger"]) -> list[dict]:
        """Return all strategies where this model holds the given role."""
```

---

## 5. Bundle type and artifact schema updates

### 5.1 BundleType enum

Add to `export/artifact_schema.py`:
```python
class BundleType(Enum):
    ...
    AB_TEST = "ab_test"
```

### 5.2 REQUIRED_FILES validation

```python
REQUIRED_FILES = {
    ...
    BundleType.AB_TEST: ["ab_test_result.json", "champion_metrics.json", "challenger_metrics.json", "stat_test_result.json"],
}
```

---

## 6. API contract

### POST /api/ab-tests

Create and run a new A/B test.

**Request body:**
```json
{
  "champion_model_id": "model-20260228-v1.0",
  "challenger_model_id": "model-20260302-exp2",
  "backtest_start": "2026-01-01",
  "backtest_end": "2026-02-28",
  "data_source": "parquet",
  "metric": "pnl",
  "notes": "Challenger uses new indicator set"
}
```

**Response:** `201` with `ABTestResult`:
```json
{
  "test_id": "test-20260303-001",
  "created_at": "2026-03-03T10:00:00Z",
  "champion_metrics": {...},
  "challenger_metrics": {...},
  "stat_test_result": {
    "p_value": 0.031,
    "t_statistic": 2.15,
    "cohens_d": 0.52,
    "ci_lower": 0.8,
    "ci_mean": 1.2,
    "ci_upper": 1.6,
    "mean_diff": 1.2,
    "recommendation": "challenger_wins"
  },
  "notes": "..."
}
```

**Error codes:**
- `400` — invalid config (missing fields, bad date range, metric not recognized).
- `404` — champion or challenger model not found in artifact registry.
- `422` — insufficient trades in backtest window.

### GET /api/ab-tests

List all A/B tests.

**Query params:** `champion_model_id`, `challenger_model_id`, `limit`, `offset`.

**Response:** `200` with list of `ABTestResult` objects (summary view).

### GET /api/ab-tests/{test_id}

Get a single A/B test by ID.

**Response:** `200` with full `ABTestResult`.

**Error codes:**
- `404` — test not found.

### DELETE /api/ab-tests/{test_id}

Delete an A/B test record.

**Response:** `204` No Content.

**Error codes:**
- `404` — test not found.

---

## 7. Cross-repo work items

- `[repo: crank-control]` A/B test results view — display list of all tests with champion/challenger model IDs, recommendation, and statistical metrics.
- `[repo: crank-control]` Test result detail page — show full `ABTestResult` including bootstrap CIs, effect size, and recommendation reasoning.
- `[repo: crank-control]` Deploy champion workflow — promote challenger to champion after positive A/B test; update strategy registry role.
- `[repo: crank]` Model routing logic — query strategy registry roles (champion/challenger) to determine which model to use for live trading.

Linked PRD (Crank-control): `crank-control/docs/prd/PRD-P0-PHASE-4-ab-testing-ui-260303.md` — A/B test creation, history, and detail UI. **Complete.**

---

## 8. Acceptance criteria

| # | Criterion | Pass condition |
|---|-----------|----------------|
| AC-1 | paired_ttest computes correctly | Known t-dist example produces correct t-stat and p-value |
| AC-2 | bootstrap_ci bounds contain mean | Bootstrap CI includes sample mean; symmetric when no bias |
| AC-3 | cohens_d classification is correct | Effect size 0.0–0.2 → negligible; 0.2–0.5 → small; 0.5–0.8 → medium; ≥0.8 → large |
| AC-4 | compute_stat_test orchestrates all three | Returns `StatTestResult` with all fields populated from t-test, bootstrap, and Cohen's d |
| AC-5 | ABTestRegistry saves to JSON correctly | `registry.save(result)` creates `ab_tests/{test_id}.json` with valid JSON |
| AC-6 | Registry CRUD round-trip | save → load returns identical object; scan/list return all tests; delete removes file |
| AC-7 | run_ab_test orchestrates full pipeline | Load both models, run backtests, align trades, compute stats, save result, return result |
| AC-8 | A/B test recommendation logic | "challenger_wins" when p < 0.05 and Cohen's d > 0; "champion_wins" when opposite; "no_significant_difference" when p ≥ 0.05 |
| AC-9 | API POST creates test correctly | Test runs, result saved, returned with 201 and correct test_id |
| AC-10 | API GET retrieves test by ID | 200 with full result; 404 when missing |
| AC-11 | API DELETE removes test | 204 on success; file deleted; subsequent GET returns 404 |
| AC-12 | StrategyRegistry role tracking | set_ab_role persists model role; list_by_role returns only strategies with that role |
| AC-13 | BundleType.AB_TEST and REQUIRED_FILES | AB_TEST bundle validates against 4 required JSON files |
| AC-14 | All 59 tests pass, 0 regressions | Test suite green; existing tests unaffected |

---

## 9. Risks and open questions

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Statistical power insufficient for small effect sizes | Medium | Document minimum N trades for reliable inference (e.g., N ≥ 100 recommended) |
| Model loading or backtest errors mid-test | Low | Wrap orchestrator in try-except; return error detail in response; log full traceback |
| Identical trade stream not guaranteed across model runs | Medium | Add trade alignment validation: verify same entry/exit timestamps; log mismatch count |
| Bootstrap slow for large trade counts (N > 10k) | Low | Use n_bootstrap=5000 by default; allow override in config; consider parallel sampling |
| Registry JSON files get out of sync with memory | Low | No in-memory cache; always read from disk on GET |

**Open questions:**
- Should A/B test results be immutable once created (no updates), or allow test re-runs with same test_id?
- Should test expiry or archival be automatic (e.g., delete after 90 days), or explicit deletion only?
- Should statistical test be configurable (e.g., Mann-Whitney U as alternative to paired t-test) or fixed to paired t-test?

---

## 10. Milestones

| Milestone | Description | Status |
|-----------|-------------|--------|
| PRDM1 | Statistical Engine + A/B Orchestrator: `paired_ttest`, `bootstrap_ci`, `cohens_d`, `ABTestConfig`/`ModelMetrics`/`ABTestResult` dataclasses, `run_ab_test()`, `ABTestRegistry` CRUD | Complete |
| PRDM2 | API + Strategy Roles: POST/GET/DELETE endpoints, `StrategyRegistry.set_ab_role()` / `list_by_role()`, BundleType.AB_TEST validation, discovery export | Complete |
