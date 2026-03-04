# Tests for regime analytics bundle exports and parity.

import json

import numpy as np
import pandas as pd
import pytest

from mentat.export.artifact_schema import BundleType
from mentat.export.bundle_validator import validate_bundle
from mentat.export.regimes import (
    build_regime_bundle,
    compute_persistence_stats,
    compute_transition_matrix,
    export_regime_labels,
    export_regime_rules,
    export_transition_matrix,
    extract_episodes,
    generate_regime_report,
)
from mentat.labeling.regimes import RegimeEvaluator


def _make_ohlcv(n: int = 500, seed: int = 42) -> pd.DataFrame:
    """Create synthetic OHLCV data with enough rows for indicator pipeline."""
    rng = np.random.RandomState(seed)
    close = 100.0 + np.cumsum(rng.randn(n) * 0.5)
    close = np.maximum(close, 10.0)  # keep positive
    high = close + rng.uniform(0.1, 2.0, n)
    low = close - rng.uniform(0.1, 2.0, n)
    opn = close + rng.randn(n) * 0.3
    volume = rng.uniform(1000, 5000, n)
    ts = pd.date_range("2020-01-01", periods=n, freq="1D")
    return pd.DataFrame(
        {"timestamp": ts, "open": opn, "high": high, "low": low, "close": close, "volume": volume}
    )


def _make_definitions() -> list[dict]:
    """Minimal regime definitions for testing."""
    return [
        {
            "id": 1,
            "name": "low_vol",
            "rules": [{"feature": "rv_pctl", "expression": "< 40"}],
        },
        {
            "id": 2,
            "name": "high_vol",
            "rules": [{"feature": "rv_pctl", "expression": ">= 60"}],
        },
    ]


def _write_definitions(tmp_path, definitions=None):
    definitions = definitions or _make_definitions()
    p = tmp_path / "regime_definitions.json"
    p.write_text(json.dumps(definitions, indent=2))
    return p


def _label_data(tmp_path):
    """Run feature pipeline + labeling, return labeled_df."""
    from mentat.features.indicators import feature_pipeline

    df = _make_ohlcv()
    defs_path = _write_definitions(tmp_path)
    df = feature_pipeline(df, is_daily=True)
    evaluator = RegimeEvaluator(str(defs_path))
    return evaluator.label_dataframe(df), defs_path


# ---- Task 1: regime_rules.json round-trip ----

def test_export_regime_rules_round_trip(tmp_path) -> None:
    """Write rules JSON, load with RegimeEvaluator, verify rules match."""
    defs_path = _write_definitions(tmp_path)
    output = tmp_path / "out" / "regime_rules.json"
    export_regime_rules(defs_path, output)

    assert output.is_file()
    loaded = json.loads(output.read_text())
    original = json.loads(defs_path.read_text())
    assert loaded == original


def test_export_regime_rules_evaluator_loads(tmp_path) -> None:
    """Exported regime_rules.json can be loaded by RegimeEvaluator."""
    defs_path = _write_definitions(tmp_path)
    output = tmp_path / "out" / "regime_rules.json"
    export_regime_rules(defs_path, output)
    evaluator = RegimeEvaluator(str(output))
    assert len(evaluator.regimes) == 2


# ---- Task 2: regime_labels.parquet ----

def test_export_regime_labels_schema(tmp_path) -> None:
    """Parquet has expected columns and correct row count."""
    labeled_df, _ = _label_data(tmp_path)
    output = tmp_path / "labels.parquet"
    export_regime_labels(labeled_df, output)

    assert output.is_file()
    loaded = pd.read_parquet(output)
    assert "regime_id" in loaded.columns
    assert "regime_name" in loaded.columns
    assert len(loaded) == len(labeled_df)


def test_export_regime_labels_readable(tmp_path) -> None:
    """Exported parquet is readable and has non-null regime labels."""
    labeled_df, _ = _label_data(tmp_path)
    output = tmp_path / "labels.parquet"
    export_regime_labels(labeled_df, output)
    loaded = pd.read_parquet(output)
    assert loaded["regime_name"].notna().any()


# ---- Task 3: transition_matrix.json ----

def test_export_transition_matrix_rows_sum(tmp_path) -> None:
    """Transition probability rows sum to ~1.0."""
    labeled_df, _ = _label_data(tmp_path)
    episodes = extract_episodes(labeled_df, is_daily=True)

    if len(episodes) < 2:
        pytest.skip("Not enough episodes for transition matrix")

    output = tmp_path / "transition_matrix.json"
    export_transition_matrix(episodes, output)

    data = json.loads(output.read_text())
    probs = data["probabilities"]
    for from_regime, row in probs.items():
        row_sum = sum(row.values())
        assert abs(row_sum - 1.0) < 0.01, f"Row {from_regime} sums to {row_sum}"


def test_export_transition_matrix_deterministic(tmp_path) -> None:
    """Same input produces same transition matrix."""
    labeled_df, _ = _label_data(tmp_path)
    episodes = extract_episodes(labeled_df, is_daily=True)

    if len(episodes) < 2:
        pytest.skip("Not enough episodes")

    out1 = tmp_path / "tm1.json"
    out2 = tmp_path / "tm2.json"
    export_transition_matrix(episodes, out1)
    export_transition_matrix(episodes, out2)
    assert out1.read_text() == out2.read_text()


def test_export_transition_matrix_has_regime_names(tmp_path) -> None:
    """Exported transition matrix includes regime name mapping."""
    labeled_df, _ = _label_data(tmp_path)
    episodes = extract_episodes(labeled_df, is_daily=True)

    if len(episodes) < 2:
        pytest.skip("Not enough episodes")

    output = tmp_path / "tm.json"
    export_transition_matrix(episodes, output)
    data = json.loads(output.read_text())
    assert "regime_names" in data


# ---- Task 4: build_regime_bundle ----

def test_build_regime_bundle_files(tmp_path) -> None:
    """Bundle directory contains all expected files."""
    df = _make_ohlcv()
    data_path = tmp_path / "data.parquet"
    df.to_parquet(data_path, index=False)
    defs_path = _write_definitions(tmp_path)
    bundle_dir = tmp_path / "bundle"

    build_regime_bundle(data_path, defs_path, bundle_dir, is_daily=True)

    assert (bundle_dir / "bundle.json").is_file()
    assert (bundle_dir / "report.md").is_file()
    assert (bundle_dir / "regime_rules.json").is_file()
    assert (bundle_dir / "regime_labels.parquet").is_file()
    assert (bundle_dir / "regime_stats.json").is_file()
    assert (bundle_dir / "transition_matrix.json").is_file()


def test_build_regime_bundle_validates(tmp_path) -> None:
    """Bundle passes validate_bundle for regime type."""
    df = _make_ohlcv()
    data_path = tmp_path / "data.parquet"
    df.to_parquet(data_path, index=False)
    defs_path = _write_definitions(tmp_path)
    bundle_dir = tmp_path / "bundle"

    build_regime_bundle(data_path, defs_path, bundle_dir, is_daily=True)

    bundle = validate_bundle(bundle_dir)
    assert bundle.bundle_type == BundleType.REGIME


def test_build_regime_bundle_json_metadata(tmp_path) -> None:
    """bundle.json has correct bundle_type and dataset_hash."""
    df = _make_ohlcv()
    data_path = tmp_path / "data.parquet"
    df.to_parquet(data_path, index=False)
    defs_path = _write_definitions(tmp_path)
    bundle_dir = tmp_path / "bundle"

    build_regime_bundle(data_path, defs_path, bundle_dir, is_daily=True, name="test_regime")

    raw = json.loads((bundle_dir / "bundle.json").read_text())
    assert raw["bundle_type"] == "regime"
    assert raw["name"] == "test_regime"
    assert raw["dataset_hash"] is not None


# ---- Task 5: report.md ----

def test_regime_report_sections(tmp_path) -> None:
    """Report contains expected section headers."""
    labeled_df, defs_path = _label_data(tmp_path)
    episodes = extract_episodes(labeled_df, is_daily=True)
    persistence = compute_persistence_stats(episodes)
    transitions = compute_transition_matrix(episodes)
    definitions = json.loads(defs_path.read_text())

    report = generate_regime_report(labeled_df, episodes, persistence, transitions, definitions, True)

    assert "# Regime Analytics Report" in report
    assert "## Summary" in report
    assert "## Regime Distribution" in report
    assert "## Episode Statistics" in report
    assert "## Transition Probabilities" in report
    assert "## Regime Definitions" in report


def test_regime_report_nonempty_tables(tmp_path) -> None:
    """Report tables have data rows."""
    labeled_df, defs_path = _label_data(tmp_path)
    episodes = extract_episodes(labeled_df, is_daily=True)
    persistence = compute_persistence_stats(episodes)
    transitions = compute_transition_matrix(episodes)
    definitions = json.loads(defs_path.read_text())

    report = generate_regime_report(labeled_df, episodes, persistence, transitions, definitions, True)

    # Should have table rows (lines with | delimiters beyond header/separator)
    table_rows = [l for l in report.split("\n") if l.startswith("|") and "---" not in l and "From" not in l and "Regime" not in l and "Pct" not in l and "Episodes" not in l]
    assert len(table_rows) > 0


# ---- Task 8: Parity test ----

def test_parity_labels_from_exported_rules(tmp_path) -> None:
    """Labels from exported regime_rules.json match original labels exactly."""
    from mentat.features.indicators import feature_pipeline

    # Generate data and label
    df = _make_ohlcv()
    defs_path = _write_definitions(tmp_path)
    df = feature_pipeline(df, is_daily=True)
    evaluator_orig = RegimeEvaluator(str(defs_path))
    original_labels = evaluator_orig.label_dataframe(df)

    # Export rules
    exported_rules = tmp_path / "exported_rules.json"
    export_regime_rules(defs_path, exported_rules)

    # Load exported rules in fresh evaluator
    evaluator_fresh = RegimeEvaluator(str(exported_rules))
    parity_labels = evaluator_fresh.label_dataframe(df)

    # Compare regime_id columns
    orig_ids = original_labels["regime_id"].values
    parity_ids = parity_labels["regime_id"].values

    # Both should have same NaN pattern and same values
    orig_nan = pd.isna(orig_ids)
    parity_nan = pd.isna(parity_ids)
    assert np.array_equal(orig_nan, parity_nan), "NaN pattern differs"

    valid = ~orig_nan
    assert np.array_equal(orig_ids[valid], parity_ids[valid]), "Regime IDs differ on valid rows"


def test_parity_labels_from_bundle(tmp_path) -> None:
    """Labels from bundle's regime_rules.json match bundle's regime_labels.parquet."""
    df = _make_ohlcv()
    data_path = tmp_path / "data.parquet"
    df.to_parquet(data_path, index=False)
    defs_path = _write_definitions(tmp_path)
    bundle_dir = tmp_path / "bundle"

    build_regime_bundle(data_path, defs_path, bundle_dir, is_daily=True)

    # Reload from bundle artifacts
    from mentat.features.indicators import feature_pipeline

    df2 = _make_ohlcv()  # same seed = same data
    df2 = feature_pipeline(df2, is_daily=True)
    evaluator = RegimeEvaluator(str(bundle_dir / "regime_rules.json"))
    relabeled = evaluator.label_dataframe(df2)

    # Load parquet labels
    stored = pd.read_parquet(bundle_dir / "regime_labels.parquet")

    # Compare regime_id
    orig_ids = stored["regime_id"].values
    new_ids = relabeled["regime_id"].values

    orig_nan = pd.isna(orig_ids)
    new_nan = pd.isna(new_ids)
    assert np.array_equal(orig_nan, new_nan), "NaN pattern differs"

    valid = ~orig_nan
    if valid.any():
        assert np.array_equal(orig_ids[valid], new_ids[valid]), "Regime IDs differ"
