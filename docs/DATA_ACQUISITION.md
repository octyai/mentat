# Data acquisition

How we obtain Binance historical data, instrument metadata, and references for L2/L3 sources. Scripts live in Mentat’s `scripts/` directory.

---

## 1. Binance historical download (klines, aggTrades, trades)

**Script:** `scripts/download_binance_historical.py`  
**Configs:** One config per market and type (see [scripts/README.md](../scripts/README.md) for the full table).

- **Spot:** klines (`binance_download_config.toml`), trades (`binance_download_spot_trades.toml`), aggTrades (`binance_download_spot_aggtrades.toml`).
- **Futures USD-M (UM):** klines, trades, aggTrades (`binance_download_futures_um_*.toml`).
- **Futures Coin-M (CM):** klines, trades, aggTrades (`binance_download_futures_cm_*.toml`); symbols e.g. BTCUSD, ETHUSD.
- **Options:** data.binance.vision has `data/option/` but we do not ship an options config until the path/filename structure is confirmed; no current plans for options bulk download.

### URL patterns (configurable)

- **Spot klines:**  
  `data/spot/{daily|monthly}/klines/{symbol}/{timeframe}/{symbol}-{timeframe}-{date}.zip`  
  Example: `data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2023-01.zip`
- **Spot trades/aggTrades:**  
  `data/spot/{daily|monthly}/{type}/{symbol}/{symbol}-{type}-{date}.zip` (no timeframe in path).
- **Futures UM:**  
  `data/futures/um/{daily|monthly}/{type}/{symbol}/...` (same filename rules: klines use `{timeframe}`, trades/aggTrades use `{symbol}-{type}-{date}.zip`).
- **Futures CM:**  
  `data/futures/cm/{daily|monthly}/...`
- **Binance.US:**  
  `public_data/spot/...` (no equivalent bulk archive; use only if you have a compatible source.)

Config keys: `base_url`, `path_template`, `type` (klines | aggTrades | trades), `daily_or_monthly`, `symbols`, `timeframes` (for klines only), `start_date`, `end_date`, `output_dir`, `strict`, and optional `parquet_dir`.

### Monthly then daily for latest

When `end_date` is "latest" (or today) and falls in the current month, the script uses **monthly** files for all completed months and **daily** files for the **current month** so the latest days are available without waiting for the monthly archive. To get **all data excluding today**, run **`scripts/download_all_excluding_today.py`** (monthly + current month daily up to yesterday). For **today only**, run **`scripts/fetch_current_day_from_exchange.py --config scripts/binance_download_config.toml`** (Vision has no today zip yet). To **verify** a complete range, run **`scripts/verify_binance_data_completeness.py`**. Set `use_daily_for_current_month = false` in config to keep monthly only.

### Skip existing zip or parquet

The script does **not** re-download when:

- The target **zip already exists** (use `--force` to overwrite).
- Optional **`parquet_dir`** is set and a **.parquet** file exists at the same relative path under that directory (e.g. you converted zips to Parquet; the script skips the zip so you don’t re-download). Example: `parquet_dir = "data/parquet/binance/spot"` with the same subpath structure as `output_dir`.

### Checksum validation

Each zip has a companion `.CHECKSUM` file (same URL + `.CHECKSUM`). Binance Vision uses **SHA256** (64 hex chars) in the format `hash  filename`. The script downloads the zip and CHECKSUM, parses the expected hash, and verifies the file. On mismatch the zip is removed and the failure is logged. Use `--force` to re-download existing files.

### Usage

```bash
# Spot klines (default)
python scripts/download_binance_historical.py --config scripts/binance_download_config.toml
# Spot trades / aggTrades
python scripts/download_binance_historical.py --config scripts/binance_download_spot_trades.toml
python scripts/download_binance_historical.py --config scripts/binance_download_spot_aggtrades.toml
# Futures USD-M
python scripts/download_binance_historical.py --config scripts/binance_download_futures_um_klines.toml
python scripts/download_binance_historical.py --config scripts/binance_download_futures_um_trades.toml
python scripts/download_binance_historical.py --config scripts/binance_download_futures_um_aggtrades.toml
# Futures Coin-M
python scripts/download_binance_historical.py --config scripts/binance_download_futures_cm_klines.toml
# Re-download (overwrite)
python scripts/download_binance_historical.py --config scripts/binance_download_config.toml --force
```

Output layout (examples):  
- **Raw zips** under `data/binance/raw/`:  
  - Spot klines: `data/binance/raw/spot/klines/monthly/BTCUSDT/1m/BTCUSDT-1m-2023-01.zip`  
  - Spot aggTrades: `data/binance/raw/spot/aggTrades/monthly/BTCUSDT/BTCUSDT-aggTrades-2023-01.zip`  
  - Futures UM: `data/binance/raw/futures/um/klines/monthly/BTCUSDT/1m/...`  
- **Converted Parquet** under `data/binance/parquet/` (same relative paths, `.parquet`); configs set `parquet_dir` so the download script skips zips when parquet exists. Run `scripts/raw_to_parquet.py` to convert raw zips to Parquet (klines → OHLCV Parquet). See `data/binance/README.md`.

**Triggering from Crank Control:** When Mentat API is configured, use the **Data** page to run "Download latest"; Mentat exposes `POST /api/data/download-latest` which runs the download script (default config, optional timeout).

---

## 2. Instrument metadata (exchangeInfo)

**Script:** `scripts/snapshot_exchange_info.py`

Public endpoints (no auth):

- **Binance Spot:** `GET https://api.binance.com/api/v3/exchangeInfo`
- **Binance Futures:** `GET https://fapi.binance.com/fapi/v1/exchangeInfo`

The script fetches both and writes versioned JSON:

- `data/instrument_metadata/binance_spot_exchangeinfo_YYYY-MM-DD.json`
- `data/instrument_metadata/binance_futures_exchangeinfo_YYYY-MM-DD.json`

**Fields captured (raw JSON):** symbols, tickSize (price filter), stepSize (lot size), minQty, minNotional, filters (LOT_SIZE, PRICE_FILTER, etc.), and for futures: contractType, leverage brackets, maintenance margin brackets. Fee info may require auth (`fapi/v1/commissionRate`); document separately if needed.

### Usage

```bash
python scripts/snapshot_exchange_info.py
python scripts/snapshot_exchange_info.py --date 2025-02-19
python scripts/snapshot_exchange_info.py --output-dir data/instrument_metadata
```

Run daily via cron or a scheduler. Use the JSON for backtest lot/price rules or Crank config validation.

---

## 3. L2 (order book depth)

**Source:** [data.binance.vision](https://data.binance.vision) — spot, futures, and options L2/depth data.

Binance provides bulk depth snapshots in the same style as klines/trades. For conversion to Parquet compatible with Mentat’s loader and Crank’s backtest schema, use **Crank’s depth pipeline:**

- **Crank:** `convert_data_to_parquet` (e.g. binance_zip_to_parquet) reads depth snapshot ZIPs/CSV and writes Parquet with the snapshot schema expected by `BacktestEngine::load_data`. See Crank’s README and [docs/DATA_CONTRACTS.md](DATA_CONTRACTS.md) in Mentat for the Parquet schema.

Mentat consumes Parquet produced from that pipeline (or any Parquet matching the data contract).

---

## 4. L3 (order-level / full book)

**Source:** Coinbase WebSocket full channel (L3) — or other L3 recorders (e.g. Kraken) run on a separate always-on machine.

L3 (order-level) data is recorded by a dedicated recorder (e.g. Coinbase or Kraken WebSocket full channel), not by Mentat. Intended storage format (raw messages, normalized Parquet, or JSONL) and downstream use (Mentat feature pipelines, Crank replay) should be documented where that recorder is maintained. Once L3 data is available, Mentat or Crank can consume it according to the chosen format and schema.
