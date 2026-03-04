# Kalshi CSV/JSON data loader and normalizer.

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def normalize_kalshi_csv(path: str | Path) -> pd.DataFrame:
    """Load and normalize a Kalshi CSV export to canonical schema.

    Maps columns: yes_price (cents) -> price (0-1), taker_side -> side,
    count -> size, created_time -> event_ts_ms.
    """
    path = Path(path)
    df = pd.read_csv(path)

    # Map column names to canonical
    col_map = {
        "yes_price": "price_cents",
        "count": "size",
        "taker_side": "side_raw",
        "created_time": "timestamp_str",
        "ticker": "market_id",
    }
    df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})

    # Price: cents -> 0-1
    if "price_cents" in df.columns:
        df["price"] = df["price_cents"].astype(float) / 100.0
    elif "price" in df.columns:
        prices = df["price"].astype(float)
        df["price"] = np.where(prices > 1.0, prices / 100.0, prices)

    # Side: yes/no -> buy/sell
    if "side_raw" in df.columns:
        df["side"] = df["side_raw"].str.lower().map({"yes": "buy", "no": "sell", "buy": "buy", "sell": "sell"}).fillna("buy")
    elif "side" not in df.columns:
        df["side"] = "buy"

    # Size
    if "size" not in df.columns:
        df["size"] = 1.0
    df["size"] = df["size"].astype(float)

    # Timestamp -> ms
    if "timestamp_str" in df.columns:
        def _parse_ts(ts_str: str) -> int:
            try:
                dt = datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
                return int(dt.timestamp() * 1000)
            except (ValueError, TypeError):
                return 0
        df["event_ts_ms"] = df["timestamp_str"].apply(_parse_ts)
    elif "event_ts_ms" not in df.columns:
        df["event_ts_ms"] = 0

    # Market ID
    if "market_id" not in df.columns:
        df["market_id"] = ""

    # Fee per contract (flat)
    df["fee"] = 0.07

    # Select canonical columns
    canonical = ["event_ts_ms", "price", "side", "size", "market_id", "fee"]
    extra = [c for c in df.columns if c not in canonical and c not in col_map.values()]
    result = df[canonical + [c for c in extra if c in df.columns]].copy()
    result = result.sort_values("event_ts_ms").reset_index(drop=True)

    logger.info("loaded kalshi csv: %d rows from %s", len(result), path)
    return result


def load_kalshi_trades(data: list[dict[str, Any]] | pd.DataFrame | str | Path) -> pd.DataFrame:
    """Load Kalshi trades from various sources into canonical DataFrame.

    Args:
        data: CSV path, list of trade dicts, or DataFrame.

    Returns:
        DataFrame with columns: event_ts_ms, price, side, size, market_id, fee.
    """
    if isinstance(data, (str, Path)):
        path = Path(data)
        if path.suffix == ".csv":
            return normalize_kalshi_csv(path)
        elif path.suffix == ".json":
            raw = json.loads(path.read_text())
            if isinstance(raw, list):
                return _normalize_trade_list(raw)
            elif isinstance(raw, dict) and "trades" in raw:
                return _normalize_trade_list(raw["trades"])
    elif isinstance(data, pd.DataFrame):
        return data
    elif isinstance(data, list):
        return _normalize_trade_list(data)
    raise ValueError(f"Cannot load Kalshi trades from: {type(data)}")


def _normalize_trade_list(trades: list[dict[str, Any]]) -> pd.DataFrame:
    """Normalize a list of Kalshi trade dicts."""
    rows = []
    for t in trades:
        # Timestamp
        ts_raw = t.get("created_time", t.get("ts", t.get("event_ts_ms", 0)))
        if isinstance(ts_raw, str):
            try:
                dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                ts_ms = int(dt.timestamp() * 1000)
            except (ValueError, TypeError):
                ts_ms = 0
        else:
            ts_ms = int(ts_raw)

        # Price
        price_raw = t.get("yes_price", t.get("price", 50))
        price = float(price_raw)
        if price > 1.0:
            price /= 100.0

        # Side
        side_raw = str(t.get("taker_side", t.get("side", "yes"))).lower()
        side = "buy" if side_raw in ("yes", "buy") else "sell"

        # Size
        size = float(t.get("count", t.get("size", 1)))

        rows.append({
            "event_ts_ms": ts_ms,
            "price": price,
            "side": side,
            "size": size,
            "market_id": str(t.get("ticker", t.get("market_id", ""))),
            "fee": 0.07,
        })

    df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=["event_ts_ms", "price", "side", "size", "market_id", "fee"])
    return df.sort_values("event_ts_ms").reset_index(drop=True)
