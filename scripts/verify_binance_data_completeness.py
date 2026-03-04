#!/usr/bin/env python3
"""
Verify that Binance klines parquet data covers a complete date range.

Expects: monthly files for each full month in the range, and daily files for
each day in the current month (day 1 through yesterday). Reports missing files
and optionally lists gaps by symbol/interval.

Usage:
    python scripts/verify_binance_data_completeness.py
    python scripts/verify_binance_data_completeness.py --config scripts/binance_download_config.toml --end-date 2026-02-20
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def load_config(config_path: Path) -> dict:
    with open(config_path, "rb") as f:
        return tomllib.load(f)


def parse_date(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def month_range(start: datetime, end: datetime):
    """Yield (year, month) for each month from start through end (inclusive)."""
    cur = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end_first = end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while cur <= end_first:
        yield (cur.year, cur.month)
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1)
        else:
            cur = cur.replace(month=cur.month + 1)


def daily_range_in_month(year: int, month: int, last_day: int):
    """Yield YYYY-MM-DD for each day from 1 through last_day in the given month."""
    for d in range(1, last_day + 1):
        yield f"{year}-{month:02d}-{d:02d}"


def expected_files(
    start_date: str,
    end_date: str,
    symbols: list[str],
    intervals: list[str],
    parquet_root: Path,
) -> list[Path]:
    """Build list of expected parquet paths (monthly for full months, daily for current month up to end_date)."""
    start = parse_date(start_date)
    end = parse_date(end_date)
    now = datetime.now(timezone.utc)
    this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    expected: list[Path] = []

    for symbol in symbols:
        for interval in intervals:
            # Monthly: completed months only (before current month)
            for (y, m) in month_range(start, end):
                if (y, m) >= (this_month_start.year, this_month_start.month):
                    break
                month_str = f"{y}-{m:02d}"
                p = parquet_root / "klines" / "monthly" / symbol / interval / f"{symbol}-{interval}-{month_str}.parquet"
                expected.append(p)

            # Daily: current month, day 1 through end_date (if end_date is in current month)
            if end >= this_month_start:
                day_start = this_month_start if start < this_month_start else start
                d = day_start
                while d <= end:
                    date_str = d.strftime("%Y-%m-%d")
                    p = parquet_root / "klines" / "daily" / symbol / interval / f"{symbol}-{interval}-{date_str}.parquet"
                    expected.append(p)
                    d += timedelta(days=1)

    return expected


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Binance klines parquet covers a complete range.")
    parser.add_argument("--config", default="scripts/binance_download_config.toml", help="TOML config")
    parser.add_argument("--start-date", default=None, help="Override start date YYYY-MM-DD")
    parser.add_argument("--end-date", default=None, help="Override end date YYYY-MM-DD (default: yesterday)")
    parser.add_argument("--parquet-dir", default=None, help="Override parquet root (default: from config)")
    args = parser.parse_args()

    scripts_dir = Path(__file__).resolve().parent
    repo_root = scripts_dir.parent
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = repo_root / config_path
    if not config_path.is_file():
        print(f"Config not found: {config_path}", file=sys.stderr)
        return 1

    cfg = load_config(config_path)
    start_date = args.start_date or cfg.get("start_date") or "2021-01-01"
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    end_date = args.end_date or yesterday
    symbols = list(cfg.get("symbols") or ["BTCUSDT"])
    timeframes = cfg.get("timeframes") or ["1m"]
    parquet_dir_cfg = (cfg.get("parquet_dir") or "data/binance/parquet").replace("\\", "/")
    if args.parquet_dir:
        parquet_root = (repo_root / args.parquet_dir).resolve()
    else:
        parquet_root = (repo_root / parquet_dir_cfg).resolve() if not parquet_dir_cfg.startswith("/") else Path(parquet_dir_cfg).resolve()

    expected = expected_files(start_date, end_date, symbols, timeframes, parquet_root)
    missing = [p for p in expected if not p.is_file()]
    found = len(expected) - len(missing)

    print(f"Range: {start_date} to {end_date}")
    print(f"Parquet root: {parquet_root}")
    print(f"Expected files: {len(expected)}, found: {found}, missing: {len(missing)}")

    if missing:
        print("\nMissing files (first 100):", file=sys.stderr)
        for p in sorted(missing)[:100]:
            print(f"  {p.relative_to(parquet_root) if p.is_relative_to(parquet_root) else p}")
        if len(missing) > 100:
            print(f"  ... and {len(missing) - 100} more", file=sys.stderr)
        return 1

    print("OK: complete range covered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
