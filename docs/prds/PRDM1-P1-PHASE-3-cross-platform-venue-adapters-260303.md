# PRDM1: Adapter Interface + Polymarket Refactor (M-PRD-033)

**Milestone goal:** Define the venue adapter abstraction, implement PolymarketAdapter, and create the venue registry.

## Tasks

- [x] **T1:** `VenueAdapter` ABC. Files: `src/mentat/venues/base.py` (new). Tests: via adapter tests. Pass.
- [x] **T2:** `FeeSchedule` dataclass, extended `VenueConfig`. Files: `src/mentat/venues/types.py` (new). Tests: 3. Pass.
- [x] **T3:** `PolymarketAdapter` implementation. Files: `src/mentat/venues/polymarket.py` (new). Tests: 5. Pass.
- [x] **T4:** `normalize_trades()` delegation. Files: `src/mentat/venues/base.py`. Tests: via T3. Pass.
- [x] **T5:** Backward compat: `build_polymarket_bundle()` emits venue_metadata.json. Files: `src/mentat/polymarket/bundle.py`. Tests: via existing. Pass.
- [x] **T6:** Venue registry (`VENUE_REGISTRY`, `get_adapter()`, `list_venues()`). Files: `src/mentat/venues/registry.py` (new). Tests: 4. Pass.

## Definition of Done

All 6 tasks complete, 12 tests passing in `tests/test_venue_adapters.py`, no regressions.
