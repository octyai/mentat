# Unit tests for feature pipeline; formulas must match Crank (e.g. OrderBook::imbalance).

import numpy as np
import pytest

from mentat.features import (
    compute_feature_importance,
    compute_features,
    export_feature_config,
    feature_names,
    load_feature_config,
)


def test_feature_names_order() -> None:
    names = feature_names()
    assert names == ["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5"]


def test_imbalance_matches_crank_formula() -> None:
    # Crank: (bid_vol - ask_vol) / (bid_vol + ask_vol) at best bid/ask.
    # Book: best bid qty=2, best ask qty=1 -> (2-1)/(2+1) = 1/3
    row = {
        "timestamp": 1000,
        "bid_prices": [100.0],
        "bid_qtys": [2.0],
        "ask_prices": [101.0],
        "ask_qtys": [1.0],
    }
    vec = compute_features(row)
    assert vec[0] == pytest.approx(1.0 / 3.0)
    assert vec[1] == pytest.approx((101 - 100) / 100.5 * 100)  # spread_pct
    assert vec[2] == 2.0  # bid_depth_5 (only 1 level)
    assert vec[3] == 1.0  # ask_depth_5


def test_imbalance_negative_when_ask_heavy() -> None:
    row = {
        "timestamp": 1000,
        "bid_prices": [100.0],
        "bid_qtys": [1.0],
        "ask_prices": [101.0],
        "ask_qtys": [3.0],
    }
    vec = compute_features(row)
    # (1-3)/(1+3) = -0.5
    assert vec[0] == pytest.approx(-0.5)


def test_imbalance_nan_when_no_book() -> None:
    row = {
        "timestamp": 1000,
        "bid_prices": [],
        "bid_qtys": [],
        "ask_prices": [101.0],
        "ask_qtys": [1.0],
    }
    vec = compute_features(row)
    assert np.isnan(vec[0])


def test_bid_ask_depth_5() -> None:
    row = {
        "timestamp": 1000,
        "bid_prices": [100.0, 99.0, 98.0],
        "bid_qtys": [1.0, 2.0, 3.0],
        "ask_prices": [101.0, 102.0],
        "ask_qtys": [1.0, 2.0],
    }
    vec = compute_features(row)
    assert vec[2] == pytest.approx(1.0 + 2.0 + 3.0)  # top 5 bids = 3 levels
    assert vec[3] == pytest.approx(1.0 + 2.0)  # top 5 asks = 2 levels


def test_feature_vector_length() -> None:
    row = {
        "timestamp": 1000,
        "bid_prices": [100.0],
        "bid_qtys": [1.0],
        "ask_prices": [101.0],
        "ask_qtys": [1.0],
    }
    vec = compute_features(row)
    assert len(vec) == len(feature_names())
    assert vec.dtype == np.float64


def test_export_and_load_feature_config(tmp_path: pytest.TempPathFactory) -> None:
    path = tmp_path / "feature_config.json"
    export_feature_config(
        path,
        normalization={"imbalance": {"mean": 0.0, "std": 0.5}},
    )
    cfg = load_feature_config(path)
    assert cfg["feature_names"] == feature_names()
    assert cfg["window_length"] == 1
    assert cfg["normalization"]["imbalance"] == {"mean": 0.0, "std": 0.5}


def test_compute_feature_importance() -> None:
    """compute_feature_importance returns |coef| for linear models, None for others."""
    from sklearn.linear_model import LogisticRegression
    names = feature_names()
    clf = LogisticRegression()
    X = np.random.randn(30, len(names)).astype(np.float64)
    y = np.array([1, -1] * 15)
    clf.fit(X, y)
    imp = compute_feature_importance(clf, names)
    assert imp is not None
    assert set(imp.keys()) == set(names)
    assert all(v >= 0 for v in imp.values())
    # Model without coef_ returns None
    class NoCoef:
        pass
    assert compute_feature_importance(NoCoef(), names) is None
