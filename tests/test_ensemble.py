"""Tests for ensemble methods (M-PRD-112)."""

from __future__ import annotations

import numpy as np


def _make_data(n=200, seed=42):
    """Generate simple classification data."""
    rng = np.random.RandomState(seed)
    X = rng.randn(n, 5)
    y = np.where(X[:, 0] + X[:, 1] > 0, 1, -1).astype(float)
    split = int(n * 0.7)
    return X[:split], y[:split], X[split:], y[split:], [f"f{i}" for i in range(5)]


# ---------------------------------------------------------------------------
# 1. Train base models
# ---------------------------------------------------------------------------

def test_train_base_models():
    """train_base_models returns results for each estimator."""
    from mentat.training.ensemble import train_base_models, EnsembleConfig
    X_tr, y_tr, X_val, y_val, fnames = _make_data()
    config = EnsembleConfig(base_estimators=["logistic", "random_forest"])
    results = train_base_models(X_tr, y_tr, X_val, y_val, fnames, (0, 100), (100, 200), config)
    assert len(results) == 2
    assert all("model" in r for r in results)


# ---------------------------------------------------------------------------
# 2. Stacking ensemble
# ---------------------------------------------------------------------------

def test_stacking_ensemble():
    """Stacking ensemble trains meta-learner."""
    from mentat.training.ensemble import train_stacking_ensemble, EnsembleConfig
    X_tr, y_tr, X_val, y_val, fnames = _make_data()
    config = EnsembleConfig(base_estimators=["logistic", "random_forest"])
    result = train_stacking_ensemble(X_tr, y_tr, X_val, y_val, fnames, (0, 100), (100, 200), config)
    assert result["method"] == "stacking"
    assert "meta_learner" in result
    assert result["val_accuracy"] > 0


# ---------------------------------------------------------------------------
# 3. Weighted ensemble
# ---------------------------------------------------------------------------

def test_weighted_ensemble():
    """Weighted ensemble optimizes weights."""
    from mentat.training.ensemble import train_weighted_ensemble, EnsembleConfig
    X_tr, y_tr, X_val, y_val, fnames = _make_data()
    config = EnsembleConfig(base_estimators=["logistic", "random_forest"])
    result = train_weighted_ensemble(X_tr, y_tr, X_val, y_val, fnames, (0, 100), (100, 200), config)
    assert result["method"] == "weighted"
    assert "weights" in result
    assert abs(sum(result["weights"]) - 1.0) < 0.01


# ---------------------------------------------------------------------------
# 4. Voting ensemble
# ---------------------------------------------------------------------------

def test_voting_ensemble():
    """Voting ensemble uses majority vote."""
    from mentat.training.ensemble import train_voting_ensemble, EnsembleConfig
    X_tr, y_tr, X_val, y_val, fnames = _make_data()
    config = EnsembleConfig(base_estimators=["logistic", "random_forest"])
    result = train_voting_ensemble(X_tr, y_tr, X_val, y_val, fnames, (0, 100), (100, 200), config)
    assert result["method"] == "voting"
    assert result["val_accuracy"] > 0


# ---------------------------------------------------------------------------
# 5. Diversity metrics
# ---------------------------------------------------------------------------

def test_diversity_metrics():
    """Diversity report computes all metrics."""
    from mentat.training.diversity import ensemble_diversity_report
    rng = np.random.RandomState(42)
    y = np.array([1, -1, 1, -1, 1, -1, 1, -1, 1, -1])
    preds = [y.copy(), rng.choice([1, -1], size=10)]
    report = ensemble_diversity_report(preds, y)
    assert "q_statistics" in report
    assert "disagreements" in report
    assert "kohavi_wolpert_variance" in report


# ---------------------------------------------------------------------------
# 6. Select best ensemble
# ---------------------------------------------------------------------------

def test_select_best():
    """select_best_ensemble returns the best method."""
    from mentat.training.ensemble import select_best_ensemble, EnsembleConfig
    X_tr, y_tr, X_val, y_val, fnames = _make_data()
    config = EnsembleConfig(base_estimators=["logistic", "random_forest"])
    result = select_best_ensemble(X_tr, y_tr, X_val, y_val, fnames, (0, 100), (100, 200), config)
    assert "method" in result
    assert "all_results" in result


# ---------------------------------------------------------------------------
# 7. BundleType.ENSEMBLE exists
# ---------------------------------------------------------------------------

def test_ensemble_bundle_type():
    """BundleType has ENSEMBLE member."""
    from mentat.export.artifact_schema import BundleType
    assert hasattr(BundleType, "ENSEMBLE")
    assert BundleType.ENSEMBLE.value == "ensemble"
