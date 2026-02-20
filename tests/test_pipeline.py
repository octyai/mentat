# End-to-end pipeline test: load -> features -> label -> split -> train -> backtest -> export.

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from mentat.loaders import load_snapshots
from mentat.pipeline import run_pipeline, PipelineConfig, PipelineResult


def _make_synthetic_parquet(path: str, n_rows: int = 200) -> None:
    """Write a Parquet file with Crank schema by repeating fixture-like rows with varying mid."""
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    df = load_snapshots(fixture_path)
    rows = []
    for i in range(n_rows):
        base = df.iloc[i % len(df)].to_dict()
        shift = 0.01 * (i - n_rows // 2)
        bp = base.get("bid_prices")
        ap = base.get("ask_prices")
        bq = base.get("bid_qtys")
        aq = base.get("ask_qtys")
        rows.append({
            "timestamp": np.uint64(1000 + i),
            "bid_prices": [float(p) + shift for p in (list(bp) if bp is not None else [100.0])],
            "bid_qtys": list(bq) if bq is not None else [1.0],
            "ask_prices": [float(p) + shift for p in (list(ap) if ap is not None else [101.0])],
            "ask_qtys": list(aq) if aq is not None else [1.0],
        })
    # Build PyArrow table with Crank schema (timestamp UInt64, list of float64)
    table = pa.table({
        "timestamp": pa.array([r["timestamp"] for r in rows], type=pa.uint64()),
        "bid_prices": pa.array([r["bid_prices"] for r in rows], type=pa.list_(pa.float64())),
        "bid_qtys": pa.array([r["bid_qtys"] for r in rows], type=pa.list_(pa.float64())),
        "ask_prices": pa.array([r["ask_prices"] for r in rows], type=pa.list_(pa.float64())),
        "ask_qtys": pa.array([r["ask_qtys"] for r in rows], type=pa.list_(pa.float64())),
    })
    pq.write_table(table, path)


def test_run_pipeline_e2e(tmp_path: pytest.TempPathFactory) -> None:
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=parquet_path,
        from_directory=False,
        train_ratio=0.6,
        val_ratio=0.2,
        test_ratio=0.2,
        min_train=30,
        min_val=10,
        min_test=10,
        forward_n_steps=1,
        label_threshold=0.0,
        output_dir=out_dir,
        model_name="test_model",
    )
    result = run_pipeline(config)
    assert isinstance(result, PipelineResult)
    assert result.onnx_path.is_file()
    assert result.feature_config_path.is_file()
    assert result.short_doc_path.is_file()
    assert result.train_result.val_accuracy >= 0
    assert result.backtest_result.num_trades >= 0
    assert result.backtest_result.final_equity == result.backtest_result.net_pnl + 100_000.0


def test_run_pipeline_backtest_gate_raises(tmp_path: pytest.TempPathFactory) -> None:
    """When min_sharpe_for_export is set and backtest Sharpe is below it, pipeline raises."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="test",
        min_train=30,
        min_val=10,
        min_test=10,
        min_sharpe_for_export=999.0,  # unreachable so backtest "fails"
    )
    with pytest.raises(ValueError, match="Backtest validation failed"):
        run_pipeline(config)


def test_run_pipeline_raises_on_too_little_data(tmp_path: pytest.TempPathFactory) -> None:
    parquet_path = tmp_path / "tiny.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=10)
    config = PipelineConfig(
        data_path=parquet_path,
        min_train=100,
        min_val=20,
        min_test=20,
        output_dir=tmp_path / "out",
    )
    with pytest.raises(ValueError):
        run_pipeline(config)


def test_run_pipeline_raises_when_min_samples_per_class_not_met(tmp_path: pytest.TempPathFactory) -> None:
    """When min_samples_per_class is set and one class has too few samples, pipeline raises."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="test",
        min_train=30,
        min_val=10,
        min_test=10,
        min_samples_per_class=9999,  # more than any class in synthetic data
    )
    with pytest.raises(ValueError, match="Label distribution too imbalanced|min_samples_per_class"):
        run_pipeline(config)
