# PRD: Leader Discovery Pipeline (Automated)

**ID:** M-PRD-126
**Priority:** P0
**Phase scope:** Phase 15 — Wave 1 (Track B)
**Status:** Pending
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Mentat tracks portfolio leaders and monitors their reputation/quality via Phase 14's EWMA engine and attribution pipeline. However, leader discovery is currently manual: operators must identify promising traders, add them via API or admin UI, and wait for history to accumulate before they are considered in portfolio construction.

Phase 14 delivered multi-venue adapters with `crawler.py` implementations that can scan each venue's API (leader leaderboards, wallet public profiles, on-chain data feeds) to surface candidates. This PRD automates discovery by integrating the crawlers into Mentat's scheduler, publishing discovered candidates to the event bus, and auto-initializing reputation records so new leaders are immediately eligible for portfolio consideration.

### Existing infrastructure used

- `crawler.py` (per venue, e.g., `src/mentat/polymarket/crawler.py`) — async functions to list/score top traders
- `Scheduler` (`src/mentat/core/scheduler.py`) — job registration, configurable intervals, error handling
- `EventBus` (Dragonfly via `src/mentat/api/dragonfly_subscriber.py`) — publish/subscribe for `LEADER_DISCOVERED` events
- `LeaderReputation` (`src/mentat/polymarket/leader_quality.py`) — EWMA engine, initial decay state
- `ExecutionDB` — tracks all known leaders, stores discovery metadata

---

## Phase Scope

Integrate crawlers into scheduler as automated jobs, emit new-leader events, and auto-init reputation.

### Key changes

| Component | Change |
|-----------|--------|
| **Scheduler job** | New job `leader_discovery` with configurable interval (default 3600s); runs `crawl_all_venues()` |
| **Crawler integration** | Wrap `src/mentat/{venue}/crawler.py` functions; aggregate results across venues; deduplicate by `(leader_address, venue)` |
| **Reputation auto-init** | New leaders auto-added to reputation engine with initial EWMA state (win_rate=0.5, last_updated=now, decay_ttl=config) |
| **Event publishing** | Emit `LEADER_DISCOVERED` event on event bus (Dragonfly) for each new leader; payload includes venue, address, quality_score, source |
| **Deduplication** | Query ExecutionDB to check if (leader_address, venue) already known; skip if exists |
| **API endpoints** | `POST /api/discovery/scan` (manual trigger), `GET /api/discovery/status` (last run time, stats), `GET /api/discovery/candidates` (pending/recent discoveries) |
| **Prometheus metrics** | `mentat_discovery_candidates_total` (counter), `mentat_discovery_new_leaders_total` (counter), `mentat_discovery_last_run_ms` (gauge) |
| **New EventType** | `LEADER_DISCOVERED` with fields: `leader_address`, `venue`, `quality_score`, `discovered_at_ms`, `source` |

### Data contracts

```python
@dataclass
class DiscoveredLeader:
    """New leader surfaced by crawler."""
    leader_address: str
    venue: str  # 'polymarket', 'kalshi', 'manifold', 'metaculus'
    quality_score: float  # venue-specific scoring (e.g., win rate, Sharpe estimate)
    win_rate: float | None
    n_trades: int | None
    total_pnl: float | None
    avg_trade_size: float | None
    crawler_source: str  # e.g., 'polymarket_leaderboard', 'kalshi_api_wallets'
    discovered_at_ms: int  # Unix timestamp
    discovery_confidence: float  # 0.0-1.0, how confident crawler is in this leader

@dataclass
class DiscoveryStatus:
    """Current state of discovery pipeline."""
    enabled: bool
    interval_seconds: int
    last_run_at_ms: int | None
    last_run_duration_ms: float | None
    candidates_discovered_this_run: int
    total_candidates_ever_discovered: int
    venues_scanned: list[str]
    next_scheduled_run_ms: int | None
    active_job_id: str | None
```

### Scheduler job definition

```python
# In src/mentat/core/scheduler.py or new discovery module
async def leader_discovery_job():
    """Scan all venues for new traders, emit LEADER_DISCOVERED events."""
    try:
        discovered = await crawl_all_venues()  # aggregates results from all crawlers
        for leader in discovered:
            if not already_known(leader.address, leader.venue):
                # Auto-init reputation
                reputation_engine.init_leader(
                    leader.address,
                    venue=leader.venue,
                    initial_win_rate=0.5,
                    initial_quality=leader.quality_score
                )
                # Publish event
                event_bus.publish(
                    'LEADER_DISCOVERED',
                    {
                        'leader_address': leader.address,
                        'venue': leader.venue,
                        'quality_score': leader.quality_score,
                        'discovered_at_ms': int(time.time() * 1000),
                        'source': leader.crawler_source,
                    }
                )
    except Exception as e:
        logger.error(f"Discovery job failed: {e}")
        # emit DISCOVERY_ERROR event?
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/discovery/scan` | Manually trigger discovery (bypasses interval); returns `DiscoveryStatus` with results of this run |
| `GET` | `/api/discovery/status` | Current discovery pipeline status (`DiscoveryStatus` JSON) |
| `GET` | `/api/discovery/candidates` | List recent discovered leaders (query params: `limit=50`, `venue=optional`); returns `list[DiscoveredLeader]` |

### SQLite schema additions

```sql
-- New table: discovered_leaders (audit trail)
CREATE TABLE IF NOT EXISTS discovered_leaders (
    discovery_id TEXT PRIMARY KEY,
    leader_address TEXT NOT NULL,
    venue TEXT NOT NULL,
    quality_score REAL NOT NULL,
    win_rate REAL,
    n_trades INTEGER,
    total_pnl REAL,
    avg_trade_size REAL,
    crawler_source TEXT NOT NULL,
    discovered_at_ms INTEGER NOT NULL,
    discovery_confidence REAL,
    reputation_initialized_at_ms INTEGER,  -- when reputation engine auto-inited this leader
    created_at TEXT NOT NULL,
    UNIQUE(leader_address, venue, discovered_at_ms)
);
CREATE INDEX IF NOT EXISTS idx_discovered_venue ON discovered_leaders(venue);
CREATE INDEX IF NOT EXISTS idx_discovered_ts ON discovered_leaders(discovered_at_ms DESC);

-- Optional: discovery_run_log for debugging/audit
CREATE TABLE IF NOT EXISTS discovery_run_log (
    run_id TEXT PRIMARY KEY,
    run_at_ms INTEGER NOT NULL,
    duration_ms REAL NOT NULL,
    venues_scanned TEXT NOT NULL,  -- JSON list
    candidates_found INTEGER NOT NULL,
    new_leaders_count INTEGER NOT NULL,
    errors_json TEXT,  -- JSON dict if crawlers failed
    created_at TEXT NOT NULL
);
```

### Configuration

```yaml
# config.yaml
discovery:
  enabled: true
  interval_seconds: 3600  # 1 hour
  venues:
    polymarket:
      enabled: true
      leaderboard_limit: 100  # top 100 traders
    kalshi:
      enabled: true
      leaderboard_limit: 50
    manifold:
      enabled: true
      leaderboard_limit: 50
    metaculus:
      enabled: true
      leaderboard_limit: 30
  min_discovery_confidence: 0.7  # only emit if crawler confidence > 70%
  auto_init_reputation: true
  event_publish_cooldown_ms: 100  # don't spam bus if many new leaders
```

---

## Non-goals

- Filtering discovered leaders by statistical significance (all > min_confidence are emitted; filtering happens downstream in reputation engine)
- Automated position taking based on discovery (discovery is advisory; portfolio construction is separate)
- On-chain wallet monitoring for EOA leaders (crawlers only scan public APIs)
- Backtest simulation of discovered leaders (covered by Phase 16)

---

## Acceptance Criteria

- Scheduler job `leader_discovery` registers on startup with configurable interval
- Crawler integration aggregates results from all active venues without errors
- New `LEADER_DISCOVERED` EventType defined; events published to Dragonfly event bus
- Deduplication logic: already-known (address, venue) pairs skipped
- Auto-reputation-init: each new leader gets EWMA state before first portfolio optimization
- 3 API endpoints functional: manual scan trigger, status query, candidates list
- Discovery run log persisted to SQLite; query-able by timestamp
- Prometheus counters incremented: `mentat_discovery_new_leaders_total`, `mentat_discovery_candidates_total`
- Configuration respected: `enabled`, `interval_seconds`, venue toggles, `min_discovery_confidence`
- Unit tests cover: multi-venue aggregation, deduplication, reputation init, event emission, error handling in crawlers

---

## Risks

| Risk | Mitigation |
|------|------------|
| Crawler fails for one venue; discovery job crashes | Wrap each crawler in try-except; emit partial results; log venue-specific errors |
| Too many new leaders discovered per run (100+); event bus flooded | Implement cooldown_ms between event publishes; batch events if needed |
| Crawler returns low-quality noise; reputation engine initializes junk leaders | Set `min_discovery_confidence` threshold; reputation decay will quickly lower their scores |
| Already-known leader re-discovered; duplicate reputation records | Deduplication query must be indexed; check `ExecutionDB.get_leader()` first |
| Discovery job overlaps with portfolio rebalance; lock contention | Discovery is read-only; rebalance reads from discovery; no lock needed, but test for race conditions |

---

## Cross-Repo Work Items

- `[repo: crank]` If crank needs to be notified of new leaders, subscribe to `LEADER_DISCOVERED` events published by mentat

---

## Dependencies

- M-PRD-124 (Phase 14): Additional Venue Adapters — crawlers must exist and work
- M-PRD-123 (Phase 14): Leader Reputation & Decay — must auto-init new leader reputation records
