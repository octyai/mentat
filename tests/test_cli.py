# CLI smoke tests: entry point and help.

import subprocess
import sys
from pathlib import Path

import pytest


def test_mentat_help_exits_zero() -> None:
    """CLI --help runs and exits 0."""
    result = subprocess.run(
        [sys.executable, "-m", "mentat", "--help"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0
    assert "data" in result.stdout.lower() or "config" in result.stdout.lower()


def test_mentat_errors_without_data_when_no_config() -> None:
    """CLI without --data and without --config reports error."""
    result = subprocess.run(
        [sys.executable, "-m", "mentat"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode != 0
    assert "data" in result.stderr.lower() or "required" in result.stderr.lower()


def test_mentat_list_models_exits_zero() -> None:
    """Subcommand list-models runs and exits 0."""
    result = subprocess.run(
        [sys.executable, "-m", "mentat", "list-models"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0
    assert "models" in result.stdout.lower() or ".onnx" in result.stdout.lower() or "no " in result.stdout.lower()


def test_mentat_validate_bundle_help() -> None:
    """Subcommand validate-bundle --help runs and exits 0."""
    result = subprocess.run(
        [sys.executable, "-m", "mentat", "validate-bundle", "--help"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0
    assert "validate-bundle" in result.stdout or "onnx" in result.stdout.lower()


def test_mentat_validate_bundle_after_pipeline(tmp_path: Path) -> None:
    """After running pipeline, validate-bundle --model-name passes."""
    from mentat.loaders import load_snapshots
    from mentat.pipeline import run_pipeline, PipelineConfig

    import pyarrow as pa
    import pyarrow.parquet as pq

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    if not fixture_path.is_file():
        pytest.skip("fixtures/snapshots.parquet not found")
    df = load_snapshots(fixture_path)
    n_rows = 200
    rows = []
    for i in range(n_rows):
        base = df.iloc[i % len(df)].to_dict()
        shift = 0.01 * (i - n_rows // 2)
        bp, ap = base.get("bid_prices"), base.get("ask_prices")
        bq, aq = base.get("bid_qtys"), base.get("ask_qtys")
        rows.append({
            "timestamp": 1000 + i,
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
    data_path = tmp_path / "data.parquet"
    pq.write_table(table, data_path)
    out_dir = tmp_path / "models"
    run_pipeline(PipelineConfig(
        data_path=data_path,
        output_dir=out_dir,
        model_name="bundle_model",
        min_train=30,
        min_val=10,
        min_test=10,
    ))
    result = subprocess.run(
        [sys.executable, "-m", "mentat", "validate-bundle", "--model-name", "bundle_model", "--output-dir", str(out_dir)],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0
    assert "Bundle OK" in result.stdout or "shapes" in result.stdout.lower()


def test_mentat_bundle_after_pipeline(tmp_path: Path) -> None:
    """After running pipeline, bundle --model-name creates dir or zip."""
    from mentat.loaders import load_snapshots
    from mentat.pipeline import run_pipeline, PipelineConfig

    import pyarrow as pa
    import pyarrow.parquet as pq

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    if not fixture_path.is_file():
        pytest.skip("fixtures/snapshots.parquet not found")
    df = load_snapshots(fixture_path)
    n_rows = 200
    rows = []
    for i in range(n_rows):
        base = df.iloc[i % len(df)].to_dict()
        shift = 0.01 * (i - n_rows // 2)
        bp, ap = base.get("bid_prices"), base.get("ask_prices")
        bq, aq = base.get("bid_qtys"), base.get("ask_qtys")
        rows.append({
            "timestamp": 1000 + i,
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
    data_path = tmp_path / "data.parquet"
    pq.write_table(table, data_path)
    out_dir = tmp_path / "models"
    run_pipeline(PipelineConfig(
        data_path=data_path,
        output_dir=out_dir,
        model_name="bundle_model",
        min_train=30,
        min_val=10,
        min_test=10,
    ))
    bundle_dir = tmp_path / "bundle_out"
    result = subprocess.run(
        [sys.executable, "-m", "mentat", "bundle", "--model-name", "bundle_model", "--output-dir", str(out_dir), "--out", str(bundle_dir)],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0
    assert (bundle_dir / "bundle_model.onnx").is_file()
    assert (bundle_dir / "bundle_model_feature_config.json").is_file()
    assert (bundle_dir / "bundle_model_short_doc.md").is_file()
    # ZIP
    zip_path = tmp_path / "bundle_out.zip"
    result2 = subprocess.run(
        [sys.executable, "-m", "mentat", "bundle", "--model-name", "bundle_model", "--output-dir", str(out_dir), "--out", str(zip_path)],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result2.returncode == 0
    assert zip_path.is_file()
    import zipfile
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    assert "bundle_model.onnx" in names
    assert "bundle_model_feature_config.json" in names
    assert "bundle_model_short_doc.md" in names
