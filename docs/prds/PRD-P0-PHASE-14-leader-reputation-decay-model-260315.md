# PRD: Leader Reputation & Decay Model

**ID:** M-PRD-123
**Priority:** P0
**Phase scope:** Phase 14 — Track B
**Status:** Pending
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

`LeaderQualityScore` (`src/mentat/polymarket/leader_quality.py`) produces a point-in-time composite score from edge, classification confidence, temporal robustness, win rate, and risk profile. This score is recomputed on demand via `POST /api/polymarket/analyze` but carries no memory of past performance. A leader whose edge decayed over 3 weeks looks identical to one who never had edge.

The drift monitor (`src/mentat/polymarket/monitor.py`) detects acute events (edge decay below threshold, inactivity > 24h) but does not model gradual reputation erosion. The portfolio optimizer (`src/mentat/polymarket/portfolio.py`) uses current quality scores without weighting recent performance more heavily than stale history.

This PRD adds a temporal reputation model that:
1. Maintains an exponentially weighted reputation score per leader
2. Conditions decay rates on volatility regime (faster decay in crisis)
3. Integrates live execution feedback (attribution results from M-PRD-122)
4. Provides a `reputation_score` that replaces raw `quality_score` in portfolio optimization and copy decisions

### Existing infrastructure used

- `LeaderQualityScore` (`src/mentat/polymarket/leader_quality.py`) — current point-in-time scoring
- `MonitorDB` (`src/mentat/polymarket/monitor_db.py`) — `quality_history` table with historical scores
- `CrankStateCache` (`src/mentat/api/dragonfly_subscriber.py`) — live regime state
- `ExecutionDB` (`src/mentat/execution/db.py`) — settled trade outcomes
- `PortfolioAllocation` (`src/mentat/polymarket/portfolio.py`) — consumer of quality scores

---

## Phase Scope

### Reputation model

```
reputation(t) = alpha * observation(t) + (1 - alpha) * reputation(t-1)
```

Where:
- `observation(t)` = latest quality score (0-100), optionally adjusted by attribution alpha
- `alpha` = decay rate, conditioned on regime:
  - **Calm regime:** `alpha = 0.05` (slow decay, trust history)
  - **Transition regime:** `alpha = 0.10` (moderate decay)
  - **Crisis regime:** `alpha = 0.20` (fast decay, recent data dominates)
- Initial `reputation(0)` = first quality score observed

### Observation adjustments

When execution attribution (M-PRD-122) is available, the observation incorporates live performance:

```
observation(t) = w_quality * quality_score + w_alpha * alpha_score + w_execution * execution_score
```

Where:
- `w_quality = 0.50` — base quality score
- `w_alpha = 0.30` — normalized leader alpha from attribution (0-100 scale)
- `w_execution = 0.20` — recent win rate on settled trades (0-100 scale)

When attribution is unavailable, falls back to `observation(t) = quality_score`.

### Data contracts

```python
@dataclass
class LeaderReputation:
    """Temporal reputation score for a leader."""
    leader_address: str
    reputation_score: float  # 0-100 (EWMA output)
    quality_score: float  # latest point-in-time quality
    reputation_grade: str  # A-F based on reputation_score
    trend: str  # "rising", "stable", "declining"
    trend_slope: float  # regression slope over last 7 observations
    decay_rate: float  # current alpha (regime-dependent)
    regime_at_update: str | None  # regime label used for decay rate
    n_observations: int  # total quality score observations
    last_updated: str  # ISO timestamp
    history: list[dict]  # recent reputation snapshots [{ts, score, quality, regime}]

@dataclass
class ReputationConfig:
    """Configuration for reputation decay model."""
    alpha_calm: float = 0.05
    alpha_transition: float = 0.10
    alpha_crisis: float = 0.20
    min_observations: int = 3  # before reputation diverges from quality
    history_limit: int = 90  # max snapshots retained
    trend_window: int = 7  # observations for trend slope
    w_quality: float = 0.50
    w_alpha: float = 0.30
    w_execution: float = 0.20
```

### Reputation grades

| Score Range | Grade | Meaning |
|------------|-------|---------|
| 80-100 | A | Consistently strong — high-confidence copy target |
| 65-79 | B | Solid track record — copy with normal sizing |
| 50-64 | C | Mixed signals — copy with reduced sizing |
| 35-49 | D | Declining or inconsistent — monitor only |
| 0-34 | F | Poor or insufficient history — avoid |

### Trend classification

- **Rising:** `trend_slope > 2.0` (gaining > 2 points per observation)
- **Stable:** `-2.0 <= trend_slope <= 2.0`
- **Declining:** `trend_slope < -2.0`

### SQLite schema

```sql
CREATE TABLE IF NOT EXISTS leader_reputation (
    leader_address TEXT PRIMARY KEY,
    reputation_score REAL NOT NULL,
    quality_score REAL NOT NULL,
    reputation_grade TEXT NOT NULL,
    trend TEXT NOT NULL DEFAULT 'stable',
    trend_slope REAL NOT NULL DEFAULT 0.0,
    decay_rate REAL NOT NULL,
    regime_at_update TEXT,
    n_observations INTEGER NOT NULL DEFAULT 1,
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reputation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    leader_address TEXT NOT NULL,
    reputation_score REAL NOT NULL,
    quality_score REAL NOT NULL,
    observation REAL NOT NULL,
    decay_rate REAL NOT NULL,
    regime TEXT,
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (leader_address) REFERENCES leader_reputation(leader_address)
);

CREATE INDEX IF NOT EXISTS idx_rep_hist_addr ON reputation_history(leader_address);
CREATE INDEX IF NOT EXISTS idx_rep_hist_ts ON reputation_history(recorded_at);
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/polymarket/leaders/{address}/reputation` | Current reputation score with history |
| `GET` | `/api/polymarket/leaders/reputation` | All leaders with reputation scores, sortable by `reputation_score` or `trend_slope` |
| `POST` | `/api/polymarket/leaders/{address}/reputation/update` | Force reputation update (recomputes from latest quality + attribution) |

### Integration with portfolio optimizer

`optimize_portfolio()` in `portfolio.py` currently filters on `quality_score >= min_quality`. This PRD updates it to use `reputation_score` when available, falling back to `quality_score` for leaders without sufficient reputation history (`n_observations < min_observations`).

### Integration with monitor

When `compute_leader_quality()` is called (during `POST /api/polymarket/analyze`), the reputation model is updated as a side effect: the new quality score becomes the latest observation fed into the EWMA.

---

## Non-goals

- Predicting future leader performance (reputation is descriptive, not predictive)
- Automated leader removal from portfolio (reputation informs, humans decide)
- Cross-venue reputation (each venue maintains independent reputation; cross-venue is deferred)
- Social/on-chain reputation signals (only trade-based metrics)

---

## Acceptance Criteria

- EWMA updates correctly: manual calculation matches implementation for 10+ observation sequence
- Regime-conditional decay: crisis regime produces faster reputation change than calm
- Trend slope computed via OLS on last `trend_window` observations
- Reputation persisted to SQLite and survives restart
- Portfolio optimizer uses `reputation_score` when `n_observations >= min_observations`
- API endpoints return correct JSON matching data contracts
- When Dragonfly unavailable, decay rate defaults to `alpha_transition` (middle ground)
- Reputation grade boundaries match the table above exactly
- Prometheus gauge `leader_reputation_score` per leader address

---

## Risks

| Risk | Mitigation |
|------|------------|
| EWMA is slow to react to sudden edge collapse | Crisis regime alpha = 0.20 reacts within 5 observations; monitor alerts fire independently |
| Quality score computed infrequently → stale reputation | Log warning if last observation > 48h old; surface staleness in API response |
| Attribution data (M-PRD-122) not yet available at launch | Falls back to `observation = quality_score` (w_quality = 1.0) when attribution unavailable |
| Regime misclassification causes wrong decay rate | Log regime used per update; allow manual override via config |

---

## Cross-Repo Work Items

- `[repo: crank]` Consume `reputation_score` from `GET /api/polymarket/leaders/{address}/reputation` for sizing decisions (currently uses quality_score from diagnostics)
- `[repo: crank-control]` Display reputation trend chart on leader detail page

---

## Deferred to Future Phases

The following copy-trading features are planned but deferred:
- **Cross-venue portfolio construction** — extend `portfolio.py` optimization to Kalshi + new venues
- **Live leader discovery / wallet monitoring** — automated scanning for new high-quality leaders
- **Real-time rebalancing loop** — streaming rebalance engine reacting to Dragonfly events
