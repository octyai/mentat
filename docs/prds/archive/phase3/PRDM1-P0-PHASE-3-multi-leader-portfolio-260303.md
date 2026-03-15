# PRDM1 — Multi-Leader Portfolio: Foundation

**PRD:** `PRD-P0-PHASE-3-multi-leader-portfolio-260303.md`
**Doc ID:** M-PRD-030 / M1
**Priority:** P0
**Phase scope:** Phase 3a
**Status:** In Progress
**Last updated:** 2026-03-03

> PRDM1 covers the **foundational layer** of the portfolio module: scipy dependency registration, `PortfolioConstraints` and `PortfolioAllocation` dataclasses, edge-timeseries correlation matrix, Ledoit-Wolf shrinkage covariance, and leader filtering logic. No optimizer or API in this milestone.

---

## Tasks

- [ ] T1: Add `scipy>=1.11` to `pyproject.toml` and `requirements.txt`; verify no version conflict with existing deps
- [ ] T2: `src/mentat/polymarket/portfolio.py` — `PortfolioConstraints` dataclass with all fields and defaults; `PortfolioAllocation` dataclass with `included` and `exclusion_reason` fields
- [ ] T3: `compute_leader_correlation_matrix(edge_timeseries)` — align series on shared timestamps, compute Pearson correlation matrix, return as `pd.DataFrame` with leader addresses as index/columns
- [ ] T4: `shrinkage_covariance(edge_timeseries)` — Ledoit-Wolf shrinkage via `sklearn.covariance.LedoitWolf` or `scipy`; return `np.ndarray` positive semi-definite covariance matrix aligned to leader order
- [ ] T5: `_filter_leaders(leaders, constraints)` — apply quality score gate, history length check, strategy-family cap, pairwise correlation elimination (greedy: highest quality retained when pair exceeds `max_pairwise_correlation`); return `(included, excluded)` with `exclusion_reason` set on all excluded entries

---

## Tests (12 tests in `tests/test_portfolio.py`)

- [ ] test_portfolio_constraints_defaults — PortfolioConstraints instantiates with correct defaults
- [ ] test_portfolio_allocation_fields — PortfolioAllocation holds all required fields
- [ ] test_correlation_matrix_shape — output DataFrame has NxN shape matching number of leaders
- [ ] test_correlation_matrix_diagonal_ones — diagonal entries are 1.0
- [ ] test_correlation_matrix_handles_nan — leaders with no shared timestamps produce NaN, not crash
- [ ] test_shrinkage_covariance_psd — all eigenvalues >= -1e-9
- [ ] test_shrinkage_covariance_shape — output shape is (N, N)
- [ ] test_filter_leaders_quality_gate — leader with quality score below threshold is excluded with reason "quality_below_threshold"
- [ ] test_filter_leaders_history_gate — leader with fewer than min_history_days excluded with reason "insufficient_history"
- [ ] test_filter_leaders_family_cap — 4th leader in same family excluded with reason "family_cap_exceeded"
- [ ] test_filter_leaders_correlation_gate — highly correlated pair: lower-quality leader excluded with reason "correlation_too_high"
- [ ] test_filter_leaders_all_pass — leaders meeting all criteria are all included with exclusion_reason None

---

## Definition of Done

- [ ] dataset contract changes: N/A (reads existing Phase 2 edge_summary outputs, no new Parquet schema)
- [ ] feature contract changes: N/A (no new feature engineering in this milestone)
- [ ] export + ingestion validation: N/A (bundle writer not yet invoked in PRDM1)
- [ ] parity test pass/fail: all 12 new tests pass; full existing test suite runs with 0 regressions

---

## Artifacts produced

| File | Description |
|------|-------------|
| `src/mentat/polymarket/portfolio.py` | Module with dataclasses, correlation matrix, shrinkage covariance, leader filtering |
| `tests/test_portfolio.py` | 12 tests covering PRDM1 scope |
| `pyproject.toml` | scipy dependency added |
| `requirements.txt` | scipy dependency added |
