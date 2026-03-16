# PLAN: World-Class Leader Discovery Crawler

> **Date**: 2026-03-15
> **Status**: DRAFT — awaiting confirmation
> **Repos affected**: mentat (crawler + scoring), crank (gate + serve + operate), crank-control (UI)

---

## Executive Summary

Build a multi-source, automated leader discovery pipeline that finds high-quality Polymarket traders to copy. The crawler ingests candidates from 4 data sources, scores them through a 3-stage funnel (gate + quality + temporal), and surfaces ranked candidates in the existing `CopyLeaderCrawlerCard` UI.

**Architecture: Split between Mentat and Crank.**

---

## Architecture: Split Pipeline

### Why Split

The crawler has two fundamentally different workloads:

| Workload | Character | Right tool |
|----------|-----------|------------|
| Crawl leaderboard, fetch 500+ trade histories, compute equity curves, run ML classification, temporal arb analysis, edge estimation | **Batch data science** — pandas, numpy, LightGBM, iterate fast | **Mentat** (Python) |
| Read scored candidates, apply gate filters, serve REST to UI, handle pin/unpin, monitor active leaders in real-time | **Always-on operations** — sub-second REST, Dragonfly pub/sub, state management | **Crank** (Rust) |

Mentat already has the science (`leader_quality.py`, `classifier.py`, `temporal_arb.py`, `edge.py`, `leader_features.py`). Crank already has the operational infrastructure (`WalletIntelService`, Dragonfly, REST handlers, background tasks). Rewriting either side in the other language wastes time.

### Data Flow

```
Mentat (Python, hourly batch via cron/systemd timer)
  |
  |  Phase A: Discovery + Deep Analysis
  |  1. Crawl Polymarket Data API leaderboard (top 1000 crypto)
  |  2. Crawl market holders for each tracked crypto market
  |  3. Fetch full trade history per candidate (positions, activity, closed-positions, trades)
  |  4. Compute equity curves, drawdown metrics (pandas)
  |  5. Extract 20+ leader features (holding time, momentum, reversion, vol regime, edge)
  |  6. Run ML strategy classification (LightGBM → directional/breakout/mean_reversion/barrier_range)
  |  7. Run temporal arb survivability (EV decay at copy delay 2, 5, 10)
  |  8. Run edge analysis (fair value vs market price per trade)
  |  9. Compute composite quality score (0-100, grade A-F, recommendation)
  |  10. Detect red flags (spread farmer, one-hit wonder, illiquid, volatile dd, wash trading)
  |
  └──> Dragonfly: SET crank:crawler:candidates {JSON} EX 7200
  └──> Dragonfly: SET crank:crawler:pipeline_status {JSON} EX 7200
  └──> Dragonfly: PUBLISH crank:crawler:updated ""

Crank (Rust, always-on)
  |
  |  Phase B: Gate + Serve + Operate
  |  1. SUBSCRIBE crank:crawler:updated (or poll key on 30s interval)
  |  2. GET crank:crawler:candidates → deserialize scored candidates
  |  3. Apply hard gate filters (PnL range, win rate, min trades, spread bot threshold)
  |  4. Merge with existing watched/pinned/selected leaders
  |  5. Serve via GET /api/v1/copy/leaders/crawler → LeaderCrawlerResponse
  |  6. Handle POST actions: pin, unpin, enable, disable, trigger-scan
  |  7. Monitor active leaders: existing refresh_watchlist at 20s interval
  |  8. Auto-demote dormant leaders (no trades in 7d → watched)
  |
  └──> crank-control UI (polls every 30s via useCopyLeaderCrawler hook)
```

### Why Not Just Crank

Crank's `scoring.rs` does basic consistency + niche + drawdown scoring — fine for ranking already-watched leaders. But evaluating hundreds of unknown wallets per cycle requires:
- Equity curve reconstruction from full trade history (pandas vectorized ops)
- ML strategy classification (LightGBM inference)
- Temporal arb survivability curves (numpy array math)
- Edge analysis requiring fair value estimation
- 20+ feature extraction with statistical distributions

Reimplementing `temporal_arb.py`, `leader_features.py`, `edge.py`, `classifier.py` in Rust takes 5x longer and loses the ability to iterate on the scoring model quickly.

### Why Not Just Mentat

Mentat has no REST server, no Dragonfly pub/sub integration, and no connection to the crank-control UI. The operational layer (serve candidates, handle pin/unpin, monitor active leaders, gate filter) is what Crank already does. Building a second API server in Python would duplicate infrastructure.

---

## Data Sources (4 layers, each catches what others miss)

### Source 1: Polymarket Data API Leaderboard (seed list)
- **Endpoint**: `GET https://data-api.polymarket.com/v1/leaderboard`
- **Params**: `category=CRYPTO`, `timePeriod=ALL`, `orderBy=PNL`, `limit=50`, `offset=0..1000`
- **Also crawl**: `timePeriod=MONTH` (catches recently profitable traders not in all-time)
- **Auth**: None required
- **Rate limits**: 1,000 req/10s on Data API (~100 req/sec); we'll use 10 req/sec to be safe
- **Yields**: proxyWallet, userName, pnl, vol — enough to seed the funnel
- **Repeat for**: `category=OVERALL` to catch crypto traders miscategorized as "other"

### Source 2: Polymarket Data API Deep Profile (per-candidate enrichment)
Once a candidate is seeded, fetch their full profile:
- **Positions**: `GET /positions?user={wallet}&limit=500&sortBy=CASHPNL&sortDirection=DESC`
- **Activity**: `GET /activity?user={wallet}&type=TRADE&limit=500&sortBy=TIMESTAMP`
- **Closed positions**: `GET /closed-positions?user={wallet}&limit=50&offset=0..N`
- **Value**: `GET /value?user={wallet}`
- **Trades**: `GET /trades?user={wallet}&limit=500`
- **Fields available**: cashPnl, percentPnl, realizedPnl, avgPrice, size, currentValue, title, slug, outcome

### Source 3: The Graph Subgraph (on-chain truth + discovery)
- **Subgraph ID**: `QmdyCguLEisTtQFveEkvMhTH7UzjyhnrF9kpvhYeG4QX8a`
- **Endpoint**: The Graph Network (100k free queries/month)
- **Also available**: 5 Goldsky subgraphs (Positions, Orders, Activity, Open Interest, PnL)
- **Why**: Discovers wallets not on the leaderboard — new accounts, wallets that haven't been indexed by polymarket's backend yet, or wallets operating via proxy contracts
- **Queries**:
  - Top CTF Exchange `OrderFilled` events by maker/taker for crypto markets
  - Wallets with consistent profitable positions across multiple markets
  - New wallets with unusually high win rates in early trades
- **Key contracts**: CTF Exchange `0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e`

### Source 4: Market Holders (reverse lookup)
- **Endpoint**: `GET https://data-api.polymarket.com/holders?market={condition_id}&limit=100`
- **Strategy**: For each active crypto market Crank tracks, fetch top holders. Cross-reference with known leaderboard wallets. New wallets with large positions in multiple crypto markets = potential leaders.
- **Why**: Catches large-position quiet traders who don't churn enough to appear on volume leaderboards

---

## Scoring Pipeline (3-stage funnel)

All 3 stages run in Mentat. Crank only applies the hard gate filter (Stage 1) as a fast-path check when serving results.

### Stage 1: Gate Filter (hard pass/fail)
Existing constants from Crank's `scoring.rs`, replicated in Mentat:

| Gate | Threshold | Notes |
|------|-----------|-------|
| PnL range | $15k–$400k | Keep |
| Win rate | >=70% | Keep |
| Total trades | >=20 | Keep |
| Active positions | >=2 | Keep |
| Spread bot | win_rate >=0.99 AND trades/day >=50 | Flag, don't filter (review candidates) |
| Track record | >=2 months of activity | first_trade_ts check |
| Niche focus | >=60% crypto vertical weight | market_taxonomy classification |
| Market liquidity | median traded market liquidity >=$50k | from position data |
| One-hit wonder | max single win < 60% of total PnL | from closed-positions PnL distribution |

### Stage 2: Quality Score (0-100 composite)
Extends existing Mentat `leader_quality.py`:

| Component | Weight | Source |
|-----------|--------|--------|
| **Consistency** (weekly PnL CoV + spike penalty) | 0.25 | `leader_features.py` + equity curve |
| **Drawdown quality** (max_dd, recovery_factor, calmar, dd_volatility) | 0.20 | New `drawdown.py` module |
| **Edge quality** (mean edge, favorable %) | 0.20 | `edge.py` |
| **Temporal robustness** (copy survivability at delay=5) | 0.15 | `temporal_arb.py` |
| **Niche focus** (dominant vertical weight, breadth penalty) | 0.10 | `leader_features.py` |
| **Risk profile** (payoff ratio, PnL skew) | 0.10 | `leader_features.py` |

Grade: A (>=80), B (>=65), C (>=50), D (>=35), F (<35)
Recommendation: strong_copy (>=70 + not latency_arb), copy (>=50 + not latency_arb), monitor (>=35), avoid (<35)

### Stage 3: Red Flag Classifier

| Red Flag | Detection | Action |
|----------|-----------|--------|
| **Spread farmer** | win_rate >=0.99 AND trades/day >=50 | `spread_bot_activity`, status=`flagged` (visible for review) |
| **One-hit wonder** | max_single_win / total_pnl > 0.60 OR (PnL > 0 AND last_trade > 30d ago) | `event_driven_spike`, status=`filtered` |
| **Exit liquidity trap** | median market liquidity < $25k OR any position > 20% of market's OI | `illiquid_market_risk`, status=`filtered` |
| **Volatile drawdown** | max peak-to-trough > 40% of equity | `volatile_drawdown`, status=`flagged` (visible for review) |
| **Recency decay** | No trades in last 14 days | `inactive`, score reduced 30% |
| **Wash trading** | Same wallet on both sides of same market within 60s | `wash_trading`, status=`filtered` |
| **Style drift** | last-30d strategy family != 90d dominant family | `style_drift`, informational warning |

---

## Drawdown Curve Analysis (Mentat, new module)

New file: `src/mentat/polymarket/drawdown.py`

```
Equity curve reconstruction:
1. Fetch all closed positions (paginated via Data API)
2. Sort by close timestamp
3. Compute cumulative realized PnL series
4. Compute peak equity at each point
5. Compute drawdown = (peak - current) / peak at each point
6. Extract metrics:
   - max_drawdown_pct: worst single drawdown
   - drawdown_duration_days: longest time underwater
   - recovery_factor: total_pnl / max_drawdown (higher = better recovery)
   - drawdown_volatility: std of drawdown series (spiky vs smooth pullbacks)
   - calmar_ratio: annualized_return / max_drawdown

Classification:
- clean: max_dd < 20% AND recovery_factor > 3 AND drawdown_vol < 0.15
- moderate: max_dd < 35% AND recovery_factor > 1.5
- volatile: everything else
```

---

## Implementation Plan

### Phase 1: Mentat — Crawler Module
**New files in mentat**:
- `src/mentat/polymarket/crawler.py` — main crawler orchestrator
- `src/mentat/polymarket/data_api.py` — Polymarket Data API client (leaderboard, positions, trades, activity, closed-positions, holders, value)
- `src/mentat/polymarket/drawdown.py` — equity curve reconstruction + drawdown metrics
- `src/mentat/polymarket/red_flags.py` — red flag detection pipeline
- `src/mentat/polymarket/crawler_config.py` — crawler configuration (thresholds, categories, intervals)
- `src/mentat/polymarket/crawler_output.py` — Dragonfly publisher (scored candidates → Redis)

Tasks:
- [ ] `data_api.py`: HTTP client wrapping all Data API endpoints with rate limiting (10 req/sec token bucket), pagination, retry with exponential backoff
- [ ] `data_api.py`: Leaderboard crawler — paginate across CRYPTO + OVERALL, ALL + MONTH (yields ~2000 unique wallets)
- [ ] `data_api.py`: Profile enricher — given wallet, fetch positions + activity + closed-positions + value + trades
- [ ] `data_api.py`: Holders scanner — for each tracked crypto market, fetch top 100 holders
- [ ] `drawdown.py`: Equity curve from closed positions → max_dd, duration, recovery_factor, calmar, dd_vol, classification
- [ ] `red_flags.py`: All 7 red flag detectors from Stage 3
- [ ] `crawler.py`: Main orchestrator:
  1. Crawl leaderboard → seed list
  2. Crawl holders → additional seeds
  3. Dedup (lowercase normalize, skip already-seen)
  4. For each candidate: fetch profile → extract features → classify → score → flag
  5. Rank by composite score
  6. Publish to Dragonfly
- [ ] `crawler_output.py`: Push results to Dragonfly keys:
  - `crank:crawler:candidates` — JSON array of scored candidates (2h TTL)
  - `crank:crawler:pipeline_status` — JSON object with scan metadata (2h TTL)
  - `PUBLISH crank:crawler:updated` — notification for Crank to re-read
- [ ] `crawler_config.py`: Config class with all thresholds, loaded from `config.toml` or env vars
- [ ] CLI entry point: `python -m mentat.polymarket.crawler` (runnable via systemd timer or cron)
- [ ] Integrate existing scoring modules:
  - `leader_features.py` → 20+ features per candidate
  - `classifier.py` → strategy family classification
  - `temporal_arb.py` → copy survivability curve
  - `edge.py` → edge estimation (requires fair value; use market price at trade time + spread as proxy)
  - `leader_quality.py` → composite quality score (0-100)

### Phase 2: Mentat — Subgraph Integration (deferred)
**New file**: `src/mentat/polymarket/subgraph.py`

- [ ] GraphQL client for The Graph Network / Goldsky subgraphs
- [ ] Query: top OrderFilled takers by volume in crypto markets (last 90 days)
- [ ] Query: wallets with positions across >=3 crypto markets
- [ ] Query: Goldsky PnL subgraph for wallet-level realized PnL
- [ ] Cross-reference with leaderboard results, add net-new wallets to discovery queue
- [ ] Config: `subgraph_enabled: bool` (default false — requires Graph API key)

### Phase 3: Crank — Consumer + REST Layer
**New file**: `src/prediction/polymarket/wallet_intel/crawler_consumer.rs`
**Modify**: `src/server/handlers/polymarket.rs`
**Modify**: `src/server/init/background_tasks.rs`
**Modify**: `src/server/router.rs`

- [ ] Dragonfly consumer: read `crank:crawler:candidates` and `crank:crawler:pipeline_status` keys
- [ ] Subscribe to `crank:crawler:updated` channel (or poll every 30s)
- [ ] Deserialize candidates into `CrawlerCandidate` struct
- [ ] Apply fast gate filter (Crank-side validation of Mentat's scores — defense in depth)
- [ ] Merge with existing WalletIntelService state (pinned/watched/selected leaders)
- [ ] New REST handler: `GET /api/v1/copy/leaders/crawler` → `LeaderCrawlerResponse`
  - Pipeline status, filter criteria, candidates list, red flag summary
  - Maps directly to the existing `LeaderCrawlerResponse` type in crank-control
- [ ] New REST handler: `POST /api/v1/copy/leaders/crawler/scan` → trigger Mentat scan
  - Publishes `PUBLISH crank:crawler:trigger_scan` to Dragonfly
  - Mentat can subscribe to this to support on-demand scans
- [ ] New REST handler: `GET /api/v1/copy/leaders/crawler/candidate/{wallet}` → deep profile
- [ ] Background task: spawn `crawler_consumer_loop` in `background_tasks.rs`
  - Subscribes to update notifications
  - Refreshes local cache of candidates
  - Runs auto-demote check (no trades in 7d → watched)

### Phase 4: Crank — Scoring Bridge (gate-only fast path)
**Modify**: `src/prediction/polymarket/wallet_intel/scoring.rs`

- [ ] Expand `LeaderScoreSnapshot` with fields from Mentat's output:
  - `red_flags: Vec<String>`
  - `drawdown_classification: String` (clean/moderate/volatile)
  - `quality_grade: String` (A/B/C/D/F)
  - `recommendation: String` (strong_copy/copy/monitor/avoid)
  - `temporal_classification: String` (robust/copyable/latency_arb)
  - `strategy_family: String` (directional/breakout/mean_reversion/barrier_range)
  - `calmar_ratio: f64`
  - `recovery_factor: f64`
  - `max_drawdown_pct: f64`
  - `copy_survivability_at_5: f64`
- [ ] Keep existing gate filter as fast-path sanity check
- [ ] When Mentat scores are available, prefer Mentat's composite score; fall back to existing heuristic scoring when Mentat data is stale (>4h)

### Phase 5: Frontend Integration (crank-control)
**Already wired**: `useCopyLeaderCrawler.ts`, `CopyLeaderCrawlerCard.tsx`, types in `copytrade.ts`

- [ ] Expand `LeaderCrawlerCandidate` type with new fields:
  - `calmar_ratio`, `recovery_factor`, `max_drawdown_pct`
  - `quality_grade`, `recommendation`, `strategy_family`
  - `copy_survivability`, `temporal_classification`
  - `first_trade_date`, `last_trade_date`
  - `median_market_liquidity`, `crypto_weight_pct`
  - `spread_bot_suspect: boolean`
- [ ] Expand `LeaderCrawlerResponse.pipeline` with: `scan_duration_secs`, `candidates_total`, `next_scan_at`
- [ ] Add candidate detail drawer: click a row → show equity curve, trade history, position breakdown, red flags detail, strategy family, temporal arb curve
- [ ] Add "Run Scan Now" button wired to `POST /api/v1/copy/leaders/crawler/scan`
- [ ] Add filter controls: category, min PnL, min win rate, min track record, strategy family
- [ ] Show spread bot candidates with amber warning badge instead of red (reviewable, not auto-rejected)
- [ ] Quality grade badge (A/B/C/D/F) with color coding in candidate row
- [ ] Temporal classification badge (robust/copyable/latency_arb)

---

## Dragonfly Contract (Mentat → Crank)

### Key: `crank:crawler:candidates`
```json
[
  {
    "wallet": "0xabc...",
    "handle": "cryptowhale",
    "pnl_usd": 85000.0,
    "win_rate": 0.74,
    "total_trades": 156,
    "active_positions": 8,
    "track_record_months": 5,
    "drawdown_quality": "clean",
    "max_drawdown_pct": 0.12,
    "recovery_factor": 4.2,
    "calmar_ratio": 3.8,
    "niche_focus": "crypto",
    "crypto_weight_pct": 0.92,
    "strategy_family": "directional",
    "quality_grade": "A",
    "quality_score": 82.5,
    "recommendation": "strong_copy",
    "temporal_classification": "robust",
    "copy_survivability_at_5": 0.85,
    "red_flags": [],
    "status": "passing",
    "first_trade_ts_ms": 1700000000000,
    "last_trade_ts_ms": 1710500000000,
    "median_market_liquidity_usd": 125000.0,
    "spread_bot_suspect": false
  }
]
```

### Key: `crank:crawler:pipeline_status`
```json
{
  "status": "idle",
  "last_scan_at": "2026-03-15T14:30:00Z",
  "scan_duration_secs": 342,
  "candidates_evaluated": 847,
  "candidates_passing": 23,
  "candidates_flagged": 12,
  "candidates_filtered": 812,
  "scan_source": "leaderboard+holders",
  "next_scan_at": "2026-03-15T15:30:00Z",
  "red_flag_summary": {
    "spread_farmers": 8,
    "event_driven": 15,
    "illiquid_markets": 42,
    "volatile_drawdown": 7
  },
  "criteria": {
    "pnl_min_usd": 15000,
    "pnl_max_usd": 400000,
    "win_rate_min": 0.70,
    "min_trades": 20,
    "min_active_positions": 2,
    "min_track_record_months": 2,
    "niche": "crypto"
  }
}
```

TTL: 7200s (2 hours). If Mentat fails or is offline, Crank serves stale data until TTL expires, then reports "crawler offline" in the UI.

---

## Additional Features That Make This Significantly More Effective

### 1. Correlation-Based Diversification Guard
Before adding a new leader, compute pairwise correlation of their trade history against existing leaders. Reject if correlation > 0.8 with any active leader (you'd just be copying the same signal twice).
- **Where**: Mentat computes pairwise correlation matrix; Crank reads it
- **Already scaffolded**: `useCopyPageLeaderInsights.ts` has `cosineSimilarity`, `buildLeaderCorrelationUrl`

### 2. Market Liquidity Pre-filter
For each candidate, fetch the order book depth of their active positions. If your intended copy size would consume > 5% of visible liquidity on any market, flag it. You become their exit liquidity.
- **Where**: Mentat fetches book depth via CLOB REST during enrichment phase
- **Data source**: `GET https://clob.polymarket.com/book?token_id={id}` (already integrated in Crank)

### 3. Style Drift Detection
Track the evolution of a leader's trading pattern over time. If their last-30-day niche focus diverges from their 90-day average, flag as "drifting" — they may be entering unfamiliar territory.
- **Where**: Mentat runs `classifier.py` on 30d window vs 90d window, compares families
- **Already in Mentat**: `classifier.py` classifies strategy families (directional, breakout, mean_reversion, barrier_range)

### 4. Copy Delay Survivability
Mentat's `temporal_arb.py` already computes EV decay at copy delays of 2, 5, 10 steps. If a leader's edge evaporates at delay=2, they're a latency arb — not copyable at our execution speed.
- **Where**: Mentat, already implemented — just needs to be wired into the crawler output
- **Classification**: robust (decay_at_5 < 0.2), copyable (decay_at_5 < 0.5), latency_arb (decay_at_5 >= 0.5)

### 5. Active Position Monitoring
After a leader is pinned, continuously monitor their position changes. If they close all positions or go dormant for 7 days, auto-demote from `selected` to `watched` with a notification.
- **Where**: Crank, already exists — `refresh_watchlist` runs on `backfill_interval_secs` (20s default)
- **Enhancement**: Add dormancy detection + auto-demote logic

### 6. Wallet Cluster Detection
Some traders split activity across multiple wallets. Use on-chain deposit patterns (same funding source) to cluster related wallets. Treat the cluster as one leader for correlation and diversification checks.
- **Where**: Mentat (subgraph phase) — query funding transactions, cluster by common depositors
- **Deferred**: Phase 2 (subgraph integration)

---

## What We're NOT Building (Scope Limits)

- **No scraping polymarketanalytics.com** — their data comes from the same Polymarket Data API we're calling directly. No added value, adds fragility.
- **No politics/sports/weather crawling yet** — crypto niche first. Expand `discovery_categories` config later.
- **No automated pinning** — crawler surfaces candidates, human decides to pin. Reduces risk of copying a spread bot that slipped through.
- **No Mentat REST server** — Mentat writes to Dragonfly, Crank reads from Dragonfly. No new HTTP surface.

---

## Deployment

### Mentat crawler
- Runs as `python -m mentat.polymarket.crawler`
- Triggered by systemd timer (hourly) or cron
- Requires: Dragonfly connection (same instance as Crank), network access to `data-api.polymarket.com`
- Config: `mentat/config.toml` → `[crawler]` section, or env vars
- Logs: structured JSON to stdout (systemd journal captures)

### Crank consumer
- New background task spawned on server startup
- Subscribes to `crank:crawler:updated` Dragonfly channel
- Falls back to 30s polling if pub/sub unavailable
- Config: `crank/config.toml` → `[polymarket_wallet_intel]` → `crawler_consumer_enabled: bool`

---

## Testing Plan

### Mentat
- [ ] Unit tests for `data_api.py`: mock HTTP responses, verify pagination, rate limiting, retry
- [ ] Unit tests for `drawdown.py`: known equity curves → expected max_dd, calmar, recovery_factor, classification
- [ ] Unit tests for `red_flags.py`: known trader profiles → expected flags
- [ ] Unit tests for `crawler.py`: mock data_api → full pipeline → verify candidate ranking + output schema
- [ ] Integration test: run against live Data API with `limit=1` for 1 page of leaderboard results

### Crank
- [ ] Unit tests for `crawler_consumer.rs`: mock Dragonfly reads → verify deserialization, gate filtering, merge with existing state
- [ ] Unit tests for REST handler: mock consumer state → verify response matches `LeaderCrawlerResponse` schema
- [ ] Integration test: write mock candidates to Dragonfly → verify REST endpoint returns them

### crank-control
- [ ] Unit tests for expanded `LeaderCrawlerCandidate` type normalization
- [ ] Component test for `CopyLeaderCrawlerCard` with new fields rendered correctly

---

## Risk & Mitigations

| Risk | Mitigation |
|------|------------|
| Data API rate limiting | Token bucket (10 req/sec), exponential backoff, 15min cache per wallet |
| Mentat crawler failure | Crank serves stale Dragonfly data (2h TTL); UI shows "last scan: Xh ago" |
| Dragonfly unavailable | Crank falls back to in-memory last-known-good cache |
| Stale closed-positions | Force-refresh on demand; Mentat re-fetches every crawler cycle |
| Polymarket API changes | Defensive parsing with fallback field names (pattern from backfill.rs) |
| Spread bot false negatives | Multiple detection signals (win rate + frequency + position sizing + wash trading) |
| Discovery volume overwhelms scoring | Process candidates in priority order (highest PnL first), cap at 200 per cycle |
| Mentat/Crank schema drift | Dragonfly JSON contract documented above; version field in pipeline_status |
