#!/usr/bin/env python3
"""
Download Binance historical data (klines, aggTrades, trades) with checksum validation.

Uses config file for base URL, path template (Vision vs Binance.US), type, symbols,
timeframes (for klines), date range, and output dir. Downloads each zip and its
.CHECKSUM file, verifies hash (SHA256 or MD5). Skips re-download when:
- The zip already exists (unless --force).
- Optional parquet_dir is set and a .parquet file exists at the same relative path
  under parquet_dir (so converted data is not re-downloaded).
Logs failures; exits non-zero in strict mode if any failure.

Usage:
    python scripts/download_binance_historical.py --config scripts/binance_download_config.toml
    python scripts/download_binance_historical.py --config scripts/binance_download_config.toml --force
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# Config load: TOML (tomllib/tomli) or YAML (optional PyYAML)
if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

try:
    import yaml
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False


# --- Config ------------------------------------------------------------------


def load_config(path: str | Path) -> dict[str, Any]:
    """Load TOML or YAML config. Raises FileNotFoundError or ValueError if invalid."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    suffix = path.suffix.lower()
    if suffix in (".yaml", ".yml"):
        if not _HAS_YAML:
            raise ValueError("YAML config requires PyYAML: pip install pyyaml")
        with open(path) as f:
            data = yaml.safe_load(f) or {}
    else:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    required = ("base_url", "path_template", "type", "daily_or_monthly", "symbols", "start_date", "end_date", "output_dir")
    for key in required:
        if key not in data:
            raise ValueError(f"Config missing required key: {key}")
    if data["type"] not in ("klines", "aggTrades", "trades"):
        raise ValueError("config type must be one of: klines, aggTrades, trades")
    if data["daily_or_monthly"] not in ("daily", "monthly"):
        raise ValueError("config daily_or_monthly must be daily or monthly")
    data.setdefault("timeframes", [])
    data.setdefault("strict", False)
    data.setdefault("parquet_dir", None)  # optional: skip zip download if this dir has same path with .parquet
    return data


# --- Checksum -----------------------------------------------------------------

# Binance Vision CHECKSUM: "SHA256_hash  filename" (64 hex chars). Some mirrors use MD5 (32 hex).
CHECKSUM_LINE_RE = re.compile(
    r"^([a-fA-F0-9]{32}|[a-fA-F0-9]{64})\s+(.+)$"
)


def parse_checksum_file(content: str, filename: str) -> str | None:
    """Extract hash for the given filename from CHECKSUM file content.
    Supports SHA256 (64 hex) or MD5 (32 hex). Returns None if no matching line found.
    """
    filename_base = Path(filename).name
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        m = CHECKSUM_LINE_RE.match(line)
        if m:
            hash_val = m.group(1).lower()
            rest = m.group(2).strip()
            if filename_base in rest or filename in rest or rest == filename_base:
                return hash_val
        if len(line) == 64 and re.match(r"^[a-fA-F0-9]{64}$", line):
            return line.lower()
        if len(line) == 32 and re.match(r"^[a-fA-F0-9]{32}$", line):
            return line.lower()
    return None


def compute_file_hash(filepath: Path, length: int = 64) -> str:
    """Compute SHA256 (length=64) or MD5 (length=32) of file. File must exist."""
    if length == 64:
        h = hashlib.sha256()
    else:
        h = hashlib.md5()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().lower()


# --- URL / date iteration ----------------------------------------------------


def date_range(start_date: str, end_date: str, daily_or_monthly: str) -> list[str]:
    """Produce list of date strings (YYYY-MM-DD or YYYY-MM for monthly)."""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")
    out: list[str] = []
    if daily_or_monthly == "daily":
        d = start
        while d <= end:
            out.append(d.strftime("%Y-%m-%d"))
            d += timedelta(days=1)
        return out
    # monthly: first day of each month in range
    d = start.replace(day=1)
    end_first = end.replace(day=1)
    while d <= end_first:
        out.append(d.strftime("%Y-%m"))
        if d.month == 12:
            d = d.replace(year=d.year + 1, month=1)
        else:
            d = d.replace(month=d.month + 1)
    return out


def date_range_monthly_then_daily(
    start_date: str,
    end_date: str,
) -> tuple[list[str], str, list[str], str]:
    """When fetching up to 'latest', use monthly for completed months and daily for the current month.

    Returns (monthly_dates, 'monthly', daily_dates, 'daily'). One of the lists may be empty.
    All datetimes are UTC-aware for consistent comparison.
    """
    utc = timezone.utc
    start = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=utc)
    end = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=utc)
    now = datetime.now(utc)
    this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    # Last complete month (we have full data)
    if this_month_start.month == 1:
        last_complete = this_month_start.replace(year=this_month_start.year - 1, month=12)
    else:
        last_complete = this_month_start.replace(month=this_month_start.month - 1)
    monthly_dates: list[str] = []
    d = start.replace(day=1)
    while d <= last_complete:
        monthly_dates.append(d.strftime("%Y-%m"))
        if d.month == 12:
            d = d.replace(year=d.year + 1, month=1)
        else:
            d = d.replace(month=d.month + 1)
    daily_dates: list[str] = []
    if end >= this_month_start:
        day_start = this_month_start
        if start > day_start:
            day_start = start
        d = day_start
        while d <= end:
            daily_dates.append(d.strftime("%Y-%m-%d"))
            d += timedelta(days=1)
    return (monthly_dates, "monthly", daily_dates, "daily")


def build_zip_url(
    base_url: str,
    path_template: str,
    data_type: str,
    daily_or_monthly: str,
    symbol: str,
    timeframe: str,
    date_str: str,
) -> str:
    """Build zip URL. For trades/aggTrades, timeframe is omitted in path (use '' or 'N/A')."""
    base_url = base_url.rstrip("/")
    # Binance uses date in filename: klines 1m -> 2023-01.zip; daily -> 2023-01-01.zip
    if data_type == "klines" and timeframe:
        date_part = date_str  # YYYY-MM or YYYY-MM-DD
    else:
        date_part = date_str
    path = path_template.format(
        daily_or_monthly=daily_or_monthly,
        type=data_type,
        symbol=symbol,
        timeframe=timeframe or "",
        date=date_part,
    )
    return f"{base_url}/{path}"


# --- Download -----------------------------------------------------------------


def download_to_file(
    url: str,
    dest: Path,
    force: bool,
    skip_if_exists: bool = True,
) -> bool:
    """Download url to dest. Returns True on success or when skipped. Creates parent dirs.
    When skip_if_exists is True (default), does not download if dest already exists (unless force).
    """
    if dest.is_file() and not force and skip_if_exists:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = Request(url, headers={"User-Agent": "Mentat-Binance-Download/1.0"})
        with urlopen(req, timeout=60) as resp:
            data = resp.read()
        dest.write_bytes(data)
        return True
    except (HTTPError, URLError, OSError) as e:
        print(f"[FAIL] download {url}: {e}", file=sys.stderr)
        return False


def verify_and_remove_bad_zip(zip_path: Path, expected_hash: str) -> bool:
    """Verify zip hash (SHA256 or MD5); if mismatch, delete zip and return False."""
    length = len(expected_hash)
    actual = compute_file_hash(zip_path, length=64 if length == 64 else 32)
    if actual == expected_hash:
        return True
    print(f"[FAIL] checksum mismatch {zip_path}: expected {expected_hash}, got {actual}", file=sys.stderr)
    try:
        zip_path.unlink()
    except OSError:
        pass
    return False


def run_download(
    config: dict[str, Any],
    force: bool,
) -> int:
    """Run download loop. Returns 0 on success, 1 if any failure in strict mode."""
    base_url = config["base_url"]
    path_template = config["path_template"]
    data_type = config["type"]
    daily_or_monthly = config["daily_or_monthly"]
    symbols: list[str] = config["symbols"]
    timeframes: list[str] = config.get("timeframes") or []
    start_date = config["start_date"]
    end_date = config["end_date"]
    # Resolve "latest" or "today" to current date (UTC) so we fetch the last available file.
    if isinstance(end_date, str) and end_date.lower() in ("latest", "today"):
        end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_dir = Path(config["output_dir"])
    strict = config.get("strict", False)
    parquet_dir = config.get("parquet_dir")
    parquet_dir_path: Path | None = Path(parquet_dir).resolve() if parquet_dir else None

    if data_type == "klines" and not timeframes:
        print("[WARN] type=klines but no timeframes; use at least one (e.g. 1m)", file=sys.stderr)

    # When end_date is in the current month, use monthly for completed months then daily for current month (so we get latest days).
    use_tail_daily = config.get("use_daily_for_current_month", True)
    segments: list[tuple[list[str], str]] = []  # (date_strings, daily_or_monthly)
    if use_tail_daily and end_date:
        try:
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            now = datetime.now(timezone.utc)
            if end_dt.year == now.year and end_dt.month == now.month:
                mon_dates, _, daily_dates, _ = date_range_monthly_then_daily(start_date, end_date)
                if mon_dates:
                    segments.append((mon_dates, "monthly"))
                if daily_dates:
                    segments.append((daily_dates, "daily"))
        except ValueError:
            pass
    if not segments:
        date_strings = date_range(start_date, end_date, daily_or_monthly)
        segments = [(date_strings, daily_or_monthly)]

    failures = 0

    for symbol in symbols:
        tf_list = timeframes if data_type == "klines" else [""]
        for timeframe in tf_list:
            for date_strings, seg_daily_or_monthly in segments:
                for date_str in date_strings:
                    zip_url = build_zip_url(
                        base_url, path_template, data_type, seg_daily_or_monthly, symbol, timeframe, date_str
                    )
                    checksum_url = zip_url + ".CHECKSUM"
                    zip_name = Path(zip_url).name
                    out_zip = output_dir / data_type / seg_daily_or_monthly / symbol
                    if data_type == "klines" and timeframe:
                        out_zip = out_zip / timeframe
                    out_zip = out_zip / zip_name

                    # Skip if zip already exists (no re-download).
                    if out_zip.is_file() and not force:
                        continue
                    # Skip if optional parquet_dir has corresponding .parquet (data already available).
                    if parquet_dir_path is not None:
                        try:
                            rel = out_zip.relative_to(output_dir)
                            parquet_equivalent = (parquet_dir_path / rel).with_suffix(".parquet")
                            if parquet_equivalent.is_file():
                                continue
                        except ValueError:
                            pass  # out_zip not under output_dir; ignore

                    # Download CHECKSUM first to get expected hash (optional; some mirrors put it beside zip)
                    expected_hash: str | None = None
                    checksum_path = out_zip.with_suffix(out_zip.suffix + ".CHECKSUM")
                    if download_to_file(checksum_url, checksum_path, force):
                        try:
                            content = checksum_path.read_text()
                            expected_hash = parse_checksum_file(content, zip_name)
                        except Exception:
                            pass

                    # Download zip
                    if not download_to_file(zip_url, out_zip, force):
                        failures += 1
                        continue

                    # Verify if we have expected hash
                    if expected_hash and out_zip.is_file():
                        if not verify_and_remove_bad_zip(out_zip, expected_hash):
                            failures += 1
                    elif not expected_hash and out_zip.is_file():
                        print(f"[SKIP] no checksum for {zip_name}; left as-is", file=sys.stderr)

    if strict and failures > 0:
        return 1
    return 0


# --- CLI ---------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download Binance historical data (klines/aggTrades/trades) with checksum validation."
    )
    parser.add_argument(
        "--config",
        default="scripts/binance_download_config.toml",
        help="Path to TOML config (base_url, path_template, type, symbols, timeframes, dates, output_dir)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download even if zip already present",
    )
    parser.add_argument(
        "--start-date",
        default=None,
        help="Override config start_date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--end-date",
        default=None,
        help="Override config end_date (YYYY-MM-DD or 'latest')",
    )
    parser.add_argument(
        "--daily-or-monthly",
        default=None,
        choices=["daily", "monthly"],
        help="Override config daily_or_monthly",
    )
    args = parser.parse_args()
    try:
        config = load_config(args.config)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if args.start_date is not None:
        config["start_date"] = args.start_date
    if args.end_date is not None:
        config["end_date"] = args.end_date
    if args.daily_or_monthly is not None:
        config["daily_or_monthly"] = args.daily_or_monthly
    return run_download(config, args.force)


if __name__ == "__main__":
    sys.exit(main())
