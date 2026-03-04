#!/usr/bin/env python3
"""
Download all Binance historical data from Vision, excluding the current day.

Uses monthly zips for completed months and daily zips for the current month
(day 1 through yesterday). Does not attempt to fetch today (no Vision zip yet).
Runs download_binance_historical.py with end_date=yesterday so the
monthly-then-daily logic fills the full range, then raw_to_parquet.

For the current day only, run fetch_current_day_from_exchange.py (REST API).

Usage:
    python scripts/download_all_excluding_today.py
    python scripts/download_all_excluding_today.py --config scripts/binance_download_config.toml
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download all historical data from Vision up to yesterday (no current day)."
    )
    parser.add_argument("--config", default="scripts/binance_download_config.toml", help="Download config")
    parser.add_argument("--raw-dir", default="data/binance/raw", help="Raw zip root")
    parser.add_argument("--parquet-dir", default="data/binance/parquet", help="Parquet output root")
    args = parser.parse_args()

    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    scripts_dir = Path(__file__).resolve().parent
    repo_root = scripts_dir.parent
    download_script = scripts_dir / "download_binance_historical.py"
    if not download_script.is_file():
        print("Download script not found", file=sys.stderr)
        return 1

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = repo_root / config_path

    print(f"Downloading all data excluding today (end_date={yesterday})", file=sys.stderr)
    result = subprocess.run(
        [
            sys.executable,
            str(download_script),
            "--config",
            str(config_path),
            "--end-date",
            yesterday,
        ],
        cwd=repo_root,
    )
    if result.returncode != 0:
        return result.returncode

    result2 = subprocess.run(
        [
            sys.executable,
            str(scripts_dir / "raw_to_parquet.py"),
            "--raw-dir",
            args.raw_dir,
            "--parquet-dir",
            args.parquet_dir,
        ],
        cwd=repo_root,
    )
    return result2.returncode


if __name__ == "__main__":
    sys.exit(main())
