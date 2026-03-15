# PRDM2 — Multi-Leader Portfolio: Optimization & API

**PRD:** `PRD-P0-PHASE-3-multi-leader-portfolio-260303.md`
**Doc ID:** M-PRD-030 / M2
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Last updated:** 2026-03-03

> PRDM2 covers the **portfolio optimizer**, **rebalance check**, **`PORTFOLIO_ALLOCATION` bundle type and builder**, **API endpoints**, and **discovery update**. Depends on PRDM1 (dataclasses, correlation matrix, filtering) being complete.

---

## Tasks

- [ ] T1: `optimize_portfolio(leaders, constraints)` — SLSQP mean-variance optimizer using `scipy.optimize.minimize`; objective: maximize sum of `weight * mean_edge`; constraints: weights sum to 1.0, `0 <= w_i <= max_weight`, excluded leaders forced to 0; equal-weight fallback when N_included < 5 or any leader history < `min_history_days`; returns `list[PortfolioAllocation]` with `weight` set
- [ ] T2: `check_rebalance(current, updated_quality, constraints)` — compare current allocation's quality scores to updated scores; return `True` if any included leader quality drop exceeds `rebalance_quality_drop_threshold` or if the set of analyzable leaders has changed (new leader added or existing leader removed)
- [ ] T3: `build_portfolio_bundle(allocations, constraints, correlation_matrix, writer)` — write `portfolio_allocation.json`, `correlation_matrix.json`, `constraints.json`, `optimization_meta.json`, `short_doc.json` via `BundleWriter`; register `BundleType.PORTFOLIO_ALLOCATION` in artifact schema with required artifact list and validator rules
- [ ] T4: `POST /api/polymarket/portfolio/optimize` and `GET /api/polymarket/portfolio/current` endpoints in `src/mentat/api/app.py`; persist last bundle path in memory (or lightweight state file); return 422 when fewer than 2 leaders have completed analysis; return 404 on GET when no portfolio computed yet
- [ ] T5: Discovery update — add `PORTFOLIO_ALLOCATION` to `GET /api/bundle-types` response; add portfolio endpoints to `GET /api/discovery` if discovery endpoint exists

---

## Tests (8 tests in `tests/test_portfolio.py`, extending PRDM1 file)

- [ ] test_optimize_portfolio_weights_sum_to_one — `abs(sum(w) - 1.0) < 1e-6`
- [ ] test_optimize_portfolio_respects_max_weight — no weight exceeds `constraints.max_weight`
- [ ] test_optimize_portfolio_equal_weight_fallback — fallback flag set to True when N_included < 5
- [ ] test_check_rebalance_triggers_on_quality_drop — returns True when quality drops by threshold
- [ ] test_check_rebalance_no_trigger_below_threshold — returns False when drop is below threshold
- [ ] test_build_portfolio_bundle_validates — `validate_bundle()` passes for `PORTFOLIO_ALLOCATION` type
- [ ] test_api_optimize_endpoint_200 — POST returns 200 with valid allocations when leaders present
- [ ] test_api_current_endpoint_404_before_first_run — GET returns 404 before any optimization run

---

## Definition of Done

- [ ] dataset contract changes: N/A
- [ ] feature contract changes: N/A
- [ ] export + ingestion validation: `validate_bundle()` passes for `PORTFOLIO_ALLOCATION`; `portfolio_allocation.json`, `correlation_matrix.json`, `constraints.json`, `optimization_meta.json`, `short_doc.json` all present in bundle
- [ ] parity test pass/fail: all 20 total tests in `test_portfolio.py` pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/polymarket/portfolio.py` | `optimize_portfolio`, `check_rebalance`, `build_portfolio_bundle` added |
| `src/mentat/export/artifact_schema.py` | `BundleType.PORTFOLIO_ALLOCATION` registered |
| `src/mentat/api/app.py` | Two new portfolio endpoints |
| `tests/test_portfolio.py` | 8 additional tests (20 total) |

---

## Optimizer notes

Fallback trigger conditions (either is sufficient):

1. `len(included_leaders) < 5`
2. Any included leader has fewer than `constraints.min_history_days` of edge history

When fallback fires:
- `fallback_equal_weight = True` in `optimization_meta.json`
- All included leaders receive weight `1.0 / len(included_leaders)`
- `objective_value` field is `null`

SLSQP convergence failure handling:
- Catch `scipy.optimize.OptimizeResult` where `success == False`
- Log warning with solver message
- Fall back to equal-weight
- Set `fallback_equal_weight = True` and `fallback_reason = "solver_failed"` in `optimization_meta.json`
