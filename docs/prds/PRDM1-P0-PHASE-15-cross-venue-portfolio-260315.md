# PRDM1 — Cross-Venue Portfolio Construction

**Parent PRD:** M-PRD-125
**Milestone:** M1 — Multi-Venue Portfolio Optimizer
**Status:** Complete (13 tests passing)

---

## Milestone Goal

Extend `portfolio.py` SLSQP optimizer to accept leaders from any registered venue, normalize edge/quality metrics per venue fee structure, enforce venue-weighted constraints, and expose 2 new API endpoints that return optimized cross-venue allocations with venue breakdown.

---

## Tasks

- [ ] **Task:** Add `venue: str` field to `portfolio_cache` table schema (migration v1 → v2); backfill existing entries with `venue='polymarket'`
  - Files: `src/mentat/execution/db.py`, `src/mentat/migrations/v2_add_venue_field.py`
  - Tests: `tests/test_portfolio_db_migration.py::TestVenueMigration`
  - Pass/Fail:

- [ ] **Task:** Create `CrossVenuePortfolioBuilder` class in `src/mentat/polymarket/portfolio.py` accepting `list[VenueNormalizedLeader]`
  - Files: `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestCrossVenueBuilderInit`
  - Pass/Fail:

- [ ] **Task:** Implement venue fee normalization logic: retrieve fee schedule from `VenueRegistry`, penalize edge/quality scores per venue fee %
  - Files: `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestVenueNormalization`
  - Pass/Fail:

- [ ] **Task:** Implement `venue_weighted_constraints` in SLSQP objective: add penalty term for violating `max_weight_per_venue` limit (e.g., 0.4)
  - Files: `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestVenueConstraints`
  - Pass/Fail:

- [ ] **Task:** Implement cross-venue correlation matrix computation using heuristic correlations (PM-Kalshi: 0.3, PM-Manifold: 0.7, etc.) or historical data if available
  - Files: `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestCorrelationMatrix`
  - Pass/Fail:

- [ ] **Task:** Implement `optimize()` method returning `CrossVenuePortfolioAllocation` with venue breakdown and constraints applied
  - Files: `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestOptimize`
  - Pass/Fail:

- [ ] **Task:** Add `POST /api/portfolio/cross-venue/optimize` endpoint accepting request with venue-tagged leaders and constraints
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_cross_venue_portfolio_api.py::TestOptimizeEndpoint`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/portfolio/cross-venue/current` endpoint returning current allocation with venue breakdown
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_cross_venue_portfolio_api.py::TestCurrentAllocationEndpoint`
  - Pass/Fail:

- [ ] **Task:** Persist `CrossVenuePortfolioAllocation` to new SQLite table `cross_venue_allocations` with full allocation JSON and metadata
  - Files: `src/mentat/execution/db.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestPersistence`
  - Pass/Fail:

- [ ] **Task:** Add Prometheus gauge `mentat_portfolio_weight_by_venue` exported per venue (e.g., polymarket=0.35, kalshi=0.30, ...)
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_cross_venue_portfolio.py::TestPrometheusMetrics`
  - Pass/Fail:

---

## Definition of Done

- 10/10 implementation tasks checked
- Portfolio cache migration runs without data loss; backfill verified
- `CrossVenuePortfolioBuilder` accepts mixed-venue leaders; constraints enforced
- Edge/quality normalized per venue fee; no double-counting
- Cross-venue correlation matrix computed and used in optimization
- 2 API endpoints return correct JSON matching `CrossVenuePortfolioAllocation` contract
- Allocations persisted to SQLite and survive restart
- Venue breakdown metrics exported to Prometheus
- Tests passing: `pytest tests/test_cross_venue_portfolio.py tests/test_cross_venue_portfolio_api.py` — all PASS
