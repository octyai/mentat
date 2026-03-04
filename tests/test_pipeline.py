# End-to-end pipeline test: load -> features -> label -> split -> train -> backtest -> export.

import json
import subprocess
import sys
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
    assert (out_dir / "test_model_feature_importance.json").is_file()
    assert (out_dir / "test_model_feature_stats.json").is_file()
    feature_stats = json.loads((out_dir / "test_model_feature_stats.json").read_text())
    for name in feature_stats:
        assert "mean" in feature_stats[name] and "std" in feature_stats[name]
        assert "q25" in feature_stats[name] and "q50" in feature_stats[name] and "q75" in feature_stats[name]
    doc_text = result.short_doc_path.read_text()
    assert "Feature importance" in doc_text
    assert "## Data symbols" not in doc_text  # single path, no symbol column
    assert result.train_result.val_accuracy >= 0
    assert result.backtest_result.num_trades >= 0
    assert result.backtest_result.final_equity == result.backtest_result.net_pnl + 100_000.0


def test_run_pipeline_multi_symbol_data_paths(tmp_path: pytest.TempPathFactory) -> None:
    """When data_paths is set, pipeline loads multiple files, adds symbol from stem, and documents in short_doc."""
    btc_path = tmp_path / "btc.parquet"
    eth_path = tmp_path / "eth.parquet"
    _make_synthetic_parquet(str(btc_path), n_rows=80)
    _make_synthetic_parquet(str(eth_path), n_rows=80)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=btc_path,
        data_paths=[btc_path, eth_path],
        output_dir=out_dir,
        model_name="multi_model",
        min_train=30,
        min_val=10,
        min_test=10,
    )
    result = run_pipeline(config)
    doc_text = result.short_doc_path.read_text()
    assert "## Data symbols" in doc_text
    assert "btc" in doc_text and "eth" in doc_text


def test_run_pipeline_per_symbol_backtest(tmp_path: pytest.TempPathFactory) -> None:
    """When per_symbol_backtest=True and test set has symbol column, short doc gets Per-symbol backtest section."""
    btc_path = tmp_path / "btc.parquet"
    eth_path = tmp_path / "eth.parquet"
    _make_synthetic_parquet(str(btc_path), n_rows=80)
    _make_synthetic_parquet(str(eth_path), n_rows=80)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=btc_path,
        data_paths=[btc_path, eth_path],
        output_dir=out_dir,
        model_name="ps_model",
        min_train=30,
        min_val=10,
        min_test=10,
        per_symbol_backtest=True,
    )
    result = run_pipeline(config)
    doc_text = result.short_doc_path.read_text()
    assert "## Per-symbol backtest" in doc_text
    assert "btc:" in doc_text or "btc " in doc_text
    assert "eth:" in doc_text or "eth " in doc_text


def test_run_pipeline_cv_folds(tmp_path: pytest.TempPathFactory) -> None:
    """When cv_folds is set, pipeline runs walk-forward CV and writes Cross-validation section and cv_report.json."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=250)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="cv_model",
        min_train=40,
        min_val=20,
        min_test=20,
        cv_folds=3,
    )
    result = run_pipeline(config)
    doc_text = result.short_doc_path.read_text()
    assert "## Cross-validation" in doc_text
    assert "val_accuracy" in doc_text or "3 folds" in doc_text
    cv_report_path = out_dir / "cv_model_cv_report.json"
    assert cv_report_path.is_file()
    cv_report = json.loads(cv_report_path.read_text())
    assert cv_report["n_folds"] == 3
    assert "val_mean" in cv_report and "val_std" in cv_report


def test_run_pipeline_calibrate(tmp_path: pytest.TempPathFactory) -> None:
    """When calibrate=True (classifier), pipeline fits Platt, writes Calibration section and calibration_params.json."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="cal_model",
        min_train=40,
        min_val=20,
        min_test=20,
        calibrate=True,
    )
    result = run_pipeline(config)
    doc_text = result.short_doc_path.read_text()
    assert "## Calibration (Platt)" in doc_text
    assert "A =" in doc_text and "B =" in doc_text
    cal_path = out_dir / "cal_model_calibration_params.json"
    assert cal_path.is_file()
    cal = json.loads(cal_path.read_text())
    assert "A" in cal and "B" in cal


def test_run_pipeline_exports_model_version(tmp_path: pytest.TempPathFactory) -> None:
    """When model_version is set, pipeline writes manifest and short_doc Version section."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="v_model",
        min_train=30,
        min_val=10,
        min_test=10,
        model_version="0.2.0",
    )
    result = run_pipeline(config)
    manifest_path = out_dir / "v_model_manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text())
    assert manifest.get("version") == "0.2.0"
    assert "created_at" in manifest
    assert "## Version" in result.short_doc_path.read_text()
    assert "0.2.0" in result.short_doc_path.read_text()


def test_run_pipeline_writes_data_manifest(tmp_path: pytest.TempPathFactory) -> None:
    """When write_data_manifest=True, pipeline writes data_manifest.json with paths and timestamp range."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="dm_model",
        min_train=30,
        min_val=10,
        min_test=10,
        write_data_manifest=True,
    )
    result = run_pipeline(config)
    manifest_path = out_dir / "dm_model_data_manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["rows_total"] == 200
    assert "timestamp_min" in manifest
    assert "timestamp_max" in manifest
    assert manifest.get("data_path") == str(parquet_path.resolve())


def test_run_pipeline_backtest_scenarios(tmp_path: pytest.TempPathFactory) -> None:
    """When backtest_scenarios is set, pipeline runs stress-test and adds section to short doc."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    out_dir = tmp_path / "models"
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="scenario_model",
        min_train=30,
        min_val=10,
        min_test=10,
        backtest_scenarios=["high_slippage"],
    )
    result = run_pipeline(config)
    doc_text = result.short_doc_path.read_text()
    assert "## Backtest scenarios" in doc_text
    assert "high_slippage" in doc_text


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


def test_pipeline_exports_normalization_when_scaled(tmp_path: pytest.TempPathFactory) -> None:
    """When scale=True, feature config includes normalization (mean/std) from the fitted scaler."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
        scale=True,
    )
    result = run_pipeline(config)
    with open(result.feature_config_path) as f:
        cfg = json.load(f)
    assert "normalization" in cfg
    norm = cfg["normalization"]
    for name in cfg["feature_names"]:
        assert name in norm
        assert "mean" in norm[name]
        assert "std" in norm[name]
        assert isinstance(norm[name]["mean"], (int, float))
        assert isinstance(norm[name]["std"], (int, float))


def test_pipeline_no_normalization_when_not_scaled(tmp_path: pytest.TempPathFactory) -> None:
    """When scale=False, feature config does not include normalization."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
        scale=False,
    )
    result = run_pipeline(config)
    with open(result.feature_config_path) as f:
        cfg = json.load(f)
    assert "feature_names" in cfg
    assert cfg.get("normalization") is None


def test_pipeline_feature_names_override(tmp_path: pytest.TempPathFactory) -> None:
    """When feature_names_override is set, pipeline trains and exports only that subset."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
        feature_names_override=["imbalance", "spread_pct"],
    )
    result = run_pipeline(config)
    with open(result.feature_config_path) as f:
        cfg = json.load(f)
    assert cfg["feature_names"] == ["imbalance", "spread_pct"]
    # ONNX input should have 2 features
    import onnxruntime as ort
    sess = ort.InferenceSession(str(result.onnx_path), providers=["CPUExecutionProvider"])
    shape = sess.get_inputs()[0].shape
    assert len(shape) == 2
    assert shape[1] == 2, f"Expected 2 features in ONNX input, got {shape[1]}"


def test_pipeline_feature_sets(tmp_path: pytest.TempPathFactory) -> None:
    """When feature_sets is set, pipeline uses resolved list (e.g. imbalance,spread) and exports that subset."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
        feature_sets=["imbalance", "spread"],
    )
    result = run_pipeline(config)
    with open(result.feature_config_path) as f:
        cfg = json.load(f)
    assert cfg["feature_names"] == ["imbalance", "spread_pct"]
    import onnxruntime as ort
    sess = ort.InferenceSession(str(result.onnx_path), providers=["CPUExecutionProvider"])
    assert sess.get_inputs()[0].shape[1] == 2


def test_pipeline_estimator_random_forest(tmp_path: pytest.TempPathFactory) -> None:
    """Pipeline with estimator=random_forest trains RandomForestClassifier, exports ONNX and feature importance."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
        estimator="random_forest",
        n_estimators=20,
    )
    result = run_pipeline(config)
    assert result.onnx_path.exists()
    assert result.train_result.hyperparameters.get("estimator") == "random_forest"
    imp_path = tmp_path / "out" / "m_feature_importance.json"
    assert imp_path.is_file()
    imp = json.loads(imp_path.read_text())
    assert set(imp.keys()) == set(result.train_result.feature_names)


def test_pipeline_regressor(tmp_path: pytest.TempPathFactory) -> None:
    """Pipeline with model_type=regressor trains Ridge, exports ONNX and short doc with val_r2/val_mae."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    config = PipelineConfig(
        data_path=parquet_path,
        output_dir=tmp_path / "out",
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
        model_type="regressor",
        alpha=0.5,
    )
    result = run_pipeline(config)
    assert result.train_result.model_type == "regressor"
    assert result.train_result.val_r2 is not None
    assert result.train_result.val_mae is not None
    assert result.onnx_path.exists()
    doc_text = result.short_doc_path.read_text()
    assert "continuous score" in doc_text or "predicted forward return" in doc_text
    assert "val_r2" in doc_text
    assert "val_mae" in doc_text


def test_backtest_parity_script(tmp_path: pytest.TempPathFactory) -> None:
    """backtest_parity_metrics.py runs with pipeline artifacts and writes JSON with BacktestResult fields."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path), n_rows=200)
    out_dir = tmp_path / "out"
    run_pipeline(PipelineConfig(
        data_path=parquet_path,
        output_dir=out_dir,
        model_name="m",
        min_train=30,
        min_val=10,
        min_test=10,
    ))
    onnx_path = out_dir / "m.onnx"
    config_path = out_dir / "m_feature_config.json"
    assert onnx_path.exists() and config_path.exists()
    metrics_path = tmp_path / "metrics.json"
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parent.parent / "examples" / "backtest_parity_metrics.py"),
            "--data",
            str(parquet_path),
            "--onnx",
            str(onnx_path),
            "--feature-config",
            str(config_path),
            "--output",
            str(metrics_path),
        ],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert metrics_path.exists()
    data = json.loads(metrics_path.read_text())
    for key in ("total_pnl", "net_pnl", "sharpe_ratio", "num_trades", "final_equity"):
        assert key in data
