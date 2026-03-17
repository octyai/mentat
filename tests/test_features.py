# Unit tests for feature pipeline; formulas must match Crank (e.g. OrderBook::imbalance).

import numpy as np
import pytest

from mentat.features import (
    compute_feature_importance,
    compute_features,
    export_feature_config,
    feature_names,
    get_research_feature_names,
    load_feature_config,
)
from mentat.features.pipeline import resolve_feature_names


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


def test_resolve_feature_names() -> None:
    """resolve_feature_names expands named sets to ordered list; default includes windowed when window_length > 1."""
    assert resolve_feature_names(["default"], window_length=1) == ["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5"]
    assert resolve_feature_names(["default"], window_length=2) == [
        "imbalance", "spread_pct", "bid_depth_5", "ask_depth_5", "imbalance_rolling_mean",
    ]
    assert resolve_feature_names(["imbalance", "spread"], window_length=1) == ["imbalance", "spread_pct"]
    assert resolve_feature_names(["depth", "imbalance"], window_length=1) == ["bid_depth_5", "ask_depth_5", "imbalance"]
    # Duplicates from multiple sets: first occurrence order
    assert resolve_feature_names(["imbalance", "imbalance_spread"], window_length=1) == ["imbalance", "spread_pct"]
    with pytest.raises(ValueError, match="Unknown feature set"):
        resolve_feature_names(["unknown_set"], window_length=1)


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
    """compute_feature_importance returns |coef| for linear, feature_importances_ for RF, first-layer for MLP; None for others."""
    names = feature_names()
    X = np.random.randn(30, len(names)).astype(np.float64)
    y = np.array([1, -1] * 15)
    # Linear
    from sklearn.linear_model import LogisticRegression
    clf = LogisticRegression()
    clf.fit(X, y)
    imp = compute_feature_importance(clf, names)
    assert imp is not None
    assert set(imp.keys()) == set(names)
    assert all(v >= 0 for v in imp.values())
    # RandomForest
    from sklearn.ensemble import RandomForestClassifier
    rf = RandomForestClassifier(n_estimators=5, random_state=42)
    rf.fit(X, y)
    imp_rf = compute_feature_importance(rf, names)
    assert imp_rf is not None
    assert set(imp_rf.keys()) == set(names)
    assert all(v >= 0 for v in imp_rf.values())
    # MLP
    from sklearn.neural_network import MLPClassifier
    mlp = MLPClassifier(hidden_layer_sizes=(8,), max_iter=50, random_state=42)
    mlp.fit(X, y)
    imp_mlp = compute_feature_importance(mlp, names)
    assert imp_mlp is not None
    assert set(imp_mlp.keys()) == set(names)
    # Unsupported model returns None
    class NoCoef:
        pass
    assert compute_feature_importance(NoCoef(), names) is None


# ── Phase 18C: Research features in feature config ─────────────────────────


def test_get_research_feature_names_polymarket() -> None:
    names = get_research_feature_names("polymarket")
    assert len(names) > 0
    assert all(n.startswith("research.polymarket.") for n in names)
    assert "research.polymarket.brier_score" in names


def test_get_research_feature_names_kalshi() -> None:
    names = get_research_feature_names("kalshi")
    assert len(names) > 0
    assert all(n.startswith("research.kalshi.") for n in names)


def test_get_research_feature_names_unknown_venue() -> None:
    names = get_research_feature_names("unknown_venue")
    assert names == []


def test_export_feature_config_with_research(tmp_path: pytest.TempPathFactory) -> None:
    path = tmp_path / "feature_config_research.json"
    research_names = get_research_feature_names("polymarket")
    export_feature_config(
        path,
        research_entity_id="polymarket",
        research_feature_names=research_names,
    )
    cfg = load_feature_config(path)
    assert "research_features" in cfg
    rf = cfg["research_features"]
    assert rf["entity_id"] == "polymarket"
    assert rf["feature_names"] == research_names
    assert len(rf["feature_names"]) > 0


def test_export_feature_config_without_research(tmp_path: pytest.TempPathFactory) -> None:
    path = tmp_path / "feature_config_no_research.json"
    export_feature_config(path)
    cfg = load_feature_config(path)
    assert "research_features" not in cfg


def test_export_feature_config_research_preserves_base(tmp_path: pytest.TempPathFactory) -> None:
    """Research features section doesn't affect base feature config."""
    path = tmp_path / "feature_config_both.json"
    research_names = get_research_feature_names("polymarket")
    export_feature_config(
        path,
        normalization={"imbalance": {"mean": 0.0, "std": 0.5}},
        research_entity_id="polymarket",
        research_feature_names=research_names,
    )
    cfg = load_feature_config(path)
    assert cfg["feature_names"] == feature_names()
    assert cfg["normalization"]["imbalance"] == {"mean": 0.0, "std": 0.5}
    assert cfg["research_features"]["entity_id"] == "polymarket"
