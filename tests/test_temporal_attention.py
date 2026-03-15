"""Tests for temporal attention model (M-PRD-113)."""

from __future__ import annotations

import numpy as np


def _make_temporal_data(n=200, window=5, n_feat=4, seed=42):
    """Generate 3D temporal classification data."""
    rng = np.random.RandomState(seed)
    X = rng.randn(n, window, n_feat)
    # Label based on mean of first feature across window
    y = np.where(X[:, :, 0].mean(axis=1) > 0, 1, -1).astype(float)
    split = int(n * 0.7)
    return X[:split], y[:split], X[split:], y[split:]


# ---------------------------------------------------------------------------
# 1. Estimator fit and predict
# ---------------------------------------------------------------------------

def test_attention_fit_predict():
    """TemporalAttentionEstimator fits and predicts on 3D data."""
    from mentat.training.attention import TemporalAttentionEstimator, TemporalAttentionConfig
    X_tr, y_tr, X_val, y_val = _make_temporal_data()
    config = TemporalAttentionConfig(window_length=5, n_epochs=10, hidden_dim=8)
    model = TemporalAttentionEstimator(config)
    model.fit(X_tr, y_tr)
    preds = model.predict(X_val)
    assert preds.shape == y_val.shape
    assert set(np.unique(preds)).issubset({-1, 1})


# ---------------------------------------------------------------------------
# 2. Predict proba
# ---------------------------------------------------------------------------

def test_attention_predict_proba():
    """predict_proba returns valid probabilities."""
    from mentat.training.attention import TemporalAttentionEstimator, TemporalAttentionConfig
    X_tr, y_tr, X_val, _ = _make_temporal_data()
    config = TemporalAttentionConfig(window_length=5, n_epochs=5, hidden_dim=8)
    model = TemporalAttentionEstimator(config)
    model.fit(X_tr, y_tr)
    proba = model.predict_proba(X_val)
    assert proba.shape[1] == 2
    assert np.allclose(proba.sum(axis=1), 1.0, atol=1e-5)


# ---------------------------------------------------------------------------
# 3. 2D input auto-reshape
# ---------------------------------------------------------------------------

def test_attention_2d_input():
    """Estimator handles 2D input by auto-reshaping."""
    from mentat.training.attention import TemporalAttentionEstimator, TemporalAttentionConfig
    rng = np.random.RandomState(42)
    n, wl, nf = 100, 5, 4
    X_3d = rng.randn(n, wl, nf)
    X_2d = X_3d.reshape(n, wl * nf)
    y = np.where(X_3d[:, :, 0].mean(axis=1) > 0, 1, -1).astype(float)

    config = TemporalAttentionConfig(window_length=wl, n_epochs=3, hidden_dim=8)
    model = TemporalAttentionEstimator(config)
    model.fit(X_2d, y)
    preds = model.predict(X_2d)
    assert len(preds) == n


# ---------------------------------------------------------------------------
# 4. Temporal feature preparation
# ---------------------------------------------------------------------------

def test_prepare_temporal_features():
    """prepare_temporal_features creates 3D windows."""
    import pandas as pd
    from mentat.features.temporal import prepare_temporal_features

    rng = np.random.RandomState(42)
    df = pd.DataFrame({
        "f0": rng.randn(50),
        "f1": rng.randn(50),
        "label": np.where(rng.randn(50) > 0, 1, -1),
    })

    X_3d, y, indices = prepare_temporal_features(df, ["f0", "f1"], window_length=5)
    assert X_3d.shape == (46 // 1 + 0, 5, 2)  # (n-wl)//stride + 1
    assert X_3d.shape[0] == len(indices)
    if y is not None:
        assert len(y) == X_3d.shape[0]


# ---------------------------------------------------------------------------
# 5. Benchmark runs
# ---------------------------------------------------------------------------

def test_benchmark():
    """run_benchmark compares models."""
    from mentat.evaluation.benchmark import run_benchmark
    X_tr, y_tr, X_val, y_val = _make_temporal_data(n=100, window=3, n_feat=3)
    result = run_benchmark(
        X_tr, y_tr, X_val, y_val,
        feature_names=[f"f{i}" for i in range(3)],
        window_length=3,
        attention_config={"n_epochs": 3, "hidden_dim": 4},
    )
    assert "models" in result


# ---------------------------------------------------------------------------
# 6. sklearn compatibility
# ---------------------------------------------------------------------------

def test_sklearn_api_compat():
    """Estimator has get_params and set_params."""
    from mentat.training.attention import TemporalAttentionEstimator
    est = TemporalAttentionEstimator()
    params = est.get_params()
    assert "config" in params
    est.set_params(config=params["config"])
