# Scripts

Data acquisition and maintenance scripts for Mentat.

| Script | Description |
|--------|-------------|
| `download_binance_historical.py` | Download Binance klines/aggTrades/trades with checksum validation. Use monthly then daily for current month when end_date=latest. |
| `download_all_excluding_today.py` | Download **all** historical data from Vision up to **yesterday** (monthly + current month daily). Does not fetch today. Then raw→parquet. |
| `download_current_month_daily.py` | Download and convert **all daily** for the current month (day 1 through yesterday) from Vision, then raw→parquet. |
| `fetch_current_day_from_exchange.py` | Fetch **current day only** (or given --date) from Binance REST and write parquet. Use `--config` for config-driven symbols/parquet dir. Vision has no today zip yet. |
| `raw_to_parquet.py` | Convert raw klines zips under `data/binance/raw/` to Parquet under `data/binance/parquet/` (same layout). |
| `verify_binance_data_completeness.py` | Verify parquet covers a complete range (monthly for full months, daily for current month). Reports missing files. |
| `snapshot_exchange_info.py` | Snapshot Binance spot and futures exchangeInfo to versioned JSON in `data/instrument_metadata/`. |

See [docs/DATA_ACQUISITION.md](../docs/DATA_ACQUISITION.md) for URL patterns, checksums, L2/L3 references, and usage.

## Binance historical download configs

Use: `python scripts/download_binance_historical.py --config scripts/<config>.toml`

| Config | Market | Type | Description |
|--------|--------|------|--------------|
| `binance_download_config.toml` | Spot | klines | 1m (and optional timeframes); default config. |
| `binance_download_spot_trades.toml` | Spot | trades | Raw trades. |
| `binance_download_spot_aggtrades.toml` | Spot | aggTrades | Aggregated trades. |
| `binance_download_futures_um_klines.toml` | Futures USD-M | klines | 1m klines (e.g. BTCUSDT). |
| `binance_download_futures_um_trades.toml` | Futures USD-M | trades | Raw trades. |
| `binance_download_futures_um_aggtrades.toml` | Futures USD-M | aggTrades | Aggregated trades. |
| `binance_download_futures_cm_klines.toml` | Futures Coin-M | klines | 1m klines (e.g. BTCUSD, ETHUSD). |
| `binance_download_futures_cm_trades.toml` | Futures Coin-M | trades | Raw trades. |
| `binance_download_futures_cm_aggtrades.toml` | Futures Coin-M | aggTrades | Aggregated trades. |

**All data excluding today:** Run **`download_all_excluding_today.py`** to fetch monthly (completed months) + current month daily (day 1..yesterday) from Vision and convert. **Current day only:** Run **`fetch_current_day_from_exchange.py`** with `--config scripts/binance_download_config.toml` to fetch today from the Binance REST API (Vision has no today zip yet). **Verification:** Run **`verify_binance_data_completeness.py`** to check that parquet covers the full range.

**Dedicated folders:** Raw zips go to `data/binance/raw/{spot|futures/um|futures/cm}`; converted Parquet goes to `data/binance/parquet/...` (same structure). See `data/binance/README.md`. Configs set `parquet_dir` so the script skips a zip when the corresponding parquet exists. Use `--force` to overwrite existing zips.

**Options:** Binance has a `data/option/` area on data.binance.vision; the directory layout and file naming may differ. We do not ship an options download config until the structure is confirmed. If you need options bulk data, check the Vision UI or Binance’s public-data repo and add a config using the same `path_template` pattern.
