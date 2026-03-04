#!/usr/bin/env python3
"""
Snapshot Binance spot and futures exchangeInfo to versioned JSON files.

Public endpoints (no auth). Writes to data/instrument_metadata/ with filenames
binance_spot_exchangeinfo_YYYY-MM-DD.json and binance_futures_exchangeinfo_YYYY-MM-DD.json.
Use --date YYYY-MM-DD for backfill or testing; default is current date (UTC).

Usage:
    python scripts/snapshot_exchange_info.py
    python scripts/snapshot_exchange_info.py --date 2025-02-19
    python scripts/snapshot_exchange_info.py --output-dir data/instrument_metadata
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# Binance public exchangeInfo endpoints (no API key).
BINANCE_SPOT_EXCHANGE_INFO = "https://api.binance.com/api/v3/exchangeInfo"
BINANCE_FUTURES_EXCHANGE_INFO = "https://fapi.binance.com/fapi/v1/exchangeInfo"


def fetch_json(url: str) -> dict:
    """GET url and return JSON. Raises on HTTP/connection error."""
    req = Request(url, headers={"User-Agent": "Mentat-Snapshot/1.0"})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def snapshot_exchange_info(
    date_str: str,
    output_dir: Path,
    force: bool = False,
) -> int:
    """Fetch spot and futures exchangeInfo and write versioned JSON. Returns 0 on success.
    If force is False and both spot and futures JSON files for date_str already exist, skips fetch.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    errors = 0

    spot_path = output_dir / f"binance_spot_exchangeinfo_{date_str}.json"
    futures_path = output_dir / f"binance_futures_exchangeinfo_{date_str}.json"
    if not force and spot_path.is_file() and futures_path.is_file():
        return 0

    # Spot
    try:
        data = fetch_json(BINANCE_SPOT_EXCHANGE_INFO)
        with open(spot_path, "w") as f:
            json.dump(data, f, indent=2)
        print(f"Wrote {spot_path}")
    except (HTTPError, URLError, OSError) as e:
        print(f"[FAIL] Binance spot exchangeInfo: {e}", file=sys.stderr)
        errors += 1

    # Futures
    try:
        data = fetch_json(BINANCE_FUTURES_EXCHANGE_INFO)
        with open(futures_path, "w") as f:
            json.dump(data, f, indent=2)
        print(f"Wrote {futures_path}")
    except (HTTPError, URLError, OSError) as e:
        print(f"[FAIL] Binance futures exchangeInfo: {e}", file=sys.stderr)
        errors += 1

    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Snapshot Binance spot and futures exchangeInfo to versioned JSON."
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Date for filename (YYYY-MM-DD). Default: today UTC.",
    )
    parser.add_argument(
        "--output-dir",
        default="data/instrument_metadata",
        help="Directory for output JSON files (default: data/instrument_metadata)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing JSON files for the date",
    )
    args = parser.parse_args()

    if args.date:
        try:
            datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            print("Invalid --date; use YYYY-MM-DD", file=sys.stderr)
            return 1
        date_str = args.date
    else:
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    return snapshot_exchange_info(date_str, Path(args.output_dir), force=args.force)


if __name__ == "__main__":
    sys.exit(main())
