# Parquet snapshot loader; schema matches Crank's BacktestEngine::load_data.
# See docs/DATA_CONTRACTS.md and Crank src/backtest_engine.rs.

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

logger = logging.getLogger(__name__)


# Column names and expectations aligned with Crank's load_data (backtest_engine.rs).
REQUIRED_COLUMNS = ("timestamp", "bid_prices", "bid_qtys", "ask_prices", "ask_qtys")


def load_snapshots(
    path: str | Path,
    *,
    time_min_ms: Optional[int] = None,
    time_max_ms: Optional[int] = None,
    symbol: Optional[str] = None,
) -> pd.DataFrame:
    """Load order-book snapshots from a single Parquet file.

    Schema must match Crank's BacktestEngine::load_data:
    - timestamp: UInt64 (Unix ms or s; document which you use)
    - bid_prices, bid_qtys, ask_prices, ask_qtys: List<Float64>

    Args:
        path: Path to the Parquet file.
        time_min_ms: Optional minimum timestamp (inclusive) for filtering rows.
        time_max_ms: Optional maximum timestamp (inclusive) for filtering rows.
        symbol: Optional symbol to filter by; only applied if Parquet has a 'symbol' column.

    Returns:
        DataFrame with required columns; column names and types preserved.
        Rows are not guaranteed sorted; caller may sort by timestamp.

    Raises:
        ValueError: If the file is missing required columns or has wrong schema.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Parquet file not found: {path}")

    table = pq.read_table(path)
    df = table.to_pandas()

    _validate_schema(df, path)

    if time_min_ms is not None:
        df = df[df["timestamp"] >= time_min_ms]
    if time_max_ms is not None:
        df = df[df["timestamp"] <= time_max_ms]
    if symbol is not None and "symbol" in df.columns:
        df = df[df["symbol"] == symbol]

    result = df.reset_index(drop=True)
    logger.info("loaded %s rows=%d", path, len(result))
    if len(result) > 0:
        logger.debug("timestamp range [%s, %s]", result["timestamp"].min(), result["timestamp"].max())
    return result


def load_snapshots_from_directory(
    dir_path: str | Path,
    *,
    pattern: str = "*.parquet",
    time_min_ms: Optional[int] = None,
    time_max_ms: Optional[int] = None,
    symbol: Optional[str] = None,
    sort_by_timestamp: bool = True,
) -> pd.DataFrame:
    """Load order-book snapshots from all Parquet files in a directory.

    Each file must satisfy the same schema as load_snapshots. Files are
    concatenated; then time/symbol filters are applied.

    Args:
        dir_path: Directory containing Parquet files.
        pattern: Glob pattern for files (default "*.parquet").
        time_min_ms: Optional minimum timestamp (inclusive).
        time_max_ms: Optional maximum timestamp (inclusive).
        symbol: Optional symbol filter if 'symbol' column exists.
        sort_by_timestamp: If True, sort combined rows by timestamp (default True).

    Returns:
        DataFrame with required columns; optionally sorted by timestamp.
    """
    dir_path = Path(dir_path)
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {dir_path}")

    files = sorted(dir_path.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No files matching {pattern} in {dir_path}")

    dfs = []
    for f in files:
        try:
            df = load_snapshots(
                f,
                time_min_ms=time_min_ms,
                time_max_ms=time_max_ms,
                symbol=symbol,
            )
            dfs.append(df)
        except (ValueError, FileNotFoundError) as e:
            raise RuntimeError(f"Failed to load {f}: {e}") from e

    out = pd.concat(dfs, ignore_index=True)
    if sort_by_timestamp:
        out = out.sort_values("timestamp").reset_index(drop=True)
    return out


def load_snapshots_from_paths(
    paths: list[str | Path],
    *,
    time_min_ms: Optional[int] = None,
    time_max_ms: Optional[int] = None,
    symbol: Optional[str] = None,
    add_symbol_from_path: bool = True,
    sort_by_timestamp: bool = True,
) -> pd.DataFrame:
    """Load and concatenate snapshots from multiple Parquet files (multi-symbol run).

    Each file is loaded with load_snapshots; optionally a 'symbol' column is added
    from the file stem (e.g. "btc.parquet" -> "btc") when add_symbol_from_path is True
    and the file does not already have a 'symbol' column. Used for training on
    multiple symbols in one pipeline run.

    Args:
        paths: List of paths to Parquet files.
        time_min_ms: Optional minimum timestamp (inclusive).
        time_max_ms: Optional maximum timestamp (inclusive).
        symbol: Optional symbol filter applied after concat (if 'symbol' column exists).
        add_symbol_from_path: If True, add column 'symbol' from each file stem when missing.
        sort_by_timestamp: If True, sort combined rows by timestamp (default True).

    Returns:
        DataFrame with required columns and optionally 'symbol'; sorted by timestamp if requested.
    """
    if not paths:
        raise ValueError("paths must be non-empty")
    path_list = [Path(p) for p in paths]
    dfs = []
    for p in path_list:
        df = load_snapshots(
            p,
            time_min_ms=time_min_ms,
            time_max_ms=time_max_ms,
            symbol=None,
        )
        if add_symbol_from_path and "symbol" not in df.columns:
            df = df.assign(symbol=p.stem)
        dfs.append(df)
    out = pd.concat(dfs, ignore_index=True)
    if symbol is not None and "symbol" in out.columns:
        out = out[out["symbol"] == symbol]
    if sort_by_timestamp:
        out = out.sort_values("timestamp").reset_index(drop=True)
    return out


def _validate_schema(df: pd.DataFrame, path: Path) -> None:
    """Ensure DataFrame has required columns and expected dtypes for Crank compatibility."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            f"Parquet schema missing required columns (Crank BacktestEngine::load_data): {missing}. Path: {path}"
        )
    # timestamp: expect unsigned 64-bit (pandas may show as uint64 or object if from pyarrow)
    ts_dtype = df["timestamp"].dtype
    if not (pd.api.types.is_unsigned_integer_dtype(ts_dtype) or ts_dtype == object):
        raise ValueError(
            f"Column 'timestamp' must be UInt64; got {ts_dtype}. Path: {path}"
        )
    # List columns: in pandas from pyarrow they often come as object (list) or list dtype
    for col in ("bid_prices", "bid_qtys", "ask_prices", "ask_qtys"):
        if col not in df.columns:
            continue
        sample = df[col].iloc[0] if len(df) else None
        if sample is not None and not isinstance(sample, (list, type(df[col].iloc[0]))):
            try:
                if not hasattr(sample, "__len__") or not all(isinstance(x, (int, float)) for x in sample):
                    raise ValueError(
                        f"Column '{col}' must be List<Float64>; got element type {type(sample)}. Path: {path}"
                    )
            except (TypeError, ValueError):
                raise ValueError(
                    f"Column '{col}' must be List<Float64>. Path: {path}"
                )
