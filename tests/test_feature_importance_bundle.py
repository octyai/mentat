# Tests for feature importance bundle: fold importances, stability, per-regime, bundle builder.

import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from mentat.features.importance import (
    build_feature_importance_bundle,
    compute_fold_importances,
    compute_importance_stability,
    compute_regime_importances,
    generate_importance_report,
)
from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle


FEATURE_NAMES = ["f1", "f2", "f3", "f4"]


def _make_data(n: int = 500, seed: int = 42):
    """Create synthetic X, y for importance tests."""
    rng = np.random.RandomState(seed)
    X = rng.randn(n, len(FEATURE_NAMES))
    # f1 is actually predictive
    y = np.where(X[:, 0] + 0.3 * X[:, 1] + rng.randn(n) * 0.5 > 0, 1.0, -1.0)
    return X, y


def _make_synthetic_parquet(path: str, n_rows: int = 300) -> None:
    """Write a Parquet file with Crank schema for integration tests."""
    from mentat.loaders import load_snapshots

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


# ---- Task 1: compute_fold_importances ----

def test_fold_importances_returns_n_folds() -> None:
    """Returns one importance dict per fold."""
    X, y = _make_data()
    result = compute_fold_importances(X, y, FEATURE_NAMES, n_folds=3, random_state=42)
    assert len(result) == 3


def test_fold_importances_all_features_present() -> None:
    """Each fold dict has all feature names."""
    X, y = _make_data()
    result = compute_fold_importances(X, y, FEATURE_NAMES, n_folds=3, random_state=42)
    for fold_imp in result:
        assert set(fold_imp.keys()) == set(FEATURE_NAMES)


def test_fold_importances_values_nonnegative() -> None:
    """All importance values >= 0."""
    X, y = _make_data()
    result = compute_fold_importances(X, y, FEATURE_NAMES, n_folds=3, random_state=42)
    for fold_imp in result:
        assert all(v >= 0 for v in fold_imp.values())


# ---- Task 2: compute_importance_stability ----

def test_stability_scores_range() -> None:
    """Stability scores are in [0, 1]."""
    X, y = _make_data()
    fold_imps = compute_fold_importances(X, y, FEATURE_NAMES, n_folds=3, random_state=42)
    stability = compute_importance_stability(fold_imps, FEATURE_NAMES)
    for score in stability["per_feature"].values():
        assert 0.0 <= score <= 1.0


def test_stability_identical_folds() -> None:
    """Identical folds produce stability ~1.0."""
    fake_imp = {"f1": 1.0, "f2": 0.5, "f3": 0.3, "f4": 0.1}
    fold_imps = [fake_imp, fake_imp, fake_imp]
    stability = compute_importance_stability(fold_imps, FEATURE_NAMES)
    # All same ranking → perfect correlation
    assert stability["mean_stability"] >= 0.99


def test_stability_has_required_keys() -> None:
    """Stability dict has per_feature and mean_stability."""
    X, y = _make_data()
    fold_imps = compute_fold_importances(X, y, FEATURE_NAMES, n_folds=3, random_state=42)
    stability = compute_importance_stability(fold_imps, FEATURE_NAMES)
    assert "per_feature" in stability
    assert "mean_stability" in stability
    assert set(stability["per_feature"].keys()) == set(FEATURE_NAMES)


# ---- Task 3: compute_regime_importances ----

def test_regime_importances_all_regimes() -> None:
    """Returns importance dicts for each regime with enough data."""
    X, y = _make_data(n=500)
    # Assign regimes: first half = regime 1, second half = regime 2
    regime_ids = np.array([1.0] * 250 + [2.0] * 250)
    result = compute_regime_importances(
        X, y, FEATURE_NAMES, regime_ids,
        regime_names={1: "low_vol", 2: "high_vol"},
        random_state=42,
    )
    assert "low_vol" in result
    assert "high_vol" in result


def test_regime_importances_nonempty() -> None:
    """Per-regime importance dicts are non-empty."""
    X, y = _make_data(n=500)
    regime_ids = np.array([1.0] * 250 + [2.0] * 250)
    result = compute_regime_importances(
        X, y, FEATURE_NAMES, regime_ids,
        regime_names={1: "r1", 2: "r2"},
        random_state=42,
    )
    for regime_name, imp in result.items():
        assert len(imp) > 0
        assert all(v >= 0 for v in imp.values())


# ---- Task 5: report ----

def test_report_sections() -> None:
    """Report contains expected section headers."""
    X, y = _make_data()
    fold_imps = compute_fold_importances(X, y, FEATURE_NAMES, n_folds=3, random_state=42)
    overall = fold_imps[0]
    stability = compute_importance_stability(fold_imps, FEATURE_NAMES)
    report = generate_importance_report(
        FEATURE_NAMES, overall, fold_imps, stability, None, "abs_coef", top_k=4,
    )
    assert "# Feature Importance Report" in report
    assert "## Method" in report
    assert "## Top-" in report
    assert "## Stability Across Folds" in report


# ---- Task 4 & 7: build_feature_importance_bundle + validate ----

def test_build_bundle_files(tmp_path) -> None:
    """Bundle directory contains expected files."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path))
    bundle_dir = tmp_path / "bundle"

    build_feature_importance_bundle(
        data_path=parquet_path,
        output_dir=bundle_dir,
        n_folds=3,
        random_state=42,
    )

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "feature_importance_bundle.json").is_file()


def test_build_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for feature_importance type."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path))
    bundle_dir = tmp_path / "bundle"

    build_feature_importance_bundle(
        data_path=parquet_path,
        output_dir=bundle_dir,
        n_folds=3,
        random_state=42,
    )

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.FEATURE_IMPORTANCE


def test_build_bundle_deterministic(tmp_path) -> None:
    """Same seed produces same top-k rankings."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path))

    bundle_dir1 = tmp_path / "b1"
    bundle_dir2 = tmp_path / "b2"

    build_feature_importance_bundle(data_path=parquet_path, output_dir=bundle_dir1, n_folds=3, random_state=42)
    build_feature_importance_bundle(data_path=parquet_path, output_dir=bundle_dir2, n_folds=3, random_state=42)

    d1 = json.loads((bundle_dir1 / "feature_importance_bundle.json").read_text())
    d2 = json.loads((bundle_dir2 / "feature_importance_bundle.json").read_text())
    assert d1["top_k"] == d2["top_k"]


def test_build_bundle_json_content(tmp_path) -> None:
    """feature_importance_bundle.json has expected keys."""
    parquet_path = tmp_path / "data.parquet"
    _make_synthetic_parquet(str(parquet_path))
    bundle_dir = tmp_path / "bundle"

    build_feature_importance_bundle(
        data_path=parquet_path,
        output_dir=bundle_dir,
        n_folds=3,
        name="test_fi",
        random_state=42,
    )

    data = json.loads((bundle_dir / "feature_importance_bundle.json").read_text())
    assert "method" in data
    assert "overall_importance" in data
    assert "fold_importances" in data
    assert "stability" in data
    assert "feature_names" in data
    assert "top_k" in data
