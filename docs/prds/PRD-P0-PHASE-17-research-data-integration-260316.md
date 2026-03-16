# PRD-P0-PHASE-17: Research Data Integration

**Date**: 2026-03-16
**Priority**: P0
**Phase**: 17
**Status**: Complete

## Summary

Integrate Jon-Becker/prediction-market-analysis (PMA) as `mentat.research` module.
Provides bulk historical data collection, on-chain trade decoding, DuckDB analytics,
and 20+ market microstructure analyses.

## Source

- **Repo**: https://github.com/Jon-Becker/prediction-market-analysis
- **License**: MIT (fully compatible)
- **Stars**: 2.2k

## Scope

### Phase A: Foundation (DONE)
- [x] Module scaffold: `src/mentat/research/`
- [x] `NormalizedMarket` dataclass in `venues/types.py`
- [x] Common: `analysis.py` (Analysis ABC), `storage.py` (ParquetStorage),
      `client.py` (retry wrapper), `chart.py` (ChartConfig), `indexer.py` (Indexer ABC)
- [x] `pyproject.toml` optional dep groups: research, research-blockchain, research-viz, research-all
- [x] mypy overrides for `mentat.research.*`

### Phase B: Indexers (DONE)
- [x] Kalshi: client, models, trades indexer, markets indexer
- [x] Polymarket: client, models, trades indexer (blockchain), markets indexer
- [x] Blockchain: PolygonClient, OrderFilled decoder, BlockchainTrade model
- [x] Auth: MENTAT_KALSHI_API_KEY, MENTAT_POLYMARKET_* env vars
- [x] Rate limiting on all research clients
- [x] IndexerRegistry with auto-discovery

### Phase C: Analysis Framework (DONE)
- [x] AnalysisRegistry with auto-discovery
- [x] `win_rate_by_price` (market calibration)
- [x] `ev_yes_vs_no` (EV asymmetries)
- [x] `statistical_tests` (5 formal tests)
- [x] Category utility (hierarchical grouping)
- [x] `maker_vs_taker_returns` (role returns by price)
- [x] `maker_taker_gap_over_time` (quarterly gap evolution)
- [x] `maker_returns_by_direction` (YES vs NO directional alpha)
- [x] `maker_taker_returns_by_category` (gap by market category)
- [x] `maker_win_rate_by_direction` (selective positioning test)
- [x] `mispricing_by_price` (taker/maker/combined mispricing)
- [x] `returns_by_hour` (intraday performance patterns)
- [x] `trade_size_by_role` (maker vs taker trade size)
- [x] `volume_over_time` (Kalshi quarterly volume)
- [x] `vwap_by_hour` (VWAP intraday patterns)
- [x] `yes_vs_no_by_price` (YES/NO preference breakdown)
- [x] `meta_stats` (dataset statistics)
- [x] `longshot_volume_share_over_time` (longshot preference trends)
- [x] `calibration_deviation_over_time` (calibration accuracy trend)
- [x] `win_rate_by_trade_size` (informed trading by size)
- [x] `polymarket_trades_over_time` (block-level trade counts)
- [x] `polymarket_volume_over_time` (quarterly Polymarket volume)
- [x] `polymarket_win_rate_by_price` (Polymarket calibration + Brier/ECE/LogLoss)
- [x] `win_rate_by_price_animated` (cross-venue calibration animation)
- [x] 22 analyses total, all auto-discovered by AnalysisRegistry

### Phase D: Adapter Layer (DONE)
- [x] `adapters/normalize.py`: PMA models -> NormalizedTrade/NormalizedMarket
- [x] Kalshi: cents->0-1, yes/no->buy/sell, ISO->ms
- [x] Polymarket: BUY/SELL->buy/sell, unix sec->ms
- [x] Blockchain: computed price/side/size, block timestamp->ms
- [x] 59 adapter tests (all passing)

### Phase D: Integration Wiring (DONE)
- [x] API endpoints: GET/POST /api/research/analyses/*, /api/research/indexers/*
- [x] Event bus: RESEARCH_INDEXER_COMPLETED/FAILED, RESEARCH_ANALYSIS_COMPLETED/FAILED
- [x] Scheduler integration: research_backfill job (disabled by default, MENTAT_RESEARCH_BACKFILL_ENABLED=1)
- [x] Prometheus instrumentation: 4 metrics (analysis/indexer duration + total counters)
- [x] Governance event bridge: 4 new event type mappings
- [x] 25 integration tests (all passing)
### Phase E: Feature & Calibration Bridges (DONE)
- [x] `feature_bridge.py`: 20+ feature specs mapping analysis outputs → FeatureRegistry values
- [x] Extractor DSL: `metadata.key`, `data.agg(column)` with mean/sum/max/min/last/first
- [x] Auto-publish: analysis API endpoint publishes features after each successful run
- [x] Lineage: records source_type=research_analysis for each published feature
- [x] Feature set: `research_analysis_v1` groups all research-derived features
- [x] `calibration_bridge.py`: CalibrationCurve from win_rate_by_price outputs
- [x] Empirical probability adjustment: IDW interpolation blended with market price
- [x] Calibration cache: singleton per venue, auto-populated on analysis run
- [x] API: GET /api/research/calibration/{venue}, GET /api/research/features,
      POST /api/research/features/register
- [x] 45 tests (all passing)

### Phase F: On-Chain Attribution Bridge (DONE)
- [x] `attribution_bridge.py`: enrich execution trades with ground-truth on-chain fees
- [x] USDC conversion: raw uint256 fee (6 decimals) → float USDC
- [x] Transaction hash matching: execution trade → blockchain trade lookup
- [x] `enrich_trade_with_onchain_fee()`: single-trade enrichment with fee_source tracking
- [x] `enrich_trades_with_onchain_fees()`: batch enrichment with match count
- [x] `compute_fee_accuracy()`: estimated vs on-chain fee comparison metrics (MAE, MRE)
- [x] API: GET /api/research/fee-accuracy — fee estimation accuracy dashboard
- [x] Attribution endpoint wired: on-chain fee enrichment attempt on compute
- [x] 29 tests (all passing)

### Phase G: Block Timestamp Resolver & FPMM Indexer (DONE)
- [x] `blocks.py`: BlockTimestampResolver with 2-level cache (LRU memory + JSON disk)
- [x] `resolve()`, `bulk_resolve()`, `resolve_trades()` — lazy web3, deduplicating RPC calls
- [x] Atomic disk cache: write-to-tmp then rename, survive corrupt files
- [x] `fpmm.py`: FPMMTradesIndexer for legacy Polymarket AMM events
- [x] FPMMBuy + FPMMSell event decoding with per-address contract cache
- [x] Cursor-based resumable backfill, concurrent chunk fetching, parquet output
- [x] `normalize_fpmm_trade()` / `normalize_fpmm_trades()` in adapters
- [x] `ParquetStorage.read()` for generic subdirectory parquet reads
- [x] Registry wiring: `polymarket_fpmm_trades` auto-registered (behind web3)
- [x] 32 tests (all passing)

## Contracts

- `NormalizedMarket`: new type in `venues/types.py` — no Crank consumer yet
- Research parquet schema: independent of order-book schema (different data dir)
- Optional deps: core mentat has zero new deps; research requires duckdb, httpx, tenacity, tqdm

## Verification

- 221 new tests: 59 adapter + 31 analysis + 25 integration + 45 feature/calibration bridge + 29 attribution bridge + 32 blocks/FPMM (all passing)
- 1788 total tests: all passing, zero regressions
- `pip install -e .` (core): unchanged
- `pip install -e ".[research]"` (with research deps): new capability
