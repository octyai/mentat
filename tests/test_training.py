# Smoke test: training runs and produces validation metrics.

import numpy as np
import pytest

from mentat.training import train_classifier, train_regressor, TrainResult


def test_train_classifier_smoke() -> None:
    np.random.seed(42)
    n = 80
    X = np.random.randn(n, 4).astype(np.float64)
    y = np.where(X[:, 0] > 0, 1.0, -1.0)  # simple rule
    feature_names = ["f0", "f1", "f2", "f3"]
    train_time_range = (1000, 2000)
    val_time_range = (2001, 3000)
    result = train_classifier(
        X[:60],
        y[:60],
        X[60:],
        y[60:],
        feature_names=feature_names,
        train_time_range=train_time_range,
        val_time_range=val_time_range,
        scale=True,
        C=1.0,
    )
    assert isinstance(result, TrainResult)
    assert 0 <= result.train_accuracy <= 1
    assert 0 <= result.val_accuracy <= 1
    assert result.model is not None
    assert result.feature_names == feature_names
    assert result.train_time_range == train_time_range
    assert result.val_time_range == val_time_range
    assert result.n_train == 60
    assert result.n_val == 20
    assert result.model_type == "classifier"


def test_train_regressor_smoke() -> None:
    """Regressor trains on continuous y and returns val_r2, val_mae, val_mse."""
    np.random.seed(42)
    n = 80
    X = np.random.randn(n, 4).astype(np.float64)
    y = 0.1 * X[:, 0] + 0.2 * X[:, 1] + np.random.randn(n) * 0.01  # continuous
    feature_names = ["f0", "f1", "f2", "f3"]
    result = train_regressor(
        X[:60],
        y[:60],
        X[60:],
        y[60:],
        feature_names=feature_names,
        train_time_range=(1000, 2000),
        val_time_range=(2001, 3000),
        scale=True,
        alpha=1.0,
    )
    assert isinstance(result, TrainResult)
    assert result.model_type == "regressor"
    assert result.val_r2 is not None
    assert result.val_mae is not None
    assert result.val_mse is not None
    assert result.model is not None
    assert result.feature_names == feature_names
