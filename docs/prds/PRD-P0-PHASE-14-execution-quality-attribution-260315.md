# PRD: Execution Quality Attribution

**ID:** M-PRD-122
**Priority:** P0
**Phase scope:** Phase 14 — Track A
**Status:** Pending
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Mentat tracks execution results (`ExecutionResult` via `POST /api/execution/trades`) and detects drift (live-vs-backtest ratio, prediction accuracy), but there is no decomposition of *why* PnL deviates from expectations. Operators see "performance ratio is 0.4" but cannot determine whether the cause is leader alpha decay, timing slippage, fee drag, regime mismatch, or correlation cost across the portfolio.

This PRD adds an attribution engine that decomposes settled PnL into orthogonal factors, enabling targeted remediation (e.g., increase latency budget vs. drop a leader vs. reduce position in correlated markets).

### Existing infrastructure used

- `ExecutionResult` schema (`src/mentat/execution/schema.py`) — provides `price`, `fee`, `slippage_bps`, `latency_ms`, `signal_ts_ms`, `settlement_price`, `realized_pnl`, `venue`, `market_id`
- `ExecutionDB` (`src/mentat/execution/db.py`) — `list_executions()`, `get_execution_metrics()`
- `CrankStateCache` (`src/mentat/api/dragonfly_subscriber.py`) — live regime state from Dragonfly
- `LeaderQualityScore` (`src/mentat/polymarket/leader_quality.py`) — leader-level quality context
- `PortfolioAllocation` (`src/mentat/polymarket/portfolio.py`) — portfolio weights and correlations

---

## Phase Scope

Decompose settled execution PnL into 5 attribution factors per trade, aggregate per leader and per portfolio, and expose via API endpoints.

### Attribution factors

| Factor | Definition | Source fields |
|--------|-----------|---------------|
| **Leader alpha** | PnL attributable to the leader's edge signal: `(settlement_price - fair_value_at_signal) * size * side_sign` | `settlement_price`, `signal_ts_ms`, fair value at signal time (from cached analysis) |
| **Timing slippage** | PnL lost to execution delay: `(fill_price - price_at_signal) * size * side_sign` | `price`, `signal_ts_ms`, `latency_ms` |
| **Fee drag** | Direct cost: `-fee` per trade; normalized as `fee / (price * size)` | `fee`, `price`, `size` |
| **Regime mismatch** | PnL deviation explained by executing in a different regime than the model was trained on. Binary: 0 if current regime matches training regime, else `realized_pnl - expected_pnl_for_regime` | `CrankStateCache.regime`, model metadata |
| **Correlation cost** | PnL drag from correlated positions moving against each other. Computed at portfolio level: residual after subtracting alpha + slippage + fees + regime from total PnL | Portfolio allocation weights, concurrent trade overlap |

### Data contracts

```python
@dataclass
class TradeAttribution:
    """PnL decomposition for a single settled trade."""
    trade_id: str
    leader_address: str
    venue: str
    realized_pnl: float
    leader_alpha: float
    timing_slippage: float
    fee_drag: float
    regime_mismatch: float
    correlation_cost: float  # residual
    attribution_ts: str  # ISO timestamp of computation
    regime_at_trade: str | None  # regime label at execution time
    regime_at_training: str | None  # regime model was trained under

@dataclass
class LeaderAttribution:
    """Aggregated attribution for a leader over a time window."""
    leader_address: str
    window_start_ms: int
    window_end_ms: int
    n_trades: int
    total_pnl: float
    total_alpha: float
    total_slippage: float
    total_fee_drag: float
    total_regime_mismatch: float
    total_correlation_cost: float
    alpha_pct: float  # alpha / total_pnl
    slippage_pct: float
    fee_drag_pct: float

@dataclass
class PortfolioAttribution:
    """Portfolio-level attribution across all leaders."""
    window_start_ms: int
    window_end_ms: int
    n_leaders: int
    n_trades: int
    total_pnl: float
    total_alpha: float
    total_slippage: float
    total_fee_drag: float
    total_regime_mismatch: float
    total_correlation_cost: float
    per_leader: list[LeaderAttribution]
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/execution/attribution/{trade_id}` | Single trade attribution |
| `GET` | `/api/execution/attribution/leader/{address}` | Leader-level aggregated attribution (query params: `window_days`, default 30) |
| `GET` | `/api/execution/attribution/portfolio` | Portfolio-level attribution (query params: `window_days`, default 30) |

### SQLite schema addition

```sql
CREATE TABLE IF NOT EXISTS trade_attributions (
    trade_id TEXT PRIMARY KEY,
    leader_address TEXT NOT NULL,
    venue TEXT NOT NULL,
    realized_pnl REAL NOT NULL,
    leader_alpha REAL NOT NULL,
    timing_slippage REAL NOT NULL,
    fee_drag REAL NOT NULL,
    regime_mismatch REAL NOT NULL,
    correlation_cost REAL NOT NULL,
    regime_at_trade TEXT,
    regime_at_training TEXT,
    attribution_ts TEXT NOT NULL,
    FOREIGN KEY (trade_id) REFERENCES execution_results(trade_id)
);

CREATE INDEX IF NOT EXISTS idx_attr_leader ON trade_attributions(leader_address);
CREATE INDEX IF NOT EXISTS idx_attr_ts ON trade_attributions(attribution_ts);
```

---

## Non-goals

- Real-time attribution (attribution runs on settled trades only)
- Automated remediation (attribution informs humans, does not trigger actions)
- Transaction cost analysis (TCA) beyond the 5 factors above
- Attribution for unsettled/open positions

---

## Acceptance Criteria

- Attribution computed for all settled trades with `realized_pnl IS NOT NULL`
- Sum of 5 factors equals `realized_pnl` within floating-point tolerance (1e-8)
- Leader-level aggregation correctly sums per-trade attributions
- Portfolio-level correlation cost computed as residual (guaranteed to balance)
- API endpoints return correct JSON matching data contracts
- Attribution persisted to SQLite and survives restart
- When regime data unavailable (no Dragonfly), `regime_mismatch` = 0 and `correlation_cost` absorbs residual
- Prometheus counter `attribution_computed_total` incremented per trade

---

## Risks

| Risk | Mitigation |
|------|------------|
| Fair value at signal time not available for historical trades | Use cached analysis if available; fall back to fill price (alpha = 0, slippage absorbs) |
| Regime state not persisted per-trade (only latest in CrankStateCache) | Record regime snapshot at trade ingestion time in execution_results; add `regime_label` column |
| Correlation cost is a residual — can be large if other factors are noisy | Document as residual; flag if |correlation_cost| > 50% of total PnL |
| Attribution math on trades with zero realized_pnl | Skip attribution for trades where settlement_price is NULL |

---

## Cross-Repo Work Items

- `[repo: crank]` Include `regime_label` in execution result POST payload (new optional field)
- `[repo: crank]` Include `leader_address` in execution result POST payload (currently only `strategy_id` and `model_id`)

---

## Deferred to Future Phases

The following copy-trading features are planned but deferred:
- **Cross-venue portfolio construction** — extend `portfolio.py` optimization to Kalshi + new venues
- **Live leader discovery / wallet monitoring** — automated scanning for new high-quality leaders
- **Real-time rebalancing loop** — streaming rebalance engine reacting to Dragonfly events
