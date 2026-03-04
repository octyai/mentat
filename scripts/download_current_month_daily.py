#!/usr/bin/env python3
"""
Download and convert all daily data for the current month from Binance Vision.

Uses the first day of the current month through yesterday (UTC). No monthly zip
exists for the current month on Vision, so this fills the gap (e.g. 2026-02-01
through 2026-02-20). Runs download_binance_historical.py with daily granularity
for that range, then raw_to_parquet.

For the current day only (e.g. 2026-02-21), use fetch_current_day_from_exchange.py
to get real-time data from the Binance REST API (Vision does not have today's zip yet).

Usage:
    python scripts/download_current_month_daily.py
    python scripts/download_current_month_daily.py --config scripts/binance_download_config.toml
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download and convert current month daily zips from Binance Vision (day 1 through yesterday)."
    )
    parser.add_argument("--config", default="scripts/binance_download_config.toml", help="Download config (klines)")
    parser.add_argument("--raw-dir", default="data/binance/raw", help="Raw zip root")
    parser.add_argument("--parquet-dir", default="data/binance/parquet", help="Parquet output root")
    args = parser.parse_args()

    utc = timezone.utc
    now = datetime.now(utc)
    first_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    yesterday = now - timedelta(days=1)
    start_date = first_of_month.strftime("%Y-%m-%d")
    # End = yesterday; if today is the 1st, yesterday is previous month so no completed days this month
    end_date = yesterday.strftime("%Y-%m-%d") if yesterday >= first_of_month else start_date

    scripts_dir = Path(__file__).resolve().parent
    repo_root = scripts_dir.parent
    download_script = scripts_dir / "download_binance_historical.py"
    if not download_script.is_file():
        print("Download script not found", file=sys.stderr)
        return 1

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = repo_root / config_path

    print(f"Current month daily: {start_date} through {end_date}", file=sys.stderr)
    result = subprocess.run(
        [
            sys.executable,
            str(download_script),
            "--config",
            str(config_path),
            "--start-date",
            start_date,
            "--end-date",
            end_date,
            "--daily-or-monthly",
            "daily",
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
