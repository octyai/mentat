# Hyperparameter search: grid and random over pipeline config.

from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from mentat.loaders import load_snapshots
from mentat.pipeline.run import PipelineConfig, run_pipeline
from mentat.tuning.search import TUNEABLE_PARAMS, run_grid_search, run_random_search


def _make_synthetic_parquet(path: Path, n_rows: int = 200) -> None:
    """Parquet with Crank schema and varying book so labels have both classes (like test_pipeline)."""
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
    table = pa.table({
        "timestamp": pa.array([r["timestamp"] for r in rows], type=pa.uint64()),
        "bid_prices": pa.array([r["bid_prices"] for r in rows], type=pa.list_(pa.float64())),
        "bid_qtys": pa.array([r["bid_qtys"] for r in rows], type=pa.list_(pa.float64())),
        "ask_prices": pa.array([r["ask_prices"] for r in rows], type=pa.list_(pa.float64())),
        "ask_qtys": pa.array([r["ask_qtys"] for r in rows], type=pa.list_(pa.float64())),
    })
    pq.write_table(table, path)


def test_tuneable_params_known() -> None:
    """TUNEABLE_PARAMS includes C, alpha, forward_n_steps."""
    assert "C" in TUNEABLE_PARAMS
    assert "alpha" in TUNEABLE_PARAMS
    assert "forward_n_steps" in TUNEABLE_PARAMS
    assert TUNEABLE_PARAMS["C"] is float
    assert TUNEABLE_PARAMS["forward_n_steps"] is int


def test_grid_search_two_trials(tmp_path: pytest.TempPathFactory) -> None:
    """Grid search with C=[0.1, 1.0] runs 2 trials and returns best."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(parquet_path, n_rows=200)
    out_dir = tmp_path / "models"
    base = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="m",
        train_ratio=0.6,
        val_ratio=0.2,
        test_ratio=0.2,
        min_train=30,
        min_val=10,
        min_test=10,
    )
    search_space = {"C": [0.1, 1.0]}
    best_config, best_result, trials = run_grid_search(
        base,
        search_space,
        metric="sharpe_ratio",
        keep_trials=True,
    )
    assert len(trials) == 2
    assert sum(t.success for t in trials) >= 1
    assert best_result.backtest_result.sharpe_ratio is not None
    assert (out_dir / "m.onnx").is_file()
    assert (out_dir / "tune_report.json").is_file()
    assert best_config.output_dir == out_dir
    assert (out_dir / "trial_0").is_dir()
    assert (out_dir / "trial_1").is_dir()


def test_random_search_respects_n_trials(tmp_path: pytest.TempPathFactory) -> None:
    """Random search with n_trials=2 runs at most 2 trials."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(parquet_path, n_rows=200)
    out_dir = tmp_path / "models"
    base = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="m",
        train_ratio=0.6,
        val_ratio=0.2,
        test_ratio=0.2,
        min_train=30,
        min_val=10,
        min_test=10,
    )
    search_space = {"C": [0.1, 0.5, 1.0, 5.0, 10.0]}
    best_config, best_result, trials = run_random_search(
        base,
        search_space,
        n_trials=2,
        random_state=42,
        keep_trials=True,
    )
    assert len(trials) == 2
    assert (out_dir / "m.onnx").is_file()
    assert (out_dir / "tune_report.json").is_file()
