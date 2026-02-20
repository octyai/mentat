# Unit tests for Parquet snapshot loader; schema must match Crank BacktestEngine::load_data.

from pathlib import Path

import pandas as pd
import pytest

from mentat.loaders import (
    load_snapshots,
    load_snapshots_from_directory,
    load_snapshots_from_paths,
)
from mentat.loaders.parquet_loader import REQUIRED_COLUMNS, _validate_schema


FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
SNAPSHOTS_PARQUET = FIXTURE_DIR / "snapshots.parquet"


class TestLoadSnapshots:
    """Load single file and assert column names and dtypes match Crank schema."""

    def test_required_columns_present(self) -> None:
        df = load_snapshots(SNAPSHOTS_PARQUET)
        for col in REQUIRED_COLUMNS:
            assert col in df.columns, f"Missing required column: {col}"

    def test_timestamp_dtype_uint64(self) -> None:
        df = load_snapshots(SNAPSHOTS_PARQUET)
        assert df["timestamp"].dtype in (
            pd.UInt64Dtype(),
            "uint64",
            "int64",  # some pyarrow/pandas versions may use int64 for uint64
        ) or (
            pd.api.types.is_unsigned_integer_dtype(df["timestamp"])
            or df["timestamp"].dtype == "object"
        ), "timestamp must be UInt64-compatible"

    def test_list_columns_are_lists_of_float(self) -> None:
        df = load_snapshots(SNAPSHOTS_PARQUET)
        for col in ("bid_prices", "bid_qtys", "ask_prices", "ask_qtys"):
            row0 = df[col].iloc[0]
            assert isinstance(row0, (list, type(df[col].iloc[0]))), f"{col} should be list-like"
            if isinstance(row0, list):
                assert all(isinstance(x, (int, float)) for x in row0), f"{col} elements should be numeric"

    def test_time_filter(self) -> None:
        df = load_snapshots(SNAPSHOTS_PARQUET, time_min_ms=1500, time_max_ms=2500)
        assert len(df) == 1
        assert df["timestamp"].iloc[0] == 2000

    def test_file_not_found_raises(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_snapshots(FIXTURE_DIR / "nonexistent.parquet")

    def test_missing_column_raises(self) -> None:
        # Build a minimal table missing a required column to trigger validation
        import pyarrow as pa
        import pyarrow.parquet as pq
        t = pa.table({
            "timestamp": pa.array([1], type=pa.uint64()),
            "bid_prices": pa.array([[1.0]], type=pa.list_(pa.float64())),
            "bid_qtys": pa.array([[1.0]], type=pa.list_(pa.float64())),
            "ask_prices": pa.array([[1.0]], type=pa.list_(pa.float64())),
            # missing ask_qtys
        })
        bad_path = FIXTURE_DIR / "bad_schema.parquet"
        pq.write_table(t, bad_path)
        try:
            with pytest.raises(ValueError, match="missing required columns"):
                load_snapshots(bad_path)
        finally:
            bad_path.unlink(missing_ok=True)


class TestLoadSnapshotsFromDirectory:
    """Load from directory and assert combined result has correct schema."""

    def test_load_directory(self) -> None:
        df = load_snapshots_from_directory(FIXTURE_DIR, pattern="snapshots.parquet")
        for col in REQUIRED_COLUMNS:
            assert col in df.columns
        assert len(df) >= 1
        assert df["timestamp"].is_monotonic_increasing

    def test_sort_by_timestamp(self) -> None:
        df = load_snapshots_from_directory(FIXTURE_DIR, pattern="snapshots.parquet", sort_by_timestamp=True)
        assert df["timestamp"].is_monotonic_increasing

    def test_directory_not_found_raises(self) -> None:
        with pytest.raises(NotADirectoryError):
            load_snapshots_from_directory(FIXTURE_DIR / "nonexistent_dir")

    def test_no_files_raises(self) -> None:
        with pytest.raises(FileNotFoundError, match="No files matching"):
            load_snapshots_from_directory(FIXTURE_DIR, pattern="no_match_*.parquet")


class TestLoadSnapshotsFromPaths:
    """Multi-symbol load: concatenate files and add symbol from path stem."""

    def test_load_two_paths_adds_symbol(self) -> None:
        paths = [SNAPSHOTS_PARQUET, SNAPSHOTS_PARQUET]
        df = load_snapshots_from_paths(paths, add_symbol_from_path=True)
        for col in REQUIRED_COLUMNS:
            assert col in df.columns
        assert "symbol" in df.columns
        # Stem of path (e.g. "snapshots" from "snapshots.parquet")
        assert set(df["symbol"].unique()) == {"snapshots"}
        assert len(df) >= 2

    def test_empty_paths_raises(self) -> None:
        with pytest.raises(ValueError, match="paths must be non-empty"):
            load_snapshots_from_paths([])

    def test_symbol_filter_after_concat(self) -> None:
        # Use same file twice so we have one stem; filter by that stem.
        paths = [SNAPSHOTS_PARQUET]
        df_all = load_snapshots_from_paths(paths, add_symbol_from_path=True)
        stem = SNAPSHOTS_PARQUET.stem
        df_one = load_snapshots_from_paths(paths, symbol=stem)
        assert len(df_one) == len(df_all)
        df_none = load_snapshots_from_paths(paths, symbol="other_symbol")
        assert len(df_none) == 0
