#!/usr/bin/env python3
"""
Convert Binance raw zip files (under data/binance/raw/) to Parquet in data/binance/parquet/.

Walks the raw tree, finds .zip files; for each zip, if the corresponding .parquet already
exists under parquet_dir (same relative path), skips. Otherwise unzips, reads the CSV
(klines: open_time, open, high, low, close, volume, ...), and writes Parquet.

Supports klines only (CSV has no header; columns: open_time, open, high, low, close,
volume, close_time, quote_volume, num_trades, taker_buy_base, taker_buy_quote, ignore).

Usage:
    python scripts/raw_to_parquet.py
    python scripts/raw_to_parquet.py --raw-dir data/binance/raw --parquet-dir data/binance/parquet
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# Binance klines CSV: no header; columns in order.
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


def convert_klines_zip_to_parquet(zip_path: Path, parquet_path: Path) -> bool:
    """Extract klines CSV from zip and write Parquet. Returns True on success."""
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        csv_name = next((n for n in names if n.endswith(".csv")), None)
        if not csv_name:
            return False
        with zf.open(csv_name) as f:
            df = pd.read_csv(
                f,
                header=None,
                names=KLINES_COLUMNS,
                dtype={
                    "open_time": "int64",
                    "close_time": "int64",
                    "number_of_trades": "int64",
                    "open": "float64",
                    "high": "float64",
                    "low": "float64",
                    "close": "float64",
                    "volume": "float64",
                    "quote_asset_volume": "float64",
                    "taker_buy_base_asset_volume": "float64",
                    "taker_buy_quote_asset_volume": "float64",
                    "ignore": "float64",
                },
            )
    table = pa.Table.from_pandas(df)
    pq.write_table(table, parquet_path)
    return True


def run_pipeline(raw_dir: Path, parquet_dir: Path, force: bool) -> tuple[int, int]:
    """Walk raw_dir for .zip; convert to parquet under parquet_dir only when no parquet exists yet (or --force).
    Returns (converted_count, error_count). Skips any zip whose corresponding .parquet already exists unless force=True."""
    raw_dir = raw_dir.resolve()
    parquet_dir = parquet_dir.resolve()
    converted = 0
    errors = 0
    for zip_path in raw_dir.rglob("*.zip"):
        if "klines" not in zip_path.parts:
            continue
        try:
            rel = zip_path.relative_to(raw_dir)
            parquet_path = (parquet_dir / rel).with_suffix(".parquet")
            # Convert only when parquet does not exist yet; skip otherwise (unless --force).
            if parquet_path.exists() and not force:
                continue
            if convert_klines_zip_to_parquet(zip_path, parquet_path):
                converted += 1
                print(f"Converted {zip_path} -> {parquet_path}")
            else:
                errors += 1
        except Exception as e:
            print(f"[FAIL] {zip_path}: {e}", file=sys.stderr)
            errors += 1
    return (converted, errors)


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Binance raw zips (klines) to Parquet.")
    parser.add_argument("--raw-dir", default="data/binance/raw", help="Root of raw zip tree")
    parser.add_argument("--parquet-dir", default="data/binance/parquet", help="Root of parquet output tree")
    parser.add_argument("--force", action="store_true", help="Overwrite existing parquet")
    args = parser.parse_args()
    raw_dir = Path(args.raw_dir)
    parquet_dir = Path(args.parquet_dir)
    if not raw_dir.is_dir():
        print(f"Raw dir not found: {raw_dir}", file=sys.stderr)
        return 1
    converted, errors = run_pipeline(raw_dir, parquet_dir, args.force)
    print(f"Converted {converted}, errors {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
