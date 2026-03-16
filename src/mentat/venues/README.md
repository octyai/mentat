# Venue Adapter Guide

This directory contains venue adapters for prediction/forecasting platforms. Each adapter normalizes venue-specific data into Mentat's standard `NormalizedTrade` format.

## Registered Venues

| Venue | Module | Type | Capabilities |
|-------|--------|------|-------------|
| Polymarket | `polymarket.py` | Trading | trades, leader_profiles, order_book, api_live |
| Kalshi | `kalshi.py` | Trading | trades, leader_profiles, api_live |
| Manifold Markets | `manifold.py` | Trading (play-money) | trades, leader_profiles, api_live |
| Metaculus | `metaculus.py` | Forecasting | predictions, api_live |

## Adding a New Adapter

### Checklist

1. **Create client module** (`venues/{name}_client.py`)
   - HTTP client with rate limiting (`_rate_limit()` method)
   - Auth from env var (`MENTAT_{NAME}_API_KEY`)
   - Base URL from env var or default constant

2. **Create adapter module** (`venues/{name}.py`)
   - Subclass `VenueAdapter` from `venues/base.py`
   - Implement required abstract methods:
     - `venue_name` property → str
     - `get_fee_schedule()` → `FeeSchedule`
     - `normalize_trades(raw_trades)` → `list[NormalizedTrade]`
     - `get_market_info(market_id)` → dict
   - Override `capabilities` property → `set[str]`
   - Default config with `VenueConfig` when `config=None`

3. **Register in `registry.py`**
   - Add import + `register_venue()` call in `_register_builtins()`

4. **Write tests** (`tests/test_{name}_adapter.py`)
   - Client instantiation and config
   - Adapter venue_name and capabilities
   - Fee schedule values
   - Normalize: buy, sell, empty, missing fields, edge cases
   - DataFrame conversion (sorted by timestamp)
   - Market info
   - `to_dict()` includes capabilities
   - Bundle integration test (if applicable)

5. **Update docs**
   - Add to this README's venue table
   - Add API endpoints to `docs/API_CONTRACT.md` if new routes added

### NormalizedTrade Schema

```python
@dataclass
class NormalizedTrade:
    event_ts_ms: int    # Unix timestamp in milliseconds
    side: str           # "buy" or "sell"
    price: float        # Probability/price (0-1 for prediction markets)
    size: float         # Trade size (contracts, mana, etc.)
    market_id: str      # Venue-specific market identifier
    venue: str          # Venue name (matches adapter.venue_name)
    raw: dict           # Original venue data (preserved for debugging)
```

### Capability Flags

- `trades` — venue supports trade/bet data
- `predictions` — venue provides forecasting predictions (not trades)
- `leader_profiles` — venue exposes user/leader profile data
- `order_book` — venue has order book data
- `api_live` — venue has a live API (vs. static data only)

### Non-Trading Venues

For forecasting platforms (like Metaculus) that don't have real trades, map predictions into the `NormalizedTrade` schema using directional signals. For example, Metaculus maps predictions above the community median as "buy" and below as "sell". These venues should have `{"predictions", "api_live"}` capabilities (not `"trades"`).
