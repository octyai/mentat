# PRD (P0) — Kalshi Integration (Mentat)

**Doc ID:** M-PRD-036
**Priority:** P0
**Phase scope:** Phase 4
**Status:** Complete
**Owner:** Mentat
**Component:** `mentat` (kalshi / data + features + edge + classification)
**Feeds:** Kalshi market metadata, CSV historical trades, live order feed (via Crank KalshiWebSocket)
**Last updated:** 2026-03-03

---

## 1. Problem statement

Phase 3 established live drift monitoring for Polymarket leaders. However, Mentat's leader analysis and bundle pipeline currently cover only **Polymarket**. Kalshi represents a parallel, high-volume prediction market with:

1. **Different market mechanics**: binary events (yes/no), flat $0.07/contract trading fee (vs. Polymarket's percentage fee).
2. **Different leader behaviors**: category specialists (focus on specific event domains), late scalpers (enter near resolution), liquidity providers (tight bid-ask).
3. **Different feature dynamics**: event expiry, settlement imminence, thin-market depth, settlement bias.

Without Kalshi support, Mentat cannot:

- Analyze Kalshi leaders or detect strategy families on that venue.
- Compare edge and efficiency across venues (Polymarket vs. Kalshi).
- Build cross-venue leader portfolios.
- Detect when a leader has shifted from Polymarket to Kalshi or trade both venues.

---

## 2. Goals

### 2.1 Phase 4 goals (this PRD)

1. **[P0]** Kalshi data loader: `KalshiMarketMeta` dataclass + `load_kalshi_market_meta()` (market definitions).
2. **[P0]** Kalshi CSV normalization + trade ingestion: `normalize_kalshi_csv()`, `load_kalshi_trades()` with flat-fee ($0.07) cost model and price normalization (cents → 0-1).
3. **[P0]** Kalshi feature engineering: `compute_kalshi_features()` with 12 domain-specific features (expiry proximity, decay acceleration, fee-as-%-of-price, implied probability, mid distance, category encoding, settlement imminence, category match, resolution accuracy, timing edge, fee efficiency, trade intensity).
4. **[P0]** Kalshi edge model: flat-fee per-contract model; `compute_kalshi_edge()`, `compute_kalshi_trade_edges()`, `kalshi_edge_summary()`.
5. **[P0]** Fair value estimation: `estimate_kalshi_fair_prob()` with thin-market bias correction and late-expiry mean-reversion.
6. **[P0]** Kalshi leader classification: 4 strategy families — `event_predictor` (high resolution accuracy), `late_scalper` (enter near resolution, tight spreads), `liquidity_provider` (consistent market-making), `category_specialist` (domain expertise).
7. **[P0]** Leader feature computation: `compute_kalshi_leader_features()` deriving category specialization, resolution accuracy, timing edge, fee efficiency from historical trades.
8. **[P0]** Leader classifier: `classify_kalshi_leader()` + `KalshiClassificationResult` (primary family, confidence, family scores).
9. **[P0]** End-to-end bundle pipeline: `build_kalshi_bundle()`, `generate_kalshi_edge_report()`.
10. **[P0]** Cross-venue strategy comparison: `compare_venue_strategies()` + `VenueComparisonResult` (Sharpe, fee drag, family consistency).
11. **[P0]** KalshiClient httpx implementation: `KalshiClient._request()` with connection pooling.
12. **[P0]** API endpoints: `POST /api/kalshi/bundle`, update `GET /api/venues`.

### 2.2 Non-goals

- Real-time Kalshi order routing (Crank's responsibility; Mentat provides offline analysis only).
- Live Kalshi monitoring in this phase (Phase 4a scope; monitoring added in Phase 4b with drift detectors analogous to Phase 3).
- Kalshi order book reconstruction (Crank owns KalshiWebSocket ingestion).
- Kalshi market-making or position management (outside Mentat scope).

---

## 3. Data requirements

### 3.1 Inputs

- **Kalshi market metadata**: market ID, event name, category, expiry timestamp, settlement procedure.
- **Historical trade CSV**: timestamp, order_id, trader_address, quantity, price (cents), side (buy/sell), implied_prob.
- **Leader trade set**: all trades by a specific trader address on Kalshi markets.

### 3.2 Outputs

- **Kalshi features per trade**: 12 numeric features capturing market structure, expiry dynamics, pricing efficiency.
- **Kalshi edge summary**: realized edge per trade, realized fee cost, net PnL, edge survival rate.
- **Leader features**: category specialization score, resolution accuracy rate, timing edge (early vs. late entry), fee efficiency (realized edge / fee cost).
- **Classification result**: primary family, confidence ∈ [0, 1], per-family score distribution.
- **Cross-venue comparison**: Sharpe ratio, max drawdown, fee drag, family consistency (family changes across venues).

---

## 4. Module design

### 4.1 Locations

- `src/mentat/kalshi/__init__.py` — exports
- `src/mentat/kalshi/loader.py` — `KalshiMarketMeta`, `load_kalshi_market_meta()`, `normalize_kalshi_csv()`, `load_kalshi_trades()`
- `src/mentat/kalshi/features.py` — `KALSHI_FEATURE_NAMES`, `compute_kalshi_features()`
- `src/mentat/kalshi/edge.py` — flat-fee edge model, `compute_kalshi_edge()`, `compute_kalshi_trade_edges()`, `kalshi_edge_summary()`
- `src/mentat/kalshi/fair_value.py` — `estimate_kalshi_fair_prob()`
- `src/mentat/kalshi/leader_features.py` — `compute_kalshi_leader_features()`
- `src/mentat/kalshi/classifier.py` — `KalshiClassificationResult`, `classify_kalshi_leader()`
- `src/mentat/kalshi/bundle.py` — `build_kalshi_bundle()`, `generate_kalshi_edge_report()`
- `src/mentat/venues/kalshi_client.py` — `KalshiClient` with httpx `_request()` impl
- `src/mentat/backtest/cross_venue.py` — `compare_venue_strategies()`, `VenueComparisonResult`

### 4.2 Modified files

- `src/mentat/export/artifact_schema.py` — add `KALSHI_EDGE` to `BundleType` enum, update `REQUIRED_FILES`
- `src/mentat/api/app.py` — add `POST /api/kalshi/bundle`, update `GET /api/venues`

### 4.3 Dataclasses

```python
@dataclass
class KalshiMarketMeta:
    market_id: str
    event_name: str
    category: str                  # "sports", "finance", "politics", "culture", "other"
    expiry_ts: str                 # ISO 8601
    settlement_ts: str             # ISO 8601
    yes_price: float               # latest yes price (0–100 cents)
    no_price: float                # latest no price (0–100 cents)
    volume_usd: float              # total volume in USD

@dataclass
class KalshiClassificationResult:
    leader_address: str
    primary_family: Literal["event_predictor", "late_scalper", "liquidity_provider", "category_specialist"]
    confidence: float              # [0, 1]
    family_scores: dict[str, float]  # "event_predictor" -> score, etc.
    num_trades: int
    num_markets: int
    avg_edge_per_trade: float
    fee_efficiency: float          # realized edge / fee cost

@dataclass
class VenueComparisonResult:
    leader_address: str
    polymarket_family: str | None
    kalshi_family: str | None
    polymarket_sharpe: float | None
    kalshi_sharpe: float | None
    polymarket_fee_drag: float | None
    kalshi_fee_drag: float | None
    family_consistency: bool       # same family across venues?
    markets_analyzed: int
```

### 4.4 KALSHI_FEATURE_NAMES

```python
KALSHI_FEATURE_NAMES = [
    "expiry_proximity",            # hours until market expiry
    "decay_acceleration",          # d/dt of decay (accel of time decay)
    "fee_as_pct_of_price",         # 0.07 / (price_in_cents/100)
    "implied_probability",         # yes_price / 100
    "mid_distance",                # |trade_price - mid| / mid
    "category_encoding",           # one-hot or ordinal: sports=0, finance=1, ...
    "settlement_imminence",        # hours until settlement
    "category_match",              # 1 if leader's trades in this category, else decay
    "resolution_accuracy_rate",    # historical % of resolution-correct predictions
    "timing_edge",                 # entry position: -1 (very early) to +1 (very late)
    "fee_efficiency_percentile",   # leader's fee efficiency vs. venue cohort
    "trade_intensity",             # trades per hour in this market
]
```

### 4.5 KalshiClient

```python
class KalshiClient:
    def __init__(self, base_url: str = "https://api.kalshi.com/trade-api/v2", timeout_s: float = 30.0)
    async def _request(self, method: str, endpoint: str, params: dict | None = None, json_body: dict | None = None) -> dict
    async def get_markets(self, filters: dict | None = None) -> list[KalshiMarketMeta]
    async def get_market(self, market_id: str) -> KalshiMarketMeta
    async def get_trades(self, market_id: str, limit: int = 1000) -> list[dict]
```

---

## 5. Feature engineering logic

### 5.1 Kalshi features (12)

**expiry_proximity**: `(expiry_ts - trade_ts).total_seconds() / 3600` (hours).

**decay_acceleration**: d/dt of expiry_proximity; computed over rolling 7-trade window as `(proxy_1 - proxy_0) / (ts_1 - ts_0)`.

**fee_as_pct_of_price**: `0.07 / (mid_price_in_cents / 100)` where mid = (yes + no) / 2.

**implied_probability**: `yes_price / 100` (Kalshi quotes in cents, 0–100).

**mid_distance**: `|trade_price - mid| / mid` (measure of limit order placement vs. market).

**category_encoding**: ordinal encoding: "sports"→0, "finance"→1, "politics"→2, "culture"→3, "other"→4.

**settlement_imminence**: `(settlement_ts - trade_ts).total_seconds() / 3600` (hours until settlement).

**category_match**: `1.0` if trade's market category matches leader's primary category, else exponential decay based on distance in category taxonomy.

**resolution_accuracy_rate**: % of leader's settled positions that were on the correct side of resolution.

**timing_edge**: `-1.0` (entered >90% of expiry duration) to `+1.0` (entered in final 10%). Computed as `(expiry_proximity / total_market_duration)`.

**fee_efficiency_percentile**: leader's realized edge per trade / fee cost, ranked against all Kalshi traders (0–100 percentile).

**trade_intensity**: trades per hour in the specific market, over trailing 24h.

---

## 6. Edge model logic

### 6.1 Flat-fee cost model

```
trade_fee = 0.07 / contract_quantity  (per contract)
trade_cost_pct = 0.07 / (mid_price * quantity)
realized_edge = (mid_price - entry_price) - trade_cost_pct
```

### 6.2 Edge summary

```
edge_per_trade = [realized_edge_1, realized_edge_2, ..., realized_edge_N]
mean_edge = mean(edge_per_trade)
edge_survival_24h = mean(edge_per_trade over last 24h) / mean(edge_per_trade overall) [clamp 0–1]
profitable_trades_pct = (count where edge > 0) / N
fee_drag = abs(mean(trade_cost_pct))
```

---

## 7. API contract

### POST /api/kalshi/bundle

Build a Kalshi leader analysis bundle.

**Request body:**
```json
{
  "leader_address": "0xabc...",
  "market_ids": ["kalshi-event-123", "kalshi-event-456"],
  "include_cross_venue": true
}
```

**Response:**
```json
{
  "bundle_id": "kalshi-bundle-uuid",
  "leader_address": "0xabc...",
  "classification": {
    "primary_family": "event_predictor",
    "confidence": 0.87,
    "family_scores": {...}
  },
  "edge_summary": {...},
  "num_trades": 234,
  "num_markets": 18,
  "generated_at": "2026-03-03T12:00:00Z"
}
```

**Error codes:**
- `400` — invalid leader address or no trades found
- `404` — market IDs not found

### GET /api/venues

**Response:** Updated to include `"kalshi"` in venue list with summary statistics.

```json
{
  "venues": [
    {
      "name": "polymarket",
      "leaders_analyzed": 45,
      "avg_edge": 0.012,
      "total_volume_usd": 1200000
    },
    {
      "name": "kalshi",
      "leaders_analyzed": 12,
      "avg_edge": 0.008,
      "total_volume_usd": 450000
    }
  ]
}
```

---

## 8. Cross-repo work items

- `[repo: crank-control]` Kalshi leader detail page — display KalshiClassificationResult, edge summary, cross-venue comparison.
- `[repo: crank-control]` Kalshi portfolio construction — UI for building cross-venue leader portfolios with Kalshi + Polymarket.
- `[repo: crank]` KalshiWebSocket ingestion — Crank's KalshiWebSocket client for live order updates.
- `[repo: crank]` Kalshi order routing — Crank's order placement and execution for Kalshi trades.
- `[repo: crank]` Kalshi inference path — consume Mentat's Kalshi edge models and fair value estimates.

Linked PRD (Crank-control): `crank-control/docs/prd/PRD-P0-PHASE-4-kalshi-ui-260303.md` — Kalshi venue overview, bundle builder, edge summary UI. **Complete.**
Linked PRD (Crank): `crank/docs/prds/PRD-P0-PHASE-4-kalshi-websocket-and-routing-260303.md` — WebSocket ingestion, order routing, inference path. **Pending.**

---

## 9. Acceptance criteria

| # | Criterion | Pass condition |
|---|-----------|----------------|
| AC-1 | KalshiMarketMeta loads correctly | `load_kalshi_market_meta()` parses Kalshi API response and returns list of KalshiMarketMeta instances |
| AC-2 | CSV normalization correct | `normalize_kalshi_csv()` converts cents→0-1, yes/no→buy/sell, persists flat fee correctly |
| AC-3 | 12 Kalshi features computed | `compute_kalshi_features()` returns all 12 features, no NaN values on well-formed input |
| AC-4 | Flat-fee edge model correct | `compute_kalshi_edge()` matches manual calculation on synthetic trades |
| AC-5 | Fair value estimation works | `estimate_kalshi_fair_prob()` reduces to uniform prior when no trades, biased toward late-expiry when thin |
| AC-6 | Leader classification produces 4 families | `classify_kalshi_leader()` returns one of 4 families with confidence ∈ [0, 1] |
| AC-7 | Cross-venue comparison valid | `compare_venue_strategies()` correctly computes Sharpe, fee drag, and family consistency |
| AC-8 | Bundle pipeline end-to-end | `build_kalshi_bundle()` returns valid bundle with all required sections |
| AC-9 | KalshiClient._request works | Async httpx request with connection pooling, correct headers, proper error handling |
| AC-10 | All 2 API endpoints respond | `POST /api/kalshi/bundle` returns 200/400/404; `GET /api/venues` includes Kalshi data |
| AC-11 | 70 tests pass, 0 regressions | Tests in `tests/test_kalshi_*.py` all green; existing suite unaffected |

---

## 10. Risks and open questions

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Kalshi CSV format changes or API schema drifts | Medium | Lock CSV schema version; use Kalshi API versioning (`v2`) explicitly; add defensive parsing |
| Thin-market bias in fair value estimation leads to overconfidence | Medium | Calibrate `thin_market_threshold` with backtested Sharpe; add confidence penalty for low-volume markets |
| Flat-fee model oversimplifies (actual fees may vary by order type) | Low | Start with flat fee; Crank can override with actual fees in live execution |
| Leader classification requires sufficient trade history | Medium | Require minimum N=20 trades for classification; return "insufficient_data" classification for sparse leaders |
| Cross-venue comparison noisy if overlapping trade windows are small | Medium | Require minimum 10 trades on each venue before comparison; log warning if window <7 days |

**Open questions:**
- Should Kalshi features include inter-market correlation (e.g., sports + finance markets on same day)?
- Should fair value estimation use Kalshi historical settlement bias by category?

---

## 11. Milestones

| Milestone | Description | Status |
|-----------|-------------|--------|
| PRDM1 | Data Loader + Feature Engineering: market metadata, CSV normalization, 12 features, edge model, fair value estimation, KalshiClient | Complete |
| PRDM2 | Leader Analysis + Pipeline: leader features, classification (4 families), bundle pipeline, cross-venue comparison, API endpoints | Complete |

---

## 12. Source files

### New files

- `src/mentat/kalshi/__init__.py`
- `src/mentat/kalshi/loader.py`
- `src/mentat/kalshi/features.py`
- `src/mentat/kalshi/edge.py`
- `src/mentat/kalshi/fair_value.py`
- `src/mentat/kalshi/leader_features.py`
- `src/mentat/kalshi/classifier.py`
- `src/mentat/kalshi/bundle.py`
- `src/mentat/venues/kalshi_client.py`
- `tests/test_kalshi_loader.py`
- `tests/test_kalshi_features.py`
- `tests/test_kalshi_edge.py`
- `tests/test_kalshi_fair_value.py`
- `tests/test_kalshi_leader_features.py`
- `tests/test_kalshi_classifier.py`
- `tests/test_kalshi_bundle.py`
- `tests/test_cross_venue.py`

### Modified files

- `src/mentat/export/artifact_schema.py`
- `src/mentat/backtest/cross_venue.py`
- `src/mentat/api/app.py`
