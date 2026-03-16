# PRD: Cross-Venue Portfolio Construction

**ID:** M-PRD-125
**Priority:** P0
**Phase scope:** Phase 15 — Wave 1 (Track A)
**Status:** Pending
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Mentat's portfolio optimization engine (`src/mentat/polymarket/portfolio.py`) currently uses SLSQP to construct portfolios from Polymarket leaders, with edge/quality metrics cached per leader. Phase 14 delivered multi-venue adapter registration (Polymarket, Kalshi, Manifold, Metaculus), but portfolio construction remains Polymarket-specific. Operators cannot compose portfolios across venues (e.g., allocate capital to top Polymarket leaders + top Kalshi event traders).

This PRD extends the portfolio optimizer to accept leaders from any registered venue, normalizing edge and quality metrics per venue's fee structure and settlement semantics, with configurable venue concentration limits to prevent single-venue risk.

### Existing infrastructure used

- `PortfolioAllocation` (`src/mentat/polymarket/portfolio.py`) — SLSQP optimizer, leader weighting, constraint engine
- `portfolio_cache` (SQLite) — stores `leader_address`, `edge_bps`, `quality_score`, `volatility`, `sharpe` — **will add `venue` field**
- `VenueRegistry` (`src/mentat/venues/registry.py`) — `list_venues()` with capabilities, `get_venue()` with fee schedule
- `LeaderQualityScore` (`src/mentat/polymarket/leader_quality.py`) — quality metrics used in allocation objective
- `CrankStateCache` (`src/mentat/api/dragonfly_subscriber.py`) — live volatility/regime context

---

## Phase Scope

Extend portfolio builder to aggregate leaders across venues with venue-aware normalization and constraints.

### Key changes

| Component | Change |
|-----------|--------|
| **Portfolio cache schema** | Add `venue: str` field; update schema version to 2; ensure backfill migration |
| **CrossVenuePortfolioBuilder** | New class accepting `leaders: list[dict]` with `venue` tag; normalizes edge/quality per fee structure; enforces venue-weighted constraints |
| **Venue-weighted constraints** | New: `max_weight_per_venue` (e.g., 0.4 = 40% portfolio max per venue); prevents concentration |
| **Cross-venue correlation matrix** | Compute correlation between venues' settlement types; e.g., Polymarket binary vs. Kalshi sports event vs. Manifold open-ended (correlation may differ) |
| **API endpoints** | `POST /api/portfolio/cross-venue/optimize` (request venue-tagged leaders, returns allocation); `GET /api/portfolio/cross-venue/current` (live allocation with breakdown by venue) |
| **Prometheus metrics** | `mentat_portfolio_weight_by_venue` gauge, `mentat_portfolio_optimize_duration_ms` histogram |

### Data contracts

```python
@dataclass
class VenueNormalizedLeader:
    """Leader with venue-aware metrics."""
    leader_address: str
    venue: str  # 'polymarket', 'kalshi', 'manifold', 'metaculus'
    edge_bps: float  # normalized by venue fee (e.g., PM 2% fee vs. Kalshi 5%)
    quality_score: float  # 0.0-1.0, normalized per venue's historical distribution
    volatility: float
    sharpe: float
    settlement_type: str  # 'binary', 'sports', 'continuous', 'other'

@dataclass
class CrossVenuePortfolioAllocation:
    """Multi-venue optimal portfolio."""
    timestamp_ms: int
    leaders: list[VenueNormalizedLeader]
    weights: dict[str, float]  # leader_address -> weight
    venue_weights: dict[str, float]  # venue -> total weight allocated
    expected_return: float
    expected_volatility: float
    constraints: dict[str, float]  # 'max_per_venue': 0.4, etc.
    correlation_matrix: list[list[float]]  # cross-venue correlations
    optimization_duration_ms: float
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/portfolio/cross-venue/optimize` | Request body: `{ "leaders": [{ "address": "0x...", "venue": "polymarket", "edge_bps": 25, ... }], "constraints": { "max_per_venue": 0.4, "min_weight": 0.01 } }` → returns `CrossVenuePortfolioAllocation` JSON |
| `GET` | `/api/portfolio/cross-venue/current` | Returns current optimized allocation broken down by venue |

### SQLite schema updates

```sql
-- Alter portfolio_cache to add venue field (with migration)
ALTER TABLE portfolio_cache ADD COLUMN venue TEXT DEFAULT 'polymarket' NOT NULL;
CREATE INDEX IF NOT EXISTS idx_cache_venue ON portfolio_cache(venue);

-- New table: cross_venue_allocations (audit trail)
CREATE TABLE IF NOT EXISTS cross_venue_allocations (
    allocation_id TEXT PRIMARY KEY,
    timestamp_ms INTEGER NOT NULL,
    leaders_json TEXT NOT NULL,  -- serialized list of VenueNormalizedLeader
    weights_json TEXT NOT NULL,  -- serialized dict[str, float]
    venue_weights_json TEXT NOT NULL,
    expected_return REAL NOT NULL,
    expected_volatility REAL NOT NULL,
    constraints_json TEXT NOT NULL,
    optimization_duration_ms REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_xvenue_ts ON cross_venue_allocations(timestamp_ms DESC);
```

### Venue normalization logic

For each venue, retrieve:
1. Fee schedule from `VenueRegistry.get_venue(venue).fee_schedule`
2. Leader edge: `edge_bps_raw * (1.0 - fee_pct_of_position)` — penalize high-fee venues
3. Historical distribution of quality scores from that venue; normalize new leaders against 25th/75th percentile
4. Correlation: Polymarket binary vs. Kalshi sports → lower correlation (0.2-0.4); Manifold vs. Polymarket → higher (0.6-0.8) — bake in heuristics, update via backtesting

### Constraints

```python
default_constraints = {
    "max_per_venue": 0.4,        # no single venue exceeds 40%
    "min_weight": 0.01,           # minimum 1% per leader
    "max_position_size": 0.15,    # no single leader > 15%
    "min_leaders": 3,             # portfolio must have ≥ 3 leaders
    "venue_diversity_target": {
        "polymarket": 0.35,       # aim for 35% in Polymarket
        "kalshi": 0.30,           # aim for 30% in Kalshi
        "manifold": 0.20,         # aim for 20% in Manifold
        "other": 0.15             # aim for 15% in other venues
    }
}
```

---

## Non-goals

- Arbitrage across venues (execution happens per-venue via existing adapters)
- Live rebalancing triggers (covered by Phase 15 Rebalancing Reactor)
- Slippage modeling per venue (covered by Phase 14 Attribution)
- Backtesting multi-venue portfolios (deferred to Phase 16)

---

## Acceptance Criteria

- Portfolio cache includes `venue` field; migration runs without data loss
- `CrossVenuePortfolioBuilder` accepts list of `VenueNormalizedLeader` with mixed venues
- Edge/quality normalized per venue fee schedule; no leader double-penalized
- Venue-weighted constraints enforced: max_per_venue never exceeded, correlation matrix computed
- 2 API endpoints return correct JSON matching `CrossVenuePortfolioAllocation`
- Cross-venue allocation persisted to SQLite; survives restart
- Prometheus gauge `mentat_portfolio_weight_by_venue` exported (one metric per venue)
- Correlation matrix computed and returned in allocation response
- Unit tests cover: edge normalization, constraint enforcement, correlation math, API serialization

---

## Risks

| Risk | Mitigation |
|------|------------|
| Fee schedule not available for a registered venue | Use sensible default (e.g., 2% if not provided); warn in logs |
| Correlation heuristics incorrect; portfolio over-concentrates in correlated markets | Document heuristics; backtest multi-venue portfolios in Phase 16; flag if any venue pair correlation > 0.8 |
| Leader edge distribution unknown for new venues | Use global percentiles until venue has 50+ historical leaders |
| SLSQP slow with many leaders across venues | Cap leaders per venue to 20; implement early-exit if marginal improvement < 1 bps |

---

## Cross-Repo Work Items

None — this phase uses existing venue adapters from Phase 14.

---

## Dependencies

- M-PRD-124 (Phase 14): Additional Venue Adapters — must be complete for VenueRegistry to list all venues
