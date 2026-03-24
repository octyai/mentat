# Implementation Plan: Leader Discovery Pipeline

**Branch**: `001-leader-discovery-pipeline` | **Date**: 2026-03-24 | **Spec**: [spec.md](spec.md)
**Context**: Backfilled from existing implementation. Documents current architecture.

## Summary

Automated system for discovering, evaluating, and tracking Polymarket leaders for copy-trading. Combines web crawling, 5-factor quality scoring, EWMA reputation tracking, venue-level research intelligence, and on-chain fund migration tracing.

## Technical Context

**Language/Version**: Python 3.12+
**Primary Dependencies**:
- `httpx` — HTTP client for Polygon RPC and Data API calls
- `numpy` — OLS trend computation in reputation engine
- `psycopg3` / `psycopg_pool` — PostgreSQL persistence
- `prometheus_client` — metrics exposition
- `fastapi` / `starlette` — API endpoints

**Performance Goals**:
- Discovery scan: < 120s per cycle
- Quality computation: < 1ms per leader (pure math)
- Reputation update: < 1ms per leader (EWMA)
- Migration scan: < 60s per leader (RPC-bound)
- API response: < 500ms for single-entity queries

## Architecture

### Service Layer

```
MentatScheduler
  |-- discovery_scan (1h)  ---> DiscoveryPipeline ---> Crawler
  |                                |-> DiscoveryDB (PG)
  |                                |-> EventBus (LEADER_DISCOVERED)
  |                                |-> ReputationEngine (auto-init)
  |                                |-> Prometheus (counters)
  |
  |-- migration_scan (2h)  ---> MigrationTracker ---> PolygonTransferTracer (RPC)
  |                                |-> TransferMatcher (scoring)
  |                                |-> MigrationDB (PG)
  |                                |-> EventBus (LEADER_DISCOVERED w/ migration)
  |
  |-- leader_check (5m)    ---> MonitorCheck (drift detection)
```

### Quality Scoring Flow

```
leader_features + classification + temporal_arb + edge_summary
                        |
                compute_leader_quality()
                        |
        +-- edge_quality (30%) -----+
        |-- class_confidence (20%) -+
        |-- temporal_robust (20%) --+-- weighted sum --+
        |-- win_rate_quality (15%) -+                  |
        +-- risk_profile (15%) ----+                   |
                                                       v
                                               base composite
                                                       |
                                    +-- venue_intelligence_modifier (+-5) --+
                                    |   (from research feature store)       |
                                    +--------------------------------------+
                                                       |
                                                  final score -> grade -> recommendation
```

### Reputation Flow

```
quality_score + regime + [attribution_alpha] + [execution_win_rate]
                        |
                compute_observation()
                        |
        quality-only (fallback) OR blended (50/30/20)
                        |
                EWMA update: alpha * obs + (1-alpha) * prev
                        |
                OLS trend (last 7 observations)
                        |
                LeaderReputation {score, grade, trend, history}
                        |
            +-- Prometheus gauge --+-- ReputationDB (PG) --+-- API --+
```

### Migration Tracking Flow

```
leader_address
    |
    v
PolygonTransferTracer
    |-- get_erc20_transfers_from()    (eth_getLogs, 10K block chunks)
    |-- get_erc1155_transfers_from()  (TransferSingle events)
    |-- fill_timestamps()             (batch eth_getBlock)
    |
    v
TransferMatcher
    |-- group_by_destination()    (dust filter, exclusion list, staleness)
    |-- score_candidate()         (5-signal confidence scoring)
    |
    v
MigrationTracker.scan_leader()
    |-- Phase 1: fetch transfers
    |-- Phase 2: group & score
    |-- Phase 3: deep trace (2-hop)
    |-- Phase 4: persist (MigrationDB)
    |-- Phase 5: emit events
    |
    v (optional)
scan_fleet() -- recursive multi-hop with cycle detection
```

### Key Design Decisions

1. **EWMA over simple average**: Allows regime-conditional responsiveness. Crisis markets need fast decay (alpha=0.20) while calm markets should preserve stable reputation (alpha=0.05).
2. **5-factor quality model**: Separates edge skill from consistency from robustness. Temporal robustness at 20% weight gives copy-survivability appropriate influence. Latency arb auto-rejection prevents copying speed-dependent strategies.
3. **On-chain over API-only migration detection**: Polymarket Data API doesn't expose wallet migration signals. Direct RPC log scanning catches transfers before any centralized API would report them.
4. **Fee-tolerant matching (3%)**: Covers gas + trading fees + bridge fees without false negatives. Adjustable per-instance.
5. **Pipeline-as-singleton**: Discovery and migration pipelines are lazy-initialized singletons to prevent duplicate scans and share known-address state.
6. **Venue intelligence as modifier, not factor**: Research context adds +-5 points rather than being a weighted factor, keeping it a secondary signal that doesn't dominate the score.

## Project Structure

```text
src/mentat/polymarket/
  discovery.py          # DiscoveryPipeline, DiscoveryCandidate, DiscoveryStatus
  discovery_db.py       # DiscoveryDB (PG persistence)
  leader_quality.py     # compute_leader_quality(), LeaderQualityScore
  reputation.py         # ReputationEngine, LeaderReputation, ReputationConfig
  reputation_db.py      # ReputationDB (PG persistence)
  research_context.py   # get_research_context(), venue_intelligence_modifier()
  migration_tracker.py  # MigrationTracker, PolygonTransferTracer, TransferMatcher,
                        # MigrationDB, data models, contract addresses
  crawler.py            # run_crawler(), publish_result() (upstream dep)

src/mentat/api/
  app.py                # API endpoints, singleton getters
  scheduler.py          # MentatScheduler, create_default_scheduler()
  prometheus.py         # DISCOVERY_CANDIDATES, DISCOVERY_NEW_LEADERS, LEADER_REPUTATION_SCORE
  event_bus.py          # EventType.LEADER_DISCOVERED

src/mentat/db/
  schema.py             # DDL for all tables (discovery, reputation, migration sections)

tests/
  test_discovery_pipeline.py  # 28 tests: dataclasses, DB CRUD, pipeline init, API smoke
  test_reputation.py          # 30 tests: EWMA, blending, trend, grade, DB roundtrip
  test_reputation_api.py      # 8 tests: API endpoints, staleness, cache integration
  test_migration_tracker.py   # 20 tests: models, grouping, scoring, venue classification
  test_research_context.py    # 18 tests: modifier signals, quality integration, feature store
```

## Testing

- **Unit tests**: ~104 tests across 5 test files
- **Pattern**: MockBackend (in-memory dict/list) replaces PostgreSQL for unit tests
- **API tests**: Starlette TestClient with pre-populated caches
- **No integration tests**: No live RPC or database integration tests exist
- **No end-to-end tests**: No test exercises the full discovery -> quality -> reputation -> migration pipeline

## Future Considerations

Based on code analysis and known gaps documented in spec.md:

1. **Leader activity liveness** (Critical): Add `last_trade_at`, `trades_last_1h`, `trades_last_24h` to discovered_leaders. Add activity-based filtering to candidate API.
2. **Automatic demotion/pruning**: Leaders inactive > N hours should be demoted from "copy"/"strong_copy" to "monitor" automatically.
3. **Background reputation decay**: Scheduled job that decays reputation for inactive leaders (no observation = implicit poor signal).
4. **Lifecycle events**: LEADER_INACTIVE, LEADER_DEMOTED, LEADER_REACTIVATED event types.
5. **Tighter staleness threshold**: 2-4h for copy-trading, not 48h.
6. **Activity Prometheus metrics**: Gauges for active/inactive/stale leader counts.
7. **Cross-venue migration**: Extend migration tracker to detect Kalshi or other venue activity.
8. **Integration tests**: Live RPC replay tests for migration tracker.
