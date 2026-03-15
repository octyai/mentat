# PRD: Cross-Platform Venue Adapters (M-PRD-033)

**Priority:** P1-1 | **Phase:** 3b | **Last updated:** 2026-03-03

---

## Context / Problem

All prediction market analysis is hardcoded for Polymarket. Expanding to Kalshi (and future venues) requires an abstract adapter interface, a refactored pipeline, and a unified API surface.

## Phase scope

Phase 3b only. Implements venue abstraction and Kalshi as second venue.

## Non-goals

- Live order execution on any venue
- Venue-specific fair value models (reuses lognormal for now)
- Portfolio optimization across venues (future)

## Requirements

### P0

1. `VenueAdapter` ABC with normalize_trades(), get_fee_schedule(), get_market_info()
2. `FeeSchedule`, `VenueConfig`, `NormalizedTrade` types
3. `PolymarketAdapter` implementation (refactored from inline code)
4. Venue registry (register, get, list)
5. Backward compat: `build_polymarket_bundle()` unchanged externally

### P1

6. `KalshiClient` REST client (auth, pagination, rate limiting)
7. `KalshiAdapter` with trade normalization (cents → 0-1 probability)
8. `VENUE_EDGE` bundle type
9. `build_venue_bundle()` generalizing `build_polymarket_bundle()`
10. `?venue=` query param and `GET /api/venues` discovery

## Interfaces / Contracts

- `VenueAdapter` ABC in `src/mentat/venues/base.py`
- Venue registry in `src/mentat/venues/registry.py`
- Env vars: `MENTAT_KALSHI_API_KEY`, `MENTAT_KALSHI_BASE_URL`
- `VENUE_EDGE` bundle type added to artifact_schema.py

## Acceptance criteria

- [ ] VenueAdapter ABC has all required methods
- [ ] PolymarketAdapter normalizes trades correctly
- [ ] Venue registry lists polymarket and kalshi
- [ ] KalshiAdapter normalizes cents→probability, yes/no→buy/sell
- [ ] build_polymarket_bundle() still works (backward compat)
- [ ] build_venue_bundle() produces valid bundles
- [ ] VENUE_EDGE in BundleType enum and REQUIRED_FILES
- [ ] GET /api/venues returns registered venues
- [ ] 32 tests pass

## Risks

- Kalshi API changes require client updates (mitigated: client is a thin stub)
- Rate limiting differs across venues (mitigated: configurable per adapter)

## Milestones

| PRDM# | Description | Tasks | Tests |
|--------|-------------|-------|-------|
| PRDM1 | Adapter interface + Polymarket refactor | 6 | 12 |
| PRDM2 | Kalshi adapter | 6 | 10 |
| PRDM3 | Unified pipeline + API | 5 | 10 |
