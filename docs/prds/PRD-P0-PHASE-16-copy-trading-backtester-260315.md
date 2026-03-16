# PRD: Copy-Trading Portfolio Backtester

**ID:** M-PRD-129
**Priority:** P0
**Phase scope:** Phase 16 — Wave 1 (Track B)
**Status:** Complete
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

Phase 15 delivered cross-venue portfolio construction and leader discovery, enabling operators to build diversified portfolios across Polymarket, Kalshi, Manifold, and Metaculus. However, there is no quantitative validation of copy-trading strategies before live deployment. Operators cannot evaluate expected performance (Sharpe, Sortino, Calmar ratios), fee impact, quality tier effects, or venue-specific dynamics.

This PRD adds a comprehensive backtesting module that replays historical leader trades, simulates copy-trading allocations, applies quality filters and venue caps, and computes 5-factor performance attribution per leader, enabling operators to validate strategies offline before live trading.

### Existing infrastructure used

- `CopyTradingDataStore` (`src/mentat/backtest/copy_trading_data.py`) — historical leader trade records
- `PortfolioAllocation` and `CrossVenuePortfolioBuilder` (Phase 15) — portfolio optimization
- `VenueRegistry` (Phase 14) — venue fee schedules
- `LeaderQualityScore` (Phase 15) — quality metrics
- `PortfolioTracker` (Phase 16 Track C) — portfolio snapshots

---

## Phase Scope

Implement offline backtesting of copy-trading strategies with historical trade replay, allocation methods, quality filters, and performance metrics.

### Key changes

| Component | Change |
|-----------|--------|
| **copy_trading.py module** | New module `src/mentat/backtest/copy_trading.py` with LeaderTradeStream, CopyTradingBacktestConfig, CopyTradingBacktestResult dataclasses and run_copy_trading_backtest() orchestrator |
| **LeaderTradeStream** | Iterable over historical leader trades per venue, ordered by timestamp |
| **Allocation methods** | Three strategies: equal_weight (1/N), edge_weighted (allocate by leader alpha), quality_weighted (allocate by quality score) |
| **Quality filter** | Option to exclude leaders with quality_score < threshold (e.g., < 0.3) |
| **Venue caps** | Enforce max allocation per venue (e.g., 40%) during backtest |
| **Periodic rebalancing** | Rebalance portfolio at user-defined frequency (e.g., daily, weekly) |
| **Fee simulation** | Deduct venue fees per trade and per venue's fee schedule |
| **Attribution metrics** | 5-factor decomposition: leader_alpha, fee_drag, timing_slippage, correlation_cost, other |
| **Performance metrics** | Equity curve (daily), Sharpe ratio, Sortino ratio, Calmar ratio, max drawdown, win rate per leader |
| **API endpoint** | `POST /api/backtest/copy-trading` accepting config, returning results with metrics and per-leader attribution |

### Data contracts

```python
@dataclass
class LeaderTrade:
    """Single leader trade from historical data."""
    leader_address: str
    venue: str
    timestamp_ms: int
    outcome: str  # 'YES', 'NO', 'partial', or numeric
    entry_price: float
    exit_price: float  # or None if still open
    position_size: float  # notional USD
    actual_pnl: float  # realized PnL

@dataclass
class LeaderTradeStream:
    """Iterator over historical leader trades per venue."""
    def __iter__(self) -> Iterator[LeaderTrade]: ...
    def by_leader(self, leader_address: str) -> Iterator[LeaderTrade]: ...

@dataclass
class CopyTradingBacktestConfig:
    """Backtest configuration."""
    start_timestamp_ms: int
    end_timestamp_ms: int
    initial_capital: float  # e.g., 100,000 USD
    leaders: list[dict]  # [{"address": "0x...", "venue": "polymarket", "quality_score": 0.8}, ...]
    allocation_method: str  # 'equal_weight', 'edge_weighted', 'quality_weighted'
    quality_filter_threshold: float  # 0.0-1.0; exclude leaders below threshold
    max_weight_per_venue: float  # 0.4 = 40% max per venue
    max_weight_per_leader: float  # 0.15 = 15% max per leader
    rebalance_frequency_days: int  # 1=daily, 7=weekly, 30=monthly
    include_slippage: bool  # default: True

@dataclass
class LeaderAttribution:
    """5-factor performance breakdown per leader."""
    leader_address: str
    venue: str
    leader_alpha: float  # realized alpha (vs. market)
    fee_drag: float  # cumulative fees paid
    timing_slippage: float  # entry/exit timing cost
    correlation_cost: float  # diversification benefit/loss
    other: float  # residual
    total_pnl: float
    num_trades: int
    win_rate: float  # 0.0-1.0

@dataclass
class CopyTradingBacktestResult:
    """Backtest results."""
    config: CopyTradingBacktestConfig
    equity_curve: dict[int, float]  # timestamp_ms -> portfolio_value_usd
    total_return: float  # final_value / initial_capital - 1
    annualized_return: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    max_drawdown: float
    winning_trades: int
    losing_trades: int
    win_rate: float
    per_leader_attribution: dict[str, LeaderAttribution]
    rebalance_events: list[dict]  # timestamp, weights, reason
    backtest_duration_ms: int
```

### API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/backtest/copy-trading` | Request body: `CopyTradingBacktestConfig` JSON → returns `CopyTradingBacktestResult` JSON |

### Allocation methods

1. **equal_weight**: Allocate 1/N to each leader (baseline)
2. **edge_weighted**: Allocate proportionally to leader edge_bps (higher alpha → larger position)
3. **quality_weighted**: Allocate proportionally to quality_score (higher reputation → larger position)

### Quality filter

If `quality_filter_threshold > 0.0`, exclude leaders with `quality_score < threshold` from allocation and trade simulation.

### Performance metrics

- **Sharpe ratio**: E(R) / σ(R) — risk-adjusted return
- **Sortino ratio**: E(R) / σ(downside) — penalizes downside volatility only
- **Calmar ratio**: E(R) / max_drawdown — return per unit max drawdown
- **Max drawdown**: largest cumulative decline from peak to trough

### Attribution 5-factors

For each leader, decompose total PnL:
1. **leader_alpha**: Realized leader skill (vs. market baseline)
2. **fee_drag**: Cumulative fees deducted from position
3. **timing_slippage**: Entry/exit price vs. mid-market slippage
4. **correlation_cost**: Diversification benefit or loss vs. portfolio
5. **other**: Residual unexplained

---

## Non-goals

- Sentiment-based allocation weighting (edge_bps only)
- Leverage or short positions
- Multiple currency pairs (USD only)
- Optimized position entry/exit (use historical fills as-is)
- ML-based slippage modeling (use fixed % per venue)

---

## Acceptance Criteria

- `LeaderTradeStream` iterates over historical trades ordered by timestamp
- `CopyTradingBacktestConfig` accepts leaders with venue and quality score
- Three allocation methods (equal_weight, edge_weighted, quality_weighted) implemented and tested
- Quality filter excludes leaders below threshold; zero trades for filtered leaders
- Venue caps enforced: no venue exceeds max_weight_per_venue during backtest
- Periodic rebalancing works: portfolio rebalanced at user-defined frequency
- Fee simulation applied: fees deducted per venue's fee schedule
- Equity curve computed daily; persists all portfolio values
- Sharpe, Sortino, Calmar ratios computed correctly
- Max drawdown calculated correctly
- 5-factor attribution computed per leader; sums to total PnL
- Win rate computed per leader and portfolio
- `POST /api/backtest/copy-trading` endpoint accepts config, returns results JSON
- Backtest completes in <5 seconds for 1-year backtest with 50 leaders
- Unit tests cover: allocation methods, quality filter, venue caps, fee simulation, metrics, attribution
- Integration tests cover: end-to-end backtest with realistic leader data; API endpoint

---

## Risks

| Risk | Mitigation |
|------|------------|
| Historical trade data incomplete or biased | Document data source; flag gaps in data with warning; document survivorship bias |
| Fee schedules changed during backtest period | Use historical fee schedules if available; fall back to current schedule with warning |
| Allocation exceeds max constraints during rebalance | Implement constraint solver; if infeasible, drop lowest-quality leaders until feasible |
| Slippage assumptions unrealistic | Use venue-specific historical slippage estimates; document assumptions |
| Sharpe/Sortino undefined with zero volatility | Cap ratio at ±999 if std dev < 0.0001; document edge case |

---

## Cross-Repo Work Items

None — copy-trading backtester is internal to Mentat.

---

## Dependencies

- Phase 15 (Cross-Venue Portfolio): CrossVenuePortfolioBuilder for allocation
- Phase 14 (Leader Reputation): LeaderQualityScore for quality weighting
- Phase 14 (Venue Adapters): VenueRegistry for fee schedules
