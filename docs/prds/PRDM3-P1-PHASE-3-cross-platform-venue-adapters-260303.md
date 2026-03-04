# PRDM3: Unified Pipeline + API (M-PRD-033)

**Milestone goal:** Create venue-agnostic bundle builder, add VENUE_EDGE bundle type, and expose venue discovery API.

## Tasks

- [x] **T1:** `build_venue_bundle(adapter, ...)` generalizing `build_polymarket_bundle()`. Files: `src/mentat/venues/bundle.py` (new). Tests: 3 in `tests/test_venue_bundle.py`. Pass.
- [x] **T2:** `VENUE_EDGE` bundle type. Files: `src/mentat/export/artifact_schema.py`. Tests: 1. Pass.
- [x] **T3:** `?venue=` query param on existing endpoints. Files: `src/mentat/api/app.py`. Tests: 2 in `tests/test_api.py`. Pass.
- [x] **T4:** `GET /api/venues` discovery endpoint. Files: `src/mentat/api/app.py`. Tests: 2 in `tests/test_api.py`. Pass.
- [x] **T5:** Discovery response updates. Files: `src/mentat/api/app.py`. Tests: via T4. Pass.

## Definition of Done

All 5 tasks complete, 10 tests passing, no regressions.
