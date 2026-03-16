# PRDM1 — Additional Venue Adapters

**Parent PRD:** M-PRD-124
**Milestone:** M1 — Manifold Adapter, Metaculus Adapter & Scaffolding
**Status:** Complete

---

## Milestone Goal

Implement Manifold Markets and Metaculus venue adapters, add capability flags to the VenueAdapter ABC, register all 4 venues, and document the adapter implementation guide.

---

## Tasks

### Manifold Markets Adapter

- [x] **Task:** Create `src/mentat/venues/manifold_client.py` — HTTP client with `get_bets(user_id)`, `get_market(market_id)`, `get_markets(query)` methods, configurable rate limiting
  - Files: `src/mentat/venues/manifold_client.py`
  - Tests: `tests/test_manifold_adapter.py::TestManifoldClient`
  - Pass/Fail: PASS

- [x] **Task:** Create `src/mentat/venues/manifold.py` — `ManifoldAdapter(VenueAdapter)` with `venue_name = "manifold"`
  - Files: `src/mentat/venues/manifold.py`
  - Tests: `tests/test_manifold_adapter.py::TestManifoldAdapter::test_venue_name`
  - Pass/Fail: PASS

- [x] **Task:** Implement `ManifoldAdapter.normalize_trades()` — map `createdTime`, `outcome`, `probAfter`, `amount`, `contractId` to `NormalizedTrade`
  - Files: `src/mentat/venues/manifold.py`
  - Tests: `tests/test_manifold_adapter.py::TestManifoldAdapter::test_normalize_*`
  - Pass/Fail: PASS

- [x] **Task:** Implement `ManifoldAdapter.get_fee_schedule()` — configurable fee schedule (default 0% for play money)
  - Files: `src/mentat/venues/manifold.py`
  - Tests: `tests/test_manifold_adapter.py::TestManifoldAdapter::test_fee_schedule`
  - Pass/Fail: PASS

- [x] **Task:** Implement `ManifoldAdapter.get_market_info()` — return market metadata dict with `market_id`, `venue`, `fee_rate`
  - Files: `src/mentat/venues/manifold.py`
  - Tests: `tests/test_manifold_adapter.py::TestManifoldAdapter::test_market_info`
  - Pass/Fail: PASS

- [x] **Task:** Verify `build_venue_bundle()` produces valid bundle with Manifold test data
  - Files: `src/mentat/venues/bundle.py`
  - Tests: `tests/test_manifold_adapter.py::TestManifoldVenueBundle::test_venue_bundle_integration`
  - Pass/Fail: PASS

### Metaculus Adapter

- [x] **Task:** Create `src/mentat/venues/metaculus_client.py` — HTTP client with `get_question(question_id)`, `get_predictions(question_id)` methods
  - Files: `src/mentat/venues/metaculus_client.py`
  - Tests: `tests/test_metaculus_adapter.py::TestMetaculusClient`
  - Pass/Fail: PASS

- [x] **Task:** Create `src/mentat/venues/metaculus.py` — `MetaculusAdapter(VenueAdapter)` with `venue_name = "metaculus"`
  - Files: `src/mentat/venues/metaculus.py`
  - Tests: `tests/test_metaculus_adapter.py::TestMetaculusAdapter::test_venue_name`
  - Pass/Fail: PASS

- [x] **Task:** Implement `MetaculusAdapter.normalize_trades()` — map prediction updates to `NormalizedTrade` (direction relative to community median)
  - Files: `src/mentat/venues/metaculus.py`
  - Tests: `tests/test_metaculus_adapter.py::TestMetaculusAdapter::test_normalize_*`
  - Pass/Fail: PASS

- [x] **Task:** Implement `MetaculusAdapter.get_fee_schedule()` — returns zero-fee schedule
  - Files: `src/mentat/venues/metaculus.py`
  - Tests: `tests/test_metaculus_adapter.py::TestMetaculusAdapter::test_fee_schedule_zero`
  - Pass/Fail: PASS

- [x] **Task:** Implement `MetaculusAdapter.get_market_info()` — return question metadata with `market_id`, `venue`, `fee_rate`
  - Files: `src/mentat/venues/metaculus.py`
  - Tests: `tests/test_metaculus_adapter.py::TestMetaculusAdapter::test_market_info`
  - Pass/Fail: PASS

### Scaffolding & Integration

- [x] **Task:** Add `capabilities` property to `VenueAdapter` ABC with default `{"trades"}`
  - Files: `src/mentat/venues/base.py`
  - Tests: `tests/test_venue_adapters.py::TestDefaultCapabilities::test_default_capabilities`
  - Pass/Fail: PASS

- [x] **Task:** Override `capabilities` in all 4 adapters: Polymarket `{"trades", "leader_profiles", "order_book", "api_live"}`, Kalshi `{"trades", "leader_profiles", "api_live"}`, Manifold `{"trades", "leader_profiles", "api_live"}`, Metaculus `{"predictions", "api_live"}`
  - Files: `src/mentat/venues/polymarket.py`, `src/mentat/venues/kalshi.py`, `src/mentat/venues/manifold.py`, `src/mentat/venues/metaculus.py`
  - Tests: `tests/test_venue_adapters.py::TestCapabilitiesPerVenue`
  - Pass/Fail: PASS

- [x] **Task:** Update `_register_builtins()` to register manifold and metaculus adapters
  - Files: `src/mentat/venues/registry.py`
  - Tests: `tests/test_venue_adapters.py::TestVenueRegistry::test_registry_all_four_venues`
  - Pass/Fail: PASS

- [x] **Task:** Update `list_venues()` response to include `capabilities` field
  - Files: `src/mentat/venues/base.py` (to_dict), `src/mentat/venues/registry.py`
  - Tests: `tests/test_venue_adapters.py::TestVenueRegistry::test_list_venues_includes_capabilities`
  - Pass/Fail: PASS

- [ ] **Task:** Create `src/mentat/venues/README.md` — adapter implementation guide with checklist
  - Files: `src/mentat/venues/README.md`
  - Tests: N/A (documentation)
  - Pass/Fail:

---

## Definition of Done

- 15/16 implementation tasks checked, 1 documentation task remaining
- 4 venues registered in `VENUE_REGISTRY`
- `get_adapter("manifold")` and `get_adapter("metaculus")` return working instances
- `build_venue_bundle()` succeeds for Manifold test data
- `capabilities` property correctly differentiates trading venues from signal sources
- Tests passing: 178/178 across all Phase 14 test files
