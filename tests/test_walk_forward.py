"""Tests for walk-forward optimization (M-PRD-115)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _make_df(n=500, seed=42):
    """Generate DataFrame with features and labels."""
    rng = np.random.RandomState(seed)
    df = pd.DataFrame({
        "timestamp": np.arange(n) * 60000,
        "f0": rng.randn(n),
        "f1": rng.randn(n),
        "f2": rng.randn(n),
    })
    df["label"] = np.where(df["f0"] + df["f1"] > 0, 1.0, -1.0)
    return df


# ---------------------------------------------------------------------------
# 1. Sliding window splits
# ---------------------------------------------------------------------------

def test_sliding_window_splits():
    """sliding_window_splits generates correct windows."""
    from mentat.labeling.splits import sliding_window_splits
    df = _make_df(200)
    splits = sliding_window_splits(df, window_size=100, step_size=50, train_ratio=0.7)
    assert len(splits) >= 2
    for s in splits:
        assert len(s.train) == 70
        assert len(s.val) == 30


# ---------------------------------------------------------------------------
# 2. Walk-forward runs
# ---------------------------------------------------------------------------

def test_walk_forward_anchored():
    """Walk-forward with anchored windows completes."""
    from mentat.backtest.walk_forward import run_walk_forward, WalkForwardConfig
    df = _make_df(300)
    config = WalkForwardConfig(n_windows=3, window_mode="anchored", estimator="logistic")
    result = run_walk_forward(df, ["f0", "f1", "f2"], config)
    assert "n_windows" in result
    assert result["n_windows"] >= 1


# ---------------------------------------------------------------------------
# 3. Walk-forward with grid search
# ---------------------------------------------------------------------------

def test_walk_forward_grid_search():
    """Walk-forward with param grid searches parameters."""
    from mentat.backtest.walk_forward import run_walk_forward, WalkForwardConfig
    df = _make_df(300)
    config = WalkForwardConfig(
        n_windows=2,
        window_mode="anchored",
        param_grid={"C": [0.1, 1.0]},
    )
    result = run_walk_forward(df, ["f0", "f1", "f2"], config)
    assert "aggregate_oos" in result


# ---------------------------------------------------------------------------
# 4. Consistency ratio
# ---------------------------------------------------------------------------

def test_consistency_ratio():
    """Consistency ratio is computed."""
    from mentat.backtest.walk_forward import run_walk_forward, WalkForwardConfig
    df = _make_df(300)
    config = WalkForwardConfig(n_windows=3, estimator="logistic")
    result = run_walk_forward(df, ["f0", "f1", "f2"], config)
    assert "consistency_ratio" in result
    assert 0 <= result["consistency_ratio"] <= 1


# ---------------------------------------------------------------------------
# 5. Parameter stability
# ---------------------------------------------------------------------------

def test_param_stability():
    """Parameter stability is computed when param_grid is used."""
    from mentat.backtest.walk_forward import run_walk_forward, WalkForwardConfig
    df = _make_df(300)
    config = WalkForwardConfig(
        n_windows=3,
        param_grid={"C": [0.1, 1.0, 10.0]},
    )
    result = run_walk_forward(df, ["f0", "f1", "f2"], config)
    assert "param_stability" in result


# ---------------------------------------------------------------------------
# 6. BundleType
# ---------------------------------------------------------------------------

def test_walk_forward_bundle_type():
    """BundleType has WALK_FORWARD member."""
    from mentat.export.artifact_schema import BundleType
    assert hasattr(BundleType, "WALK_FORWARD")
