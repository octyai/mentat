#!/usr/bin/env python3
"""
Fetch today's (or a given day's) 1m klines from Binance REST API and write Parquet.

Used when data.binance.vision does not yet have the daily zip (e.g. current day).
Writes to the same path layout as the pipeline: parquet_dir/.../klines/daily/{symbol}/1m/{symbol}-1m-{date}.parquet.

Usage:
    python scripts/fetch_current_day_from_exchange.py
    python scripts/fetch_current_day_from_exchange.py --config scripts/binance_download_config.toml
    python scripts/fetch_current_day_from_exchange.py --date 2026-02-21 --symbols BTCUSDT BNBUSDT --parquet-dir data/binance/parquet --market spot
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

# Binance spot klines (no auth).
BINANCE_KLINES = "https://api.binance.com/api/v3/klines"
# Max klines per request.
LIMIT = 1000

# Column order from API response.
KLINES_COLUMNS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_asset_volume",
    "number_of_trades",
    "taker_buy_base_asset_volume",
    "taker_buy_quote_asset_volume",
    "ignore",
]


def fetch_klines_range(
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
) -> list[list]:
    """Fetch klines from Binance REST; returns list of rows (each row is list of 12 values)."""
    all_rows: list[list] = []
    while start_ms < end_ms:
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": LIMIT,
        }
        url = f"{BINANCE_KLINES}?{urlencode(params)}"
        req = Request(url, headers={"User-Agent": "Mentat-Binance-Fetch/1.0"})
        try:
            with urlopen(req, timeout=15) as resp:
                data = __import__("json").loads(resp.read().decode())
        except Exception as e:
            print(f"[FAIL] {symbol} {interval} {start_ms}: {e}", file=sys.stderr)
            break
        if not data:
            break
        for row in data:
            # API returns mix of int/float; normalize for pandas.
            all_rows.append([
                int(row[0]),
                float(row[1]),
                float(row[2]),
                float(row[3]),
                float(row[4]),
                float(row[5]),
                int(row[6]),
                float(row[7]),
                int(row[8]),
                float(row[9]),
                float(row[10]),
                float(row[11]) if len(row) > 11 else 0.0,
            ])
        start_ms = all_rows[-1][6] + 1
        time.sleep(0.2)
    return all_rows


def day_range_utc(date_str: str) -> tuple[int, int]:
    """Return (start_ms, end_ms) for the given date (YYYY-MM-DD) in UTC (inclusive day)."""
    d = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start_ms = int(d.timestamp() * 1000)
    end_ms = start_ms + 86400_000 - 1
    return (start_ms, end_ms)


def fetch_day_and_write(
    date_str: str,
    symbol: str,
    interval: str,
    parquet_dir: Path,
    market: str = "spot",
) -> bool:
    """Fetch one day of klines for symbol/interval and write parquet. Returns True on success."""
    start_ms, end_ms = day_range_utc(date_str)
    rows = fetch_klines_range(symbol, interval, start_ms, end_ms)
    if not rows:
        return False
    df = pd.DataFrame(rows, columns=KLINES_COLUMNS)
    # Same path layout as Vision daily: .../klines/daily/{symbol}/{interval}/{symbol}-{interval}-{date}.parquet
    out_path = parquet_dir / market / "klines" / "daily" / symbol / interval / f"{symbol}-{interval}-{date_str}.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(df)
    pq.write_table(table, out_path)
    return True


def _load_from_config(config_path: Path, repo_root: Path) -> tuple[list[str], str, Path, str]:
    """Load symbols, interval, parquet root, and market from TOML. Returns (symbols, interval, parquet_dir, market)."""
    with open(config_path, "rb") as f:
        data = tomllib.load(f)
    symbols = list(data.get("symbols") or ["BTCUSDT"])
    timeframes = data.get("timeframes") or ["1m"]
    interval = timeframes[0] if timeframes else "1m"
    parquet_dir_cfg = (data.get("parquet_dir") or "data/binance/parquet").replace("\\", "/")
    full = (repo_root / parquet_dir_cfg).resolve() if not parquet_dir_cfg.startswith("/") else Path(parquet_dir_cfg).resolve()
    parts = parquet_dir_cfg.rstrip("/").split("/")
    market = "spot"
    if parts and parts[-1] in ("spot", "um", "cm"):
        market = parts[-1]
        full = full.parent
    return (symbols, interval, full, market)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch current day klines from Binance REST and write Parquet.")
    parser.add_argument("--config", default=None, help="TOML config path (overrides symbols, interval, parquet-dir, market)")
    parser.add_argument("--date", default=None, help="Date YYYY-MM-DD (default: today UTC)")
    parser.add_argument("--symbols", nargs="+", default=None, help="Symbols to fetch (ignored if --config set)")
    parser.add_argument("--interval", default=None, help="Kline interval (default 1m; ignored if --config set)")
    parser.add_argument("--parquet-dir", default=None, help="Parquet root (ignored if --config set)")
    parser.add_argument("--market", default=None, help="Market subdir (ignored if --config set)")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    if args.config:
        config_path = Path(args.config)
        if not config_path.is_absolute():
            config_path = repo_root / config_path
        symbols, interval, parquet_dir, market = _load_from_config(config_path, repo_root)
        parquet_dir = parquet_dir.resolve()
    else:
        symbols = args.symbols or ["BTCUSDT", "BNBUSDT"]
        interval = args.interval or "1m"
        pd_arg = args.parquet_dir or "data/binance/parquet"
        parquet_dir = (repo_root / pd_arg).resolve() if not Path(pd_arg).is_absolute() else Path(pd_arg).resolve()
        market = args.market or "spot"

    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    written = 0
    for symbol in symbols:
        if fetch_day_and_write(date_str, symbol, interval, parquet_dir, market):
            written += 1
            print(f"Wrote {symbol} {interval} {date_str} from exchange")
    return 0 if written else 1


if __name__ == "__main__":
    sys.exit(main())
