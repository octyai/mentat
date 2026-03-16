# PRDM1 — Leader Reputation & Decay Model

**Parent PRD:** M-PRD-123
**Milestone:** M1 — EWMA Reputation Engine, Persistence & API
**Status:** Complete

---

## Milestone Goal

Build the exponentially-weighted reputation model with regime-conditional decay rates, SQLite persistence, API endpoints, and integration with the portfolio optimizer and monitor pipeline.

---

## Tasks

- [ ] **Task:** Create `src/mentat/polymarket/reputation.py` with `LeaderReputation`, `ReputationConfig` dataclasses
  - Files: `src/mentat/polymarket/reputation.py`
  - Tests: `tests/test_reputation.py::test_dataclass_defaults`
  - Pass/Fail:

- [ ] **Task:** Implement `ReputationEngine` class with `update(leader_address, quality_score, regime, attribution_alpha, execution_win_rate) -> LeaderReputation` — EWMA update with regime-conditional alpha
  - Files: `src/mentat/polymarket/reputation.py`
  - Tests: `tests/test_reputation.py::test_ewma_update_sequence`
  - Pass/Fail:

- [ ] **Task:** Implement regime-conditional decay: `_get_decay_rate(regime: str | None) -> float` returning alpha_calm/alpha_transition/alpha_crisis
  - Files: `src/mentat/polymarket/reputation.py`
  - Tests: `tests/test_reputation.py::test_regime_decay_rates`
  - Pass/Fail:

- [ ] **Task:** Implement trend computation: `_compute_trend(history: list[float]) -> tuple[str, float]` — OLS slope over last N observations, classify as rising/stable/declining
  - Files: `src/mentat/polymarket/reputation.py`
  - Tests: `tests/test_reputation.py::test_trend_rising`, `test_trend_declining`, `test_trend_stable`
  - Pass/Fail:

- [ ] **Task:** Implement observation blending: when attribution data available, blend quality_score + alpha_score + execution_score per configured weights
  - Files: `src/mentat/polymarket/reputation.py`
  - Tests: `tests/test_reputation.py::test_observation_with_attribution`, `test_observation_without_attribution`
  - Pass/Fail:

- [ ] **Task:** Create `ReputationDB` class with `leader_reputation` and `reputation_history` tables in SQLite
  - Files: `src/mentat/polymarket/reputation_db.py`
  - Tests: `tests/test_reputation.py::test_db_persistence`
  - Pass/Fail:

- [ ] **Task:** Add `save()`, `load()`, `get_history()`, `list_all()` methods to ReputationDB
  - Files: `src/mentat/polymarket/reputation_db.py`
  - Tests: `tests/test_reputation.py::test_db_crud`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/polymarket/leaders/{address}/reputation` endpoint returning `LeaderReputation` JSON
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_reputation_api.py::test_get_leader_reputation`
  - Pass/Fail:

- [ ] **Task:** Add `GET /api/polymarket/leaders/reputation` endpoint returning all leaders sorted by reputation_score
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_reputation_api.py::test_list_reputations`
  - Pass/Fail:

- [ ] **Task:** Add `POST /api/polymarket/leaders/{address}/reputation/update` endpoint that forces reputation recomputation
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_reputation_api.py::test_force_update`
  - Pass/Fail:

- [ ] **Task:** Wire reputation update into `POST /api/polymarket/analyze` — after quality score is computed, call `reputation_engine.update()` as side effect
  - Files: `src/mentat/api/app.py`
  - Tests: `tests/test_reputation_api.py::test_analyze_updates_reputation`
  - Pass/Fail:

- [ ] **Task:** Update `optimize_portfolio()` in `portfolio.py` to use `reputation_score` when `n_observations >= min_observations`, falling back to `quality_score`
  - Files: `src/mentat/polymarket/portfolio.py`
  - Tests: `tests/test_portfolio.py::test_portfolio_uses_reputation`
  - Pass/Fail:

- [ ] **Task:** Add Prometheus gauge `leader_reputation_score` labeled by leader_address
  - Files: `src/mentat/api/prometheus.py`, `src/mentat/polymarket/reputation.py`
  - Tests: `tests/test_reputation.py::test_prometheus_gauge`
  - Pass/Fail:

- [ ] **Task:** Document reputation endpoints in `docs/API_CONTRACT.md`
  - Files: `docs/API_CONTRACT.md`
  - Tests: N/A (documentation)
  - Pass/Fail:

---

## Definition of Done

- All 14 tasks checked
- EWMA produces correct scores for 10+ observation sequences with varying regimes
- Trend classification matches expected values for rising/stable/declining test series
- Portfolio optimizer correctly prefers reputation_score over quality_score
- 3 API endpoints return correct JSON
- Reputation persisted to SQLite and survives restart
- Tests passing: `pytest tests/test_reputation.py tests/test_reputation_api.py`
