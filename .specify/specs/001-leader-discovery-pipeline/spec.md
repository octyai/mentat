# Feature Specification: Leader Discovery Pipeline

**Feature Branch**: `001-leader-discovery-pipeline`
**Created**: 2026-03-24
**Status**: Backfilled
**Source**: Generated from existing implementation

## Backfill Notice

> This spec was generated from existing code via `speckit.sync.backfill`.
> It documents current behavior, not original intent.
> Review carefully and update to reflect desired behavior.

---

## Overview

The Leader Discovery Pipeline is the automated system that finds, evaluates, tracks, and scores Polymarket leaders for copy-trading candidacy. It spans five subsystems: **discovery** (crawling + filtering), **quality scoring** (5-factor composite), **reputation** (EWMA with regime decay), **venue intelligence** (research-context modifier), and **migration tracking** (on-chain fund tracing).

---

## User Scenarios & Testing

### User Story 1 - Automated Leader Discovery (Priority: P1)

As the Mentat system, I want to automatically discover new Polymarket leaders on a periodic schedule so that the copy-trading pipeline always has a fresh pool of evaluated candidates without manual intervention.

**Acceptance Scenarios**:

1. **Given** the scheduler is running, **When** the discovery_scan job fires (default 1h), **Then** the crawler executes, candidates are filtered by `min_quality >= 40.0`, new candidates are persisted to PG, events are emitted for newly discovered leaders, and Prometheus counters are incremented.
2. **Given** a leader already exists in `_known_addresses`, **When** the same leader appears in a new crawl, **Then** the leader's mutable fields (quality, win_rate, n_trades, pnl) are updated but no `LEADER_DISCOVERED` event is emitted.
3. **Given** the database is unavailable, **When** a discovery scan runs, **Then** the pipeline operates in-memory only, logs a warning, and does not crash.

### User Story 2 - Leader Quality Evaluation (Priority: P1)

As an operator reviewing candidates, I want a composite quality score (0-100) with a letter grade and recommendation so that I can quickly assess which leaders are worth copying.

**Acceptance Scenarios**:

1. **Given** leader features, classification, temporal arb, and edge summary, **When** `compute_leader_quality()` is called, **Then** a `LeaderQualityScore` is returned with score (0-100), grade (A-F), components dict, and recommendation ("strong_copy" / "copy" / "monitor" / "avoid").
2. **Given** `temporal_arb.classification == "latency_arb"`, **When** quality is computed, **Then** the recommendation is never "strong_copy" or "copy" regardless of composite score.
3. **Given** a `research_context` dict is provided, **When** quality is computed, **Then** the venue intelligence modifier ([-5, +5]) adjusts the final composite.

### User Story 3 - Reputation Tracking (Priority: P1)

As the system, I want to track each leader's reputation over time using an EWMA model so that recent performance degradation is surfaced even if lifetime stats look good.

**Acceptance Scenarios**:

1. **Given** a leader's first observation, **When** `engine.update()` is called, **Then** `reputation_score = observation` (no smoothing).
2. **Given** an existing reputation, **When** a new observation arrives in regime "crisis", **Then** the EWMA uses alpha=0.20 (fast decay), reacting 4x faster than calm (alpha=0.05).
3. **Given** attribution_alpha and execution_win_rate are both provided, **When** `compute_observation()` runs, **Then** the blended observation is `0.50 * quality + 0.30 * alpha_score + 0.20 * exec_score`.
4. **Given** a leader not updated in >48 hours, **When** their reputation is fetched via API, **Then** the response includes `"stale": true` and `"stale_hours"`.

### User Story 4 - Venue Intelligence (Priority: P2)

As the quality scoring system, I want to incorporate venue-level calibration data from the research feature store so that leader scores account for market microstructure quality.

**Acceptance Scenarios**:

1. **Given** a venue with excellent calibration (Brier < 0.15, ECE < 0.03), **When** the modifier is computed, **Then** it returns +4.0 (capped at +5.0).
2. **Given** poor calibration (Brier > 0.35, ECE > 0.15), **When** the modifier is computed, **Then** it returns -3.5 (capped at -5.0).
3. **Given** all-None research context, **When** the modifier is computed, **Then** it returns 0.0 and no `venue_intelligence` component appears.

### User Story 5 - On-Chain Migration Tracking (Priority: P2)

As the system, I want to trace fund movements from known leader wallets to detect when a leader migrates to a new account so that copy-trading follows the leader to their new identity.

**Acceptance Scenarios**:

1. **Given** a leader sends >$500 USDC to a new address that has Polymarket activity, **When** `scan_leader()` runs, **Then** a `MigrationCandidate` is created with confidence >= 0.40 and relation "sister" or "migrated".
2. **Given** a transfer destination is a known bridge contract, **When** grouping transfers, **Then** the destination is classified as `BRIDGE` and excluded from candidate scoring.
3. **Given** `max_hop_depth >= 2`, **When** a 1-hop destination has no trades but forwards funds to a 3rd address that does, **Then** a 2-hop candidate is created with boosted confidence (+0.20).
4. **Given** a leader with multiple active destinations, **When** `scan_fleet()` runs, **Then** members are classified as `FLEET_MEMBER` and a `FleetGroup` is returned.

### User Story 6 - API Access (Priority: P1)

As Crank or an operator, I want API endpoints to trigger scans, view candidates, check reputation, and inspect migrations so that the pipeline is observable and controllable.

**Acceptance Scenarios**:

1. **Given** the API is running, **When** `GET /api/discovery/status` is called, **Then** the current pipeline status is returned (running, last_scan_at, candidates_found, etc.).
2. **Given** candidates exist, **When** `GET /api/discovery/candidates?min_quality=60` is called, **Then** only candidates with quality >= 60 are returned.
3. **Given** a leader has reputation data, **When** `GET /api/polymarket/leaders/{addr}/reputation` is called, **Then** the full reputation object with history is returned.

---

## Requirements

### Functional Requirements

#### Discovery Pipeline

- **FR-001**: System MUST run automated leader discovery scans on a configurable interval (default: 3600s, env: `MENTAT_SCHED_DISCOVERY_SCAN_SECONDS`).
- **FR-002**: System MUST filter discovered candidates by a minimum quality threshold (default: 40.0).
- **FR-003**: System MUST cap the in-memory candidate list at `max_candidates` (default: 200).
- **FR-004**: System MUST deduplicate candidates against a known address set that persists across restarts via DB bootstrap.
- **FR-005**: System MUST emit `EventType.LEADER_DISCOVERED` for newly discovered candidates only.
- **FR-006**: System MUST auto-initialize reputation for candidates with recommendation "strong_copy" or "copy".
- **FR-007**: System MUST persist all passing candidates to `mentat.discovered_leaders` with ON CONFLICT upsert semantics.
- **FR-008**: System MUST record each scan run in `timeseries.discovery_run_log`.
- **FR-009**: System MUST publish results to Dragonfly (Redis) cache after each scan.
- **FR-010**: System MUST increment `DISCOVERY_CANDIDATES` and `DISCOVERY_NEW_LEADERS` Prometheus counters.
- **FR-011**: System MUST be thread-safe (lock-protected status and candidate access).

#### Quality Scoring

- **FR-020**: System MUST compute a 5-factor composite quality score (0-100) with the following weights:
  - Edge quality: 30%
  - Classification confidence: 20%
  - Temporal robustness: 20%
  - Win rate quality: 15%
  - Risk profile: 15%
- **FR-021**: System MUST grade scores as: A (>= 80), B (>= 65), C (>= 50), D (>= 35), F (< 35).
- **FR-022**: System MUST classify recommendations as:
  - "strong_copy": score >= 70 AND NOT latency_arb
  - "copy": score >= 50 AND NOT latency_arb
  - "monitor": score >= 35
  - "avoid": score < 35
- **FR-023**: System MUST reject latency arbitrageurs (temporal_arb="latency_arb" -> score=10, never "strong_copy"/"copy").
- **FR-024**: System MUST apply venue intelligence modifier ([-5, +5]) when research_context is provided.
- **FR-025**: System MUST clamp final composite to [0, 100].

#### Reputation

- **FR-030**: System MUST implement EWMA reputation scoring with regime-conditional decay rates: calm=0.05, transition=0.10, crisis=0.20.
- **FR-031**: First observation MUST set reputation equal to the observation value (no smoothing).
- **FR-032**: System MUST blend observations from quality (50%), attribution alpha (30%), and execution win rate (20%) when attribution data is available.
- **FR-033**: System MUST fall back to quality_score alone when attribution data is unavailable.
- **FR-034**: System MUST compute trend via OLS regression on the last `trend_window` (default: 7) observations.
- **FR-035**: System MUST classify trends as: "rising" (slope > 2.0), "declining" (slope < -2.0), "stable" (otherwise).
- **FR-036**: System MUST trim history to `history_limit` (default: 90) observations.
- **FR-037**: System MUST persist reputation state and history to PG via `ReputationDB`.
- **FR-038**: System MUST support engine state roundtrip: `save_to_db()` -> `load_from_db()` preserving scores, history, and observation count.
- **FR-039**: System MUST set `LEADER_REPUTATION_SCORE` Prometheus gauge on each update.

#### Venue Intelligence

- **FR-040**: System MUST query the feature store for venue-level research features keyed by `research.{venue}.{key}`.
- **FR-041**: System MUST support Polymarket features: brier_score, log_loss, ece, calibration_trades.
- **FR-042**: System MUST support Kalshi features: calibration_mean_bias, calibration_max_bias, mean_taker_mispricing_pct, mean_combined_mispricing_pct, maker_mean_excess, taker_mean_excess.
- **FR-043**: System MUST return None gracefully when the feature store is unavailable.
- **FR-044**: System MUST clamp the venue intelligence modifier to [-5.0, +5.0].

#### Migration Tracking

- **FR-050**: System MUST trace ERC20 transfers (USDC.e, native USDC) and ERC1155 transfers (conditional tokens) from leader wallets on Polygon.
- **FR-051**: System MUST filter dust transfers (< min_transfer_usd, default $50) and exclude known contract destinations (CTF exchange, bridges, DEXes).
- **FR-052**: System MUST score candidates using: amount significance (0-0.30), Polymarket proxy/activity (0-0.35), transfer pattern (0-0.15), asset diversity (0-0.10), recency (0-0.10).
- **FR-053**: System MUST classify relations as: MIGRATED (>= 0.65), SISTER (0.40-0.65), POSSIBLE (< 0.40).
- **FR-054**: System MUST support multi-hop tracing (default max_hop_depth=2) with confidence boost (+0.20) for 2-hop candidates with trades.
- **FR-055**: System MUST support fleet detection via recursive scanning with cycle detection (visited set).
- **FR-056**: System MUST persist aliases to `mentat.leader_aliases` with ON CONFLICT taking higher confidence.
- **FR-057**: System MUST record transfers to `timeseries.fund_transfer_log` and scans to `timeseries.migration_scan_log`.
- **FR-058**: System MUST emit `LEADER_DISCOVERED` events for candidates with confidence >= 0.40.
- **FR-059**: System MUST fall back through multiple public Polygon RPCs if the configured one fails.
- **FR-060**: Migration scan job MUST run on configurable interval (default 7200s) and MUST be disabled by default (`MENTAT_MIGRATION_SCAN_ENABLED=0`).

#### API Endpoints

- **FR-070**: System MUST provide `POST /api/discovery/scan` to trigger manual scan.
- **FR-071**: System MUST provide `GET /api/discovery/status` for pipeline status.
- **FR-072**: System MUST provide `GET /api/discovery/candidates` with `min_quality` and `limit` query params.
- **FR-073**: System MUST provide `GET /api/polymarket/leaders/{addr}/reputation` with staleness warning (48h threshold).
- **FR-074**: System MUST provide `GET /api/polymarket/leaders/reputation` with sort_by param.
- **FR-075**: System MUST provide `POST /api/polymarket/leaders/{addr}/reputation/update` for forced reputation refresh.
- **FR-076**: System MUST provide `POST /api/migration/scan` with address, portfolio_usd, and fleet params.
- **FR-077**: System MUST provide `GET /api/migration/aliases` for alias lookups.

#### Database

- **FR-080**: `mentat.discovered_leaders` MUST have UNIQUE(leader_address, venue) with ON CONFLICT upsert.
- **FR-081**: `timeseries.discovery_run_log` MUST be a TimescaleDB hypertable partitioned by run_at.
- **FR-082**: `mentat.leader_reputation` MUST be keyed by leader_address with ON CONFLICT upsert.
- **FR-083**: `timeseries.reputation_history` MUST be a hypertable partitioned by recorded_at.
- **FR-084**: `mentat.leader_aliases` MUST be UNIQUE(source_address, destination_address) with ON CONFLICT taking higher confidence.
- **FR-085**: `timeseries.fund_transfer_log` and `timeseries.migration_scan_log` MUST be hypertables.

---

## Key Entities

- **DiscoveryCandidate**: A leader discovered by the crawler, with address, venue, quality score, grade, recommendation, PnL, win rate, trade count, strategy family.
- **DiscoveryStatus**: Snapshot of the pipeline state (running, last_scan_at, counts, errors).
- **LeaderQualityScore**: 5-factor composite score with grade and recommendation.
- **LeaderReputation**: EWMA-smoothed reputation with trend, decay rate, regime, history.
- **ReputationConfig**: Decay rates, blending weights, history limits, trend window.
- **FundTransfer**: On-chain token transfer (ERC20/ERC1155) with amount, asset type, timestamps.
- **MigrationCandidate**: Potential alias with confidence, relation type, hop depth, transfers.
- **FleetGroup**: Multi-wallet group with active member count and total value.
- **MigrationScanResult**: Scan outcome with duration, transfer count, candidate list.

---

## Dependencies

- **Crawler module** (`mentat.polymarket.crawler`): Provides `run_crawler()` and `publish_result()`.
- **Feature Store** (`mentat.feature_store`): Venue-level research features for quality modifier.
- **Event Bus** (`mentat.api.event_bus`): EventType.LEADER_DISCOVERED publishing.
- **Prometheus** (`mentat.api.prometheus`): DISCOVERY_CANDIDATES, DISCOVERY_NEW_LEADERS counters; LEADER_REPUTATION_SCORE gauge.
- **DatabaseBackend** (`mentat.db.backend`): PostgreSQL persistence via PgBackend.
- **Polygon RPC**: On-chain transfer tracing for migration detection.

---

## Success Criteria

- **SC-001**: Discovery scan completes within 120s and surfaces >= 50 passing candidates per run.
- **SC-002**: Quality scores are reproducible (same inputs -> same output, deterministic).
- **SC-003**: Reputation EWMA converges toward true quality within 20 observations.
- **SC-004**: Migration scans detect known wallet moves (testable via historical replay).
- **SC-005**: All API endpoints return within 500ms for single-entity queries.
- **SC-006**: No leader with `n_trades == 0` appears in the "strong_copy" or "copy" recommendation.

---

## Implementation Notes

> These notes capture current implementation details that may or may not
> belong in the spec long-term.

- `DiscoveryPipeline` is a singleton managed by `_get_discovery_pipeline()` in `app.py`, lazy-initialized.
- `ReputationEngine` is in-memory only; it loads from DB on startup via `load_from_db()` and persists on each update.
- Migration tracker uses raw JSON-RPC (`httpx.post`) with no web3.py dependency.
- Known bridge/DEX contracts are hardcoded sets in `migration_tracker.py`.
- The `_POLYMARKET_CACHE` dict in `app.py` is the source of truth for reputation force-updates.
- Scheduler jobs wait one full interval before first execution (no immediate run on start).

---

## Known Gaps (Documented from Code Analysis)

These are behaviors the current implementation does NOT have, documented here for awareness:

1. **No activity liveness tracking**: No `last_trade_at`, `trades_last_1h`, or `trades_last_24h` on candidates. Leaders with zero recent trades are indistinguishable from active ones.
2. **No pruning/demotion**: Leaders are never removed, demoted, or marked inactive. The DB has no `status` or `last_active_at` column.
3. **No activity-based re-scoring**: Quality score persists even if a leader drops off the leaderboard.
4. **No background reputation decay**: Reputation only updates on explicit API calls or re-discovery; inactive leaders retain stale scores indefinitely.
5. **No lifecycle events**: Only `LEADER_DISCOVERED` exists; no `LEADER_INACTIVE`, `LEADER_DEMOTED`, `LEADER_REACTIVATED`.
6. **Staleness threshold too generous**: 48h is far too long for live copy-trading. 2h inactivity makes a leader useless.
7. **No activity-based candidate filtering**: `/api/discovery/candidates` has `min_quality` but no recency filter.
8. **No Prometheus metrics for active/inactive/stale leader counts**.
9. **Migration scan disabled by default**: Requires `MENTAT_MIGRATION_SCAN_ENABLED=1`.
10. **Quality score doesn't decay**: A leader who scored 85 six months ago and hasn't traded still shows 85.
