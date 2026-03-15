# PRDM2: Kalshi Adapter (M-PRD-033)

**Milestone goal:** Implement Kalshi REST client, adapter, and trade normalization.

## Tasks

- [x] **T1:** `KalshiClient` REST client (auth, base URL, get_trades, get_market). Files: `src/mentat/venues/kalshi_client.py` (new). Tests: 3. Pass.
- [x] **T2:** Pagination + rate limiting. Files: `src/mentat/venues/kalshi_client.py`. Tests: via T1. Pass.
- [x] **T3:** `KalshiAdapter(VenueAdapter)` implementation. Files: `src/mentat/venues/kalshi.py` (new). Tests: 3. Pass.
- [x] **T4:** `normalize_kalshi_trades()`. Files: `src/mentat/venues/kalshi.py`. Tests: 3. Pass.
- [x] **T5:** Register in venue registry. Files: `src/mentat/venues/registry.py`. Tests: 1. Pass.
- [x] **T6:** Env var docs. Files: `docs/API_CONTRACT.md`. Tests: N/A. Pass.

## Definition of Done

All 6 tasks complete, 10 tests passing in `tests/test_kalshi_adapter.py`, no regressions.
