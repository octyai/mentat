# Canonical trade event schema for strategy inference.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Session boundaries (UTC hours)
SESSION_BOUNDARIES = {
    "asia": (0, 8),
    "europe": (8, 14),
    "us": (14, 21),
    "late": (21, 24),
}


@dataclass
class TradeEvent:
    """Canonical trade event — normalized from any source format."""

    event_ts_ms: int
    market_id: str
    instrument: str  # e.g. "BTC-UP-15M", slug, condition_id
    side: str  # "buy" or "sell"
    price: float
    size: float
    realized_pnl: float = 0.0
    fees: float = 0.0
    time_to_expiry_ms: int | None = None
    outcome: str | None = None  # "win", "loss", or None if still open
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_polymarket_trades(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize Polymarket closed-position data to canonical schema.

    Expected input columns (flexible naming):
        - timestamp / event_ts_ms / ts
        - slug / condition_id / market_id
        - avg_price / price
        - total_bought / size / qty
        - realized_pnl / pnl
        - outcome / outcome_index
        - title / instrument

    Returns:
        DataFrame with canonical columns.
    """
    out = pd.DataFrame()

    # Timestamp
    for col in ["event_ts_ms", "timestamp", "ts"]:
        if col in df.columns:
            ts = df[col]
            # Auto-detect: if max < 1e12, assume seconds → convert to ms
            if ts.max() < 1e12:
                ts = (ts * 1000).astype(np.int64)
            out["event_ts_ms"] = ts.astype(np.int64)
            break
    else:
        raise ValueError("No timestamp column found (expected event_ts_ms, timestamp, or ts)")

    # Market ID
    for col in ["market_id", "condition_id", "slug"]:
        if col in df.columns:
            out["market_id"] = df[col].astype(str)
            break
    else:
        out["market_id"] = "unknown"

    # Instrument
    for col in ["instrument", "title", "slug"]:
        if col in df.columns:
            out["instrument"] = df[col].astype(str)
            break
    else:
        out["instrument"] = out.get("market_id", "unknown")

    # Side
    if "side" in df.columns:
        out["side"] = df["side"].astype(str).str.lower()
    elif "outcome_index" in df.columns:
        # outcome_index 0 = YES (buy), 1 = NO (sell) in Polymarket
        out["side"] = np.where(df["outcome_index"] == 0, "buy", "sell")
    else:
        out["side"] = "buy"

    # Price
    for col in ["price", "avg_price", "cur_price"]:
        if col in df.columns:
            out["price"] = df[col].astype(np.float64)
            break
    else:
        out["price"] = 0.0

    # Size
    for col in ["size", "qty", "total_bought"]:
        if col in df.columns:
            out["size"] = df[col].astype(np.float64)
            break
    else:
        out["size"] = 0.0

    # Realized PnL
    for col in ["realized_pnl", "pnl"]:
        if col in df.columns:
            out["realized_pnl"] = df[col].astype(np.float64)
            break
    else:
        out["realized_pnl"] = 0.0

    # Fees
    if "fees" in df.columns:
        out["fees"] = df["fees"].astype(np.float64)
    else:
        out["fees"] = 0.0

    # Outcome
    if "outcome" in df.columns:
        out["outcome"] = df["outcome"].astype(str)
    else:
        out["outcome"] = np.where(out["realized_pnl"] > 0, "win", "loss")

    out = out.sort_values("event_ts_ms").reset_index(drop=True)
    logger.info("normalized %d trade events", len(out))
    return out


def load_trade_events(path: Path) -> pd.DataFrame:
    """Load trade events from CSV, JSON, or Parquet and normalize.

    Returns:
        DataFrame with canonical columns.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Trade data file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".parquet":
        df = pd.read_parquet(path)
    elif suffix == ".csv":
        df = pd.read_csv(path)
    elif suffix == ".json":
        df = pd.read_json(path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}")

    return normalize_polymarket_trades(df)


def derive_time_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived time fields to normalized trade events.

    Adds:
        - datetime: pandas Timestamp
        - hour: UTC hour (0-23)
        - dow: day of week (0=Mon, 6=Sun)
        - session: asia/europe/us/late
        - delta_t_ms: milliseconds since previous trade
    """
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["event_ts_ms"], unit="ms", utc=True)
    out["hour"] = out["datetime"].dt.hour
    out["dow"] = out["datetime"].dt.dayofweek

    # Session
    def _session(h: int) -> str:
        for name, (start, end) in SESSION_BOUNDARIES.items():
            if start <= h < end:
                return name
        return "late"

    out["session"] = out["hour"].apply(_session)

    # Inter-trade interval
    out["delta_t_ms"] = out["event_ts_ms"].diff().fillna(0).astype(np.int64)

    return out
