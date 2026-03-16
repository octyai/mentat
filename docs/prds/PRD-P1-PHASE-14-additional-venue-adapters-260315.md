# PRD: Additional Venue Adapters

**ID:** M-PRD-124
**Priority:** P1
**Phase scope:** Phase 14 — Track C
**Status:** Pending
**Owner:** Mentat
**Date:** 2026-03-15

---

## Context

The `VenueAdapter` ABC (`src/mentat/venues/base.py`) and registry (`src/mentat/venues/registry.py`) support pluggable prediction market venues, with Polymarket and Kalshi already implemented. Extending to additional venues enables broader leader discovery, cross-venue strategy comparison, and portfolio diversification.

This PRD adds adapters for Manifold Markets and Metaculus, and establishes patterns for rapid addition of future venues.

### Existing infrastructure used

- `VenueAdapter` ABC (`src/mentat/venues/base.py`) — `venue_name`, `get_fee_schedule()`, `normalize_trades()`, `get_market_info()`, `trades_to_dataframe()`
- `VenueConfig`, `FeeSchedule`, `NormalizedTrade` (`src/mentat/venues/types.py`) — shared data contracts
- `VENUE_REGISTRY`, `register_venue()`, `get_adapter()` (`src/mentat/venues/registry.py`) — registration and factory
- `build_venue_bundle()` (`src/mentat/venues/bundle.py`) — venue-agnostic analysis pipeline
- `PolymarketAdapter` (`src/mentat/venues/polymarket.py`) — reference implementation (percentage fees)
- `KalshiAdapter` (`src/mentat/venues/kalshi.py`) — reference implementation (flat fees, cents pricing)

### Venue landscape

| Venue | Market type | Fee model | API | Trade data access |
|-------|-----------|-----------|-----|-------------------|
| **Polymarket** | Binary/multi-outcome, crypto-settled | 2% taker | REST (CLOB) | Public trades via CLOB API |
| **Kalshi** | Binary event contracts, USD-settled | $0.07/contract flat | REST | Authenticated API |
| **Manifold Markets** | Binary/multi-outcome, play money + sweepstakes | 0% (play) / varies (sweeps) | REST (public) | Public API, no auth for reads |
| **Metaculus** | Continuous probability, community forecasts | N/A (not a trading venue) | REST (public) | Public question + prediction API |

---

## Phase Scope

### Milestone 1: Manifold Markets Adapter

Manifold has a public API, binary/multi-outcome markets, and visible bet history per user — structurally similar to Polymarket. It serves as a signal source: Manifold leaders who are also active on Polymarket/Kalshi provide cross-venue calibration data.

**Fee model:** Manifold sweepstakes markets charge variable fees. Play-money markets are fee-free. The adapter normalizes both.

**Trade normalization:**

| Manifold field | NormalizedTrade field | Transform |
|----------------|----------------------|-----------|
| `createdTime` (epoch ms) | `event_ts_ms` | Direct |
| `outcome` ("YES"/"NO") | `side` | YES→"buy", NO→"sell" |
| `probBefore` / `probAfter` | `price` | `probAfter` (post-trade probability) |
| `amount` (mana or USD) | `size` | Direct |
| `contractId` | `market_id` | Direct |

**Market info:**

| Manifold field | Mapped field |
|----------------|--------------|
| `question` | `title` |
| `closeTime` | `expiry_ts` |
| `resolution` | `outcome` |
| `pool` | `liquidity` |
| `mechanism` ("cpmm-1", "cpmm-multi-1") | `market_type` |
| `totalLiquidity` | `total_liquidity` |

```python
class ManifoldAdapter(VenueAdapter):
    venue_name = "manifold"
    BASE_URL = "https://api.manifold.markets/v0"

    def get_fee_schedule(self) -> FeeSchedule:
        # Manifold sweepstakes: variable; play money: 0
        return FeeSchedule(
            taker_fee=self.config.fee_schedule.taker_fee,  # configurable
            settlement_fee=0.0,
        )

    def normalize_trades(self, raw_trades: list[dict]) -> list[NormalizedTrade]: ...
    def get_market_info(self, market_id: str) -> dict: ...
```

**New files:**
- `src/mentat/venues/manifold.py` — ManifoldAdapter
- `src/mentat/venues/manifold_client.py` — HTTP client for Manifold API (bets, markets, users)
- `tests/test_manifold_adapter.py`

### Milestone 2: Metaculus Adapter

Metaculus is not a trading venue — it's a community forecasting platform. The adapter treats Metaculus as a **signal source**: question probability distributions and community predictions provide calibration data and consensus fair values.

**Trade normalization:** Metaculus doesn't have trades. Instead, the adapter maps prediction updates to `NormalizedTrade` format for compatibility with the analysis pipeline.

| Metaculus field | NormalizedTrade field | Transform |
|-----------------|----------------------|-----------|
| Prediction timestamp | `event_ts_ms` | Epoch ms |
| Prediction direction (above/below community median) | `side` | "buy" if above median, "sell" if below |
| Community probability | `price` | Direct (0-1) |
| N/A | `size` | 1.0 (unit weight per prediction) |
| Question ID | `market_id` | Direct |

**Market info:**

| Metaculus field | Mapped field |
|-----------------|--------------|
| `title` | `title` |
| `close_time` | `expiry_ts` |
| `resolution` | `outcome` |
| `community_prediction` | `fair_value` |
| `question_type` | `market_type` |
| `number_of_forecasters` | `n_forecasters` |

```python
class MetaculusAdapter(VenueAdapter):
    venue_name = "metaculus"
    BASE_URL = "https://www.metaculus.com/api2"

    def get_fee_schedule(self) -> FeeSchedule:
        return FeeSchedule()  # no fees (not a trading venue)

    def normalize_trades(self, raw_predictions: list[dict]) -> list[NormalizedTrade]: ...
    def get_market_info(self, question_id: str) -> dict: ...
```

**New files:**
- `src/mentat/venues/metaculus.py` — MetaculusAdapter
- `src/mentat/venues/metaculus_client.py` — HTTP client for Metaculus API (questions, predictions)
- `tests/test_metaculus_adapter.py`

### Milestone 3: Venue Adapter Scaffolding & Documentation

Establish patterns for future venue additions:

- `src/mentat/venues/README.md` — adapter implementation guide with checklist:
  1. Implement `VenueAdapter` subclass
  2. Map venue-specific fields to `NormalizedTrade`
  3. Define `FeeSchedule` with venue economics
  4. Add HTTP client module (if API access needed)
  5. Register in `_register_builtins()`
  6. Add tests: normalization, fee calculation, market info
  7. Verify `build_venue_bundle()` works end-to-end

- Extend `VenueAdapter` ABC with optional capability flags:

```python
class VenueAdapter(ABC):
    # ... existing methods ...

    @property
    def capabilities(self) -> set[str]:
        """Venue capabilities for feature gating.

        Possible values:
        - "trades": venue has real trade data
        - "predictions": venue has prediction/forecast data
        - "api_live": venue supports live API queries
        - "leader_profiles": venue exposes per-user trade history
        - "order_book": venue has visible order book
        """
        return {"trades"}
```

This allows downstream code to check `if "leader_profiles" in adapter.capabilities` before attempting leader analysis on venues that don't support it.

### Registry update

`_register_builtins()` extended to register all 4 adapters:

```python
def _register_builtins() -> None:
    from mentat.venues.polymarket import PolymarketAdapter
    from mentat.venues.kalshi import KalshiAdapter
    from mentat.venues.manifold import ManifoldAdapter
    from mentat.venues.metaculus import MetaculusAdapter
    register_venue("polymarket", PolymarketAdapter)
    register_venue("kalshi", KalshiAdapter)
    register_venue("manifold", ManifoldAdapter)
    register_venue("metaculus", MetaculusAdapter)
```

---

## Non-goals

- Building full leader classification for Manifold/Metaculus (uses existing venue-agnostic pipeline via `build_venue_bundle()`)
- Live trading integration for Manifold or Metaculus (signal sources only)
- Venue-specific feature engineering (use Polymarket/Kalshi as templates if needed later)
- Cross-venue portfolio construction (deferred — see below)

---

## Acceptance Criteria

### Manifold
- `ManifoldAdapter().normalize_trades()` correctly maps all Manifold bet fields
- `ManifoldAdapter().get_fee_schedule()` returns configurable fee schedule
- `ManifoldAdapter().get_market_info()` returns market metadata (stubbed for offline, live when API key configured)
- `build_venue_bundle()` produces valid bundle for Manifold data
- Registered in `VENUE_REGISTRY`; `get_adapter("manifold")` returns working instance
- 8+ tests covering normalization, fees, market info, edge cases

### Metaculus
- `MetaculusAdapter().normalize_trades()` maps prediction updates to NormalizedTrade
- `MetaculusAdapter().get_market_info()` returns question metadata
- Adapter correctly reports `capabilities = {"predictions", "api_live"}`
- `build_venue_bundle()` produces valid bundle for Metaculus data
- Registered in `VENUE_REGISTRY`; `get_adapter("metaculus")` returns working instance
- 6+ tests covering normalization, market info, capability flags

### Scaffolding
- `capabilities` property on `VenueAdapter` ABC with default `{"trades"}`
- Polymarket and Kalshi adapters updated with correct capability sets
- `venues/README.md` documents adapter implementation checklist
- `list_venues()` returns all 4 venues with capabilities

---

## Risks

| Risk | Mitigation |
|------|------------|
| Manifold API rate limits or changes | ManifoldClient uses configurable rate_limit_rpm; adapter degrades gracefully |
| Metaculus is not a trading venue — NormalizedTrade mapping is a stretch | Document that Metaculus adapter is a signal source; `capabilities` flag prevents misuse |
| Manifold play-money vs. sweepstakes data quality differs | VenueConfig.extra["market_type_filter"] allows filtering to sweepstakes-only |
| Future venues may need fields not in NormalizedTrade | NormalizedTrade.raw preserves original payload; extend schema only if 2+ venues need the field |

---

## Cross-Repo Work Items

- `[repo: crank]` No changes needed — Crank consumes Mentat APIs, venue adapters are internal
- `[repo: crank-control]` Add Manifold/Metaculus to venue selector dropdown on analysis pages

---

## Deferred to Future Phases

The following copy-trading features are planned but deferred:
- **Cross-venue portfolio construction** — extend `portfolio.py` optimization across all registered venues
- **Live leader discovery / wallet monitoring** — automated scanning for new high-quality leaders
- **Real-time rebalancing loop** — streaming rebalance engine reacting to Dragonfly events
- **Venue-specific leader features** — Manifold-specific or Metaculus-specific feature engineering (e.g., Metaculus track record score, Manifold profit leaderboard rank)
