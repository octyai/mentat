# PRD: Portfolio Performance Tracker

**ID:** M-PRD-130
**Priority:** P1
**Phase scope:** Phase 16 — Wave 2 (Track C)
**Status:** Complete
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Mentat's rebalancing reactor and portfolio optimizer execute automatically, but there is no centralized tracking of portfolio evolution over time. Operators cannot inspect historical portfolio states, weight stability metrics, or performance vs. prior snapshots. Audit trails exist for individual rebalance decisions (Phase 15), but aggregated portfolio history is missing.

This PRD adds a persistent portfolio state tracker that records snapshots on optimize/rebalance events, computes weight stability, and exposes historical performance data via REST APIs, enabling operators to audit portfolio evolution and validate allocation decisions.

### Existing infrastructure used

- `RebalancingReactor` (Phase 15) — publishes REBALANCE_EXECUTED events
- `PortfolioOptimizer` (Phase 15) — publishes OPTIMIZE_COMPLETED events
- `CrankStateCache` (Phase 12) — current volatility/regime context
- `SQLite` — persistent storage for snapshots

---

## Phase Scope

Track portfolio state snapshots over time with historical performance APIs.

### Key changes

| Component | Change |
|-----------|--------|
| **portfolio_tracker.py module** | New module `src/mentat/polymarket/portfolio_tracker.py` with PortfolioSnapshot, PortfolioPerformance dataclasses and PortfolioTracker class |
| **PortfolioTracker** | Singleton listening to OPTIMIZE_COMPLETED and REBALANCE_EXECUTED events; records snapshots to SQLite |
| **PortfolioSnapshot** | Captures timestamp, weights, total_value_usd, volatility, regime, trigger (optimize/rebalance) |
| **Weight stability metrics** | Compute delta from prior snapshot: avg weight change, max weight change per leader, turnover % |
| **SQLite schema** | New table `portfolio_snapshots` with full snapshot JSON, derived metrics |
| **API endpoints** | `GET /api/portfolio/history` (list snapshots with pagination); `GET /api/portfolio/performance` (aggregated metrics over time range) |
| **Prometheus metrics** | `mentat_portfolio_weight_stability` gauge, `mentat_portfolio_turnover` histogram |

### Data contracts

```python
@dataclass
class PortfolioSnapshot:
    """Single portfolio state at a point in time."""
    snapshot_id: str  # unique ID
    timestamp_ms: int
    total_value_usd: float
    weights: dict[str, float]  # leader_address -> weight
    venue_weights: dict[str, float]  # venue -> weight
    portfolio_volatility: float
    portfolio_sharpe: float  # if available
    regime: str  # 'low_vol', 'high_vol', 'transition', 'unknown'
    trigger: str  # 'optimize', 'rebalance', 'manual'
    trigger_reason: str  # e.g. 'regime_change', 'drift_alert', 'user_initiated'

@dataclass
class WeightStability:
    """Change metrics vs. prior snapshot."""
    avg_weight_delta: float  # mean absolute change
    max_weight_delta: float  # max single-leader change
    turnover_pct: float  # sum of |delta| / 2 (accounts for buys and sells)
    leaders_added: int
    leaders_removed: int

@dataclass
class PortfolioPerformance:
    """Aggregated performance over time range."""
    start_timestamp_ms: int
    end_timestamp_ms: int
    num_snapshots: int
    avg_total_value_usd: float
    avg_volatility: float
    avg_portfolio_sharpe: float
    total_rebalances: int
    avg_rebalance_turnover: float
    weight_stability_trend: list[dict]  # timestamp, stability score 0.0-1.0
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/portfolio/history?limit=100&offset=0` | List portfolio snapshots paginated; returns `list[PortfolioSnapshot]` |
| `GET` | `/api/portfolio/performance?start_ms=<>&end_ms=<>` | Aggregated performance over time range; returns `PortfolioPerformance` |

### SQLite schema

```sql
CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    timestamp_ms INTEGER NOT NULL,
    total_value_usd REAL NOT NULL,
    weights_json TEXT NOT NULL,  -- serialized dict[str, float]
    venue_weights_json TEXT NOT NULL,
    portfolio_volatility REAL,
    portfolio_sharpe REAL,
    regime TEXT,
    trigger TEXT NOT NULL,  -- 'optimize', 'rebalance', 'manual'
    trigger_reason TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snapshots_ts ON portfolio_snapshots(timestamp_ms DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_trigger ON portfolio_snapshots(trigger);

CREATE TABLE IF NOT EXISTS portfolio_weight_stability (
    stability_id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    prior_snapshot_id TEXT,  -- null if first snapshot
    avg_weight_delta REAL,
    max_weight_delta REAL,
    turnover_pct REAL,
    leaders_added INTEGER,
    leaders_removed INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES portfolio_snapshots(snapshot_id)
);
CREATE INDEX IF NOT EXISTS idx_stability_snap ON portfolio_weight_stability(snapshot_id);
```

### Event listeners

PortfolioTracker subscribes to:
- `OPTIMIZE_COMPLETED` from `CrossVenuePortfolioBuilder`
- `REBALANCE_EXECUTED` from `RebalancingReactor`

On event:
1. Fetch current portfolio state
2. Compute weight stability vs. prior snapshot
3. Record PortfolioSnapshot to SQLite
4. Update Prometheus gauge/histogram

### Weight stability scoring

Compute weight stability score (0.0-1.0) for each snapshot:
- `stability_score = 1.0 - min(turnover_pct, 0.5) / 0.5` — 0 = 50%+ turnover, 1.0 = 0% turnover
- Higher score = more stable portfolio

---

## Non-goals

- Real-time portfolio value tracking (snapshots only on optimize/rebalance)
- Performance attribution vs. benchmark (attribution is per-leader, Phase 16 Track B)
- Stress testing or scenario analysis (backtesting only)
- Asset allocation recommendations (optimization only)

---

## Acceptance Criteria

- PortfolioTracker singleton listens to OPTIMIZE_COMPLETED and REBALANCE_EXECUTED events
- PortfolioSnapshot captured with all fields (weights, volatility, regime, trigger, reason)
- Weight stability computed correctly: avg_weight_delta, max_weight_delta, turnover_pct
- Leaders added/removed counted correctly vs. prior snapshot
- PortfolioSnapshots persisted to SQLite; survive restart
- `GET /api/portfolio/history?limit=100&offset=0` returns paginated snapshots in reverse chronological order
- `GET /api/portfolio/performance?start_ms=<>&end_ms=<>` returns aggregated metrics for time range
- Prometheus gauge `mentat_portfolio_weight_stability` exported (latest stability score)
- Prometheus histogram `mentat_portfolio_turnover` tracks rebalance turnover
- Weight stability trend computed: list of (timestamp, score) for performance endpoint
- Unit tests cover: snapshot capture, stability computation, persistence, API serialization
- Integration tests cover: event listener registration, end-to-end snapshot flow, query accuracy

---

## Risks

| Risk | Mitigation |
|------|------------|
| Portfolio snapshot data incomplete if event lost | Use durable event queue (Dragonfly persists); add fallback periodic snapshots every 6 hours |
| Weight stability metric dominated by large single-leader changes | Document metric; add breakout metrics for leaders > 5% allocation |
| Database bloat from frequent snapshots | Implement retention policy: keep all snapshots for 30 days, then archive to separate table |
| Performance endpoint slow with millions of snapshots | Add aggregation table for daily/weekly/monthly summaries; query that instead |

---

## Cross-Repo Work Items

None — portfolio tracker is internal to Mentat.

---

## Dependencies

- Phase 15 (Rebalancing Reactor): REBALANCE_EXECUTED events
- Phase 15 (Cross-Venue Portfolio): OPTIMIZE_COMPLETED events
- Phase 12 (Event Bus): DragonflyMessageBus for event listeners
