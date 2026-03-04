# PRD (P0) — Multi-Leader Portfolio Selection & Allocation (Mentat)

**Doc ID:** M-PRD-030
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Owner:** Mentat
**Component:** `mentat` (polymarket / portfolio optimization)
**Feeds:** Phase 2 leader analysis outputs (edge_summary, LeaderQualityScore, leader_classification), Crank copy-trade executor
**Last updated:** 2026-03-03

---

## 1. Problem statement

Phase 2 delivers complete per-leader analysis: fair-value edge estimation, strategy family classification (A–D), temporal-arb scoring, and leader quality scores. However, each leader is evaluated in isolation. There is no mechanism to:

1. **Select a diversified subset** of leaders from the analyzed pool based on correlation, quality, and strategy-family balance.
2. **Allocate capital** across selected leaders in a principled, risk-aware way.
3. **Detect when the portfolio needs rebalancing** as new analysis arrives or leader quality changes.

Without portfolio-level allocation, Crank's copy-trade executor must either copy all leaders equally (ignoring correlation and quality) or rely on manual operator judgment. This leaves significant risk-adjusted return on the table and creates operational fragility when one leader's edge erodes.

---

## 2. Goals

### 2.1 Phase 3a goals (this PRD)

1. **[P0]** Correlation matrix across analyzed leaders using per-leader edge timeseries (not just asset overlap).
2. **[P0]** Ledoit-Wolf shrinkage covariance to produce a stable estimate when leader count is small or history is short.
3. **[P0]** Leader filtering: minimum quality score threshold, minimum data history requirement, strategy-family coverage check.
4. **[P0]** Mean-variance portfolio optimizer (SLSQP) subject to:
   - Max per-leader weight constraint
   - Max pairwise correlation constraint (diversification)
   - Min quality score gate
   - Strategy family balance (no more than K leaders from the same family)
   - Total allocation budget sums to 1.0
5. **[P0]** Equal-weight fallback when fewer than 5 leaders pass filtering or history is shorter than 30 days.
6. **[P0]** Rebalance detection: emit a rebalance signal when new analysis arrives or a leader's quality score drops by more than the configured threshold.
7. **[P0]** `PORTFOLIO_ALLOCATION` bundle type — extends artifact schema, written via BundleWriter.
8. **[P0]** API endpoints: `POST /api/polymarket/portfolio/optimize`, `GET /api/polymarket/portfolio/current`.

### 2.2 Non-goals

- Automated capital deployment (humans approve allocation changes before Crank acts).
- Real-time streaming rebalancing (batch/request-response is sufficient).
- Multi-venue portfolio allocation (Phase 3b, pending Kalshi venue adapter).
- Multi-model ensemble strategies within a single leader slot.
- On-chain or external identity verification of leaders.

---

## 3. Data requirements

### 3.1 Inputs (from Phase 2 outputs)

- `edge_summary` per leader (from `edge.py`) — per-trade and aggregate edge timeseries.
- `LeaderQualityScore` per leader (from `leader_quality.py`) — composite 0–100 score.
- `ClassificationResult` per leader (from `classifier.py`) — strategy family (A/B/C/D) and confidence.
- Leader addresses and analysis timestamps.

### 3.2 Constraints (from operator configuration)

- `max_weight`: maximum fraction allocated to any single leader (default 0.4).
- `min_quality_score`: minimum acceptable leader quality score (default 50).
- `max_pairwise_correlation`: maximum allowed edge-timeseries correlation between any pair (default 0.7).
- `min_history_days`: minimum edge history required for a leader to be included (default 30).
- `max_per_family`: maximum leaders from any single strategy family (default 3).
- `rebalance_quality_drop_threshold`: quality score delta that triggers a rebalance signal (default 15).

---

## 4. Module design

### 4.1 Location

`src/mentat/polymarket/portfolio.py`

### 4.2 Dataclasses

```python
@dataclass
class PortfolioConstraints:
    max_weight: float = 0.40
    min_quality_score: float = 50.0
    max_pairwise_correlation: float = 0.70
    min_history_days: int = 30
    max_per_family: int = 3
    rebalance_quality_drop_threshold: float = 15.0

@dataclass
class PortfolioAllocation:
    leader_address: str
    weight: float
    quality_score: float
    strategy_family: str
    edge_mean: float
    edge_std: float
    included: bool
    exclusion_reason: str | None  # None if included
```

### 4.3 Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `compute_leader_correlation_matrix` | `(edge_timeseries: dict[str, pd.Series]) -> pd.DataFrame` | Pearson correlation of edge timeseries across leaders. Aligns on shared timestamps, fills missing with NaN. |
| `shrinkage_covariance` | `(edge_timeseries: dict[str, pd.Series]) -> np.ndarray` | Ledoit-Wolf shrinkage estimator. Returns covariance matrix aligned to leader order. |
| `_filter_leaders` | `(leaders: list[LeaderAnalysis], constraints: PortfolioConstraints) -> tuple[list, list]` | Separates leaders into included/excluded with reason strings. Checks: quality, history, family limits, pairwise correlation. |
| `optimize_portfolio` | `(leaders: list[LeaderAnalysis], constraints: PortfolioConstraints) -> list[PortfolioAllocation]` | Runs SLSQP optimizer. Falls back to equal-weight when N < 5 or history < min_history_days. |
| `check_rebalance` | `(current: list[PortfolioAllocation], updated_quality: dict[str, float], constraints: PortfolioConstraints) -> bool` | Returns True if any leader quality drop exceeds threshold or leader set has changed. |
| `build_portfolio_bundle` | `(allocations: list[PortfolioAllocation], constraints: PortfolioConstraints, correlation_matrix: pd.DataFrame, writer: BundleWriter) -> str` | Writes portfolio_allocation.json, correlation_matrix.json, constraints.json to bundle. Returns bundle path. |

### 4.4 Optimizer objective

```
Maximize:  Σ_i w_i * mean_edge_i
Subject to:
  Σ_i w_i = 1
  0 ≤ w_i ≤ max_weight
  w_i = 0  for excluded leaders
  pairwise correlation constraint (via penalty or sequential elimination)
  max_per_family constraint (via pre-filtering)
```

Solver: `scipy.optimize.minimize` with `method="SLSQP"`.

---

## 5. Bundle type: `PORTFOLIO_ALLOCATION`

Extends the artifact schema defined in `PRD-P0-PHASE-2-artifact-registry-and-report-bundles-260228.md`.

| Artifact file | Required | Description |
|---------------|----------|-------------|
| `portfolio_allocation.json` | Yes | List of `PortfolioAllocation` objects (all leaders, included and excluded) |
| `correlation_matrix.json` | Yes | Leader-vs-leader edge correlation matrix |
| `constraints.json` | Yes | `PortfolioConstraints` used for this run |
| `optimization_meta.json` | Yes | Solver used, fallback flag, objective value, timestamp |
| `short_doc.json` | Yes | Human-readable summary, rebalance_needed flag |

---

## 6. API contract

### POST /api/polymarket/portfolio/optimize

Triggers portfolio optimization over all leaders that have a completed Phase 2 analysis bundle.

**Request body:**
```json
{
  "max_weight": 0.40,
  "min_quality_score": 50.0,
  "max_pairwise_correlation": 0.70,
  "min_history_days": 30,
  "max_per_family": 3
}
```

**Response:**
```json
{
  "bundle_id": "portfolio-20260303-abc123",
  "allocations": [...],
  "rebalance_needed": false,
  "fallback_equal_weight": false,
  "objective_value": 0.0423
}
```

**Error codes:**
- `422` — fewer than 2 leaders have completed analysis (cannot form a portfolio).
- `400` — constraint validation error (e.g., `max_weight < 1/N` where N is available leaders).

### GET /api/polymarket/portfolio/current

Returns the most recently computed portfolio allocation bundle.

**Response:**
```json
{
  "bundle_id": "portfolio-20260303-abc123",
  "computed_at": "2026-03-03T10:00:00Z",
  "allocations": [...],
  "rebalance_needed": false
}
```

**Error codes:**
- `404` — no portfolio has been computed yet.

---

## 7. Cross-repo work items

- `[repo: crank-control]` Portfolio allocation card on copy leaders page — pie chart of allocation weights, list of included/excluded leaders with reasons, rebalance button.
- `[repo: crank-control]` Rebalance signal indicator — poll `GET /api/polymarket/portfolio/current` and surface `rebalance_needed` flag in UI.
- `[repo: crank]` Consume `portfolio_allocation.json` weights in copy-trade executor sizing logic to scale position size per leader by their allocated weight fraction.

Linked PRD (Crank-control): `crank-control/docs/prd/PRD-P0-PHASE-3-portfolio-allocation-ui-260303.md` — portfolio allocation pie chart and rebalance UI. **Complete.**
Linked PRD (Crank): `crank/docs/prds/PRD-P0-PHASE-3-portfolio-weight-consumption-260303.md` — consume allocation weights in copy-trade executor. **Pending.**

---

## 8. Acceptance criteria

| # | Criterion | Pass condition |
|---|-----------|----------------|
| AC-1 | Correlation matrix computed correctly | Pearson correlations match numpy reference on synthetic data; NaN leaders handled without crash |
| AC-2 | Shrinkage covariance is positive semi-definite | `np.linalg.eigvalsh(cov) >= -1e-9` for all eigenvalues |
| AC-3 | Optimizer respects max_weight | No allocation exceeds `PortfolioConstraints.max_weight` |
| AC-4 | Optimizer weights sum to 1.0 | `abs(sum(weights) - 1.0) < 1e-6` |
| AC-5 | Excluded leaders have weight 0 | Leaders failing quality/history/correlation filter have `weight == 0` and non-null `exclusion_reason` |
| AC-6 | Equal-weight fallback fires correctly | When N < 5 or history short, `fallback_equal_weight == True` and weights are 1/N for included leaders |
| AC-7 | Rebalance detection triggers | `check_rebalance` returns True when a leader drops by `rebalance_quality_drop_threshold` |
| AC-8 | Bundle validates | `validate_bundle()` passes for `PORTFOLIO_ALLOCATION` type |
| AC-9 | API endpoints respond correctly | `POST /optimize` returns 200 with valid body; `GET /current` returns 404 before first run, 200 after |
| AC-10 | 20 tests pass, 0 regressions | All tests in `tests/test_portfolio.py` green; existing test suite unaffected |

---

## 9. Risks and open questions

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Too few leaders pass filtering (N < 2) | Medium | Equal-weight fallback with clear API error on N < 2 |
| Edge timeseries length mismatch across leaders | Medium | Align on intersection of timestamps; require `min_history_days` |
| SLSQP convergence failure | Low | Catch solver failure, fall back to equal-weight, log warning |
| scipy not in existing dependencies | Low | Add `scipy>=1.11` to `pyproject.toml` and `requirements.txt`; already present for vol-transition |
| Correlation constraint creates infeasible problem | Low | Pre-filter leaders greedily on pairwise correlation before passing to optimizer |

**Open questions:**
- Should the portfolio optimizer also accept a covariance override from the caller (e.g., for stress-test scenarios)?
- Should `rebalance_needed` in `GET /current` be computed dynamically against latest quality scores, or stored statically at optimization time?

---

## 10. Milestones

| Milestone | Description | Status |
|-----------|-------------|--------|
| PRDM1 | Foundation: scipy dep, dataclasses, correlation matrix, shrinkage covariance, leader filtering | In Progress |
| PRDM2 | Optimization & API: optimizer, rebalance check, bundle type + builder, API endpoints, discovery | In Progress |
