# Tests for market microstructure analysis: Kyle's lambda, slippage, liquidity.

from __future__ import annotations

import numpy as np
import pytest


# --- Kyle's Lambda ---

def test_kyle_lambda_basic():
    """Test Kyle's lambda estimation with synthetic data."""
    from mentat.microstructure.kyle_lambda import estimate_kyle_lambda

    np.random.seed(42)
    n = 200
    volumes = np.abs(np.random.randn(n)) * 100 + 10
    sides = np.random.choice([-1, 1], size=n)
    signed_vol = volumes * sides

    # Simulate price impact: ΔP = 0.001 * signed_vol + noise
    prices = np.cumsum(0.001 * signed_vol + np.random.randn(n) * 0.01)

    result = estimate_kyle_lambda(prices, volumes, sides)
    assert result.n_observations >= 30
    assert result.lambda_estimate != 0
    assert 0 <= result.r_squared <= 1


def test_kyle_lambda_insufficient_data():
    """Test ValueError for too few observations."""
    from mentat.microstructure.kyle_lambda import estimate_kyle_lambda

    with pytest.raises(ValueError, match="Need at least"):
        estimate_kyle_lambda(
            np.array([1.0, 2.0, 3.0]),
            np.array([10.0, 20.0, 30.0]),
        )


def test_kyle_lambda_tick_rule():
    """Test Kyle's lambda with tick rule (no sides provided)."""
    from mentat.microstructure.kyle_lambda import estimate_kyle_lambda

    np.random.seed(123)
    n = 100
    volumes = np.abs(np.random.randn(n)) * 50 + 5
    prices = np.cumsum(np.random.randn(n) * 0.1 + 0.001 * volumes)

    result = estimate_kyle_lambda(prices, volumes)
    assert result.n_observations > 0


def test_rolling_kyle_lambda():
    """Test rolling lambda computation."""
    from mentat.microstructure.kyle_lambda import rolling_kyle_lambda

    np.random.seed(42)
    n = 200
    prices = np.cumsum(np.random.randn(n) * 0.1)
    volumes = np.abs(np.random.randn(n)) * 100 + 10

    results = rolling_kyle_lambda(prices, volumes, window=50, min_observations=20)
    assert len(results) > 0
    assert all("lambda_estimate" in r for r in results)


# --- Slippage Model ---

def test_slippage_calibration():
    """Test slippage model calibration with synthetic data."""
    from mentat.microstructure.slippage import calibrate_slippage_model

    np.random.seed(42)
    n = 100
    sizes = np.abs(np.random.randn(n)) * 1000 + 100
    spreads = np.abs(np.random.randn(n)) * 5 + 2
    depths = np.abs(np.random.randn(n)) * 5000 + 1000
    vols = np.abs(np.random.randn(n)) * 0.02 + 0.01
    # Slippage correlates with size and spread
    slippage = 1.0 + 0.5 * np.log1p(sizes) + 0.3 * spreads + np.random.randn(n) * 0.5

    result = calibrate_slippage_model(sizes, spreads, depths, vols, slippage)
    assert result.n_observations >= 20
    assert result.r_squared > 0
    assert "log_size" in result.coefficients


def test_slippage_prediction():
    """Test slippage prediction with calibrated model."""
    from mentat.microstructure.slippage import SlippageModelResult, predict_slippage

    model = SlippageModelResult(
        coefficients={
            "intercept": 1.0,
            "log_size": 0.5,
            "spread_ticks": 0.3,
            "inv_depth": 100.0,
            "volatility": 50.0,
        },
        r_squared=0.8,
        mae_ticks=2.0,
        n_observations=100,
    )

    pred = predict_slippage(model, order_size=500, spread_ticks=5.0, depth=5000, volatility=0.02)
    assert pred.predicted_slippage_ticks > 0
    assert pred.confidence_interval[0] < pred.confidence_interval[1]
    assert pred.risk_level in ("low", "medium", "high")


def test_slippage_insufficient_data():
    """Test ValueError for insufficient calibration data."""
    from mentat.microstructure.slippage import calibrate_slippage_model

    with pytest.raises(ValueError, match="Need at least"):
        calibrate_slippage_model(
            np.array([100.0]),
            np.array([5.0]),
            np.array([1000.0]),
            np.array([0.01]),
            np.array([2.0]),
        )


# --- Liquidity Score ---

def test_liquidity_score_high():
    """Test liquidity score for good conditions (tight spread, deep book)."""
    from mentat.microstructure.liquidity import compute_liquidity_score

    result = compute_liquidity_score(
        spread_ticks=1.0,
        bid_depth_5=15000,
        ask_depth_5=14000,
    )
    assert result.score >= 60
    assert result.grade in ("A", "B")


def test_liquidity_score_low():
    """Test liquidity score for poor conditions (wide spread, thin book)."""
    from mentat.microstructure.liquidity import compute_liquidity_score

    result = compute_liquidity_score(
        spread_ticks=25.0,
        bid_depth_5=100,
        ask_depth_5=50,
    )
    assert result.score < 40
    assert result.grade in ("D", "F")


def test_liquidity_score_balanced():
    """Test imbalance component rewards balance."""
    from mentat.microstructure.liquidity import compute_liquidity_score

    balanced = compute_liquidity_score(spread_ticks=5.0, bid_depth_5=5000, ask_depth_5=5000)
    imbalanced = compute_liquidity_score(spread_ticks=5.0, bid_depth_5=9000, ask_depth_5=1000)
    assert balanced.imbalance_component > imbalanced.imbalance_component


def test_depth_profile():
    """Test depth profile computation."""
    from mentat.microstructure.liquidity import compute_depth_profile

    bid_prices = np.array([100.0, 99.5, 99.0, 98.5, 98.0])
    bid_sizes = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
    ask_prices = np.array([100.5, 101.0, 101.5, 102.0, 102.5])
    ask_sizes = np.array([15.0, 25.0, 35.0, 45.0, 55.0])

    profile = compute_depth_profile(bid_prices, bid_sizes, ask_prices, ask_sizes)
    assert profile.bid_depth_5 == 150.0
    assert profile.ask_depth_5 == 175.0
    assert -1.0 <= profile.depth_imbalance <= 1.0
    assert profile.weighted_mid > 0


# --- API Integration ---

def test_kyle_lambda_api():
    """Test POST /api/microstructure/kyle-lambda endpoint."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    np.random.seed(42)
    n = 100
    prices = np.cumsum(np.random.randn(n) * 0.1).tolist()
    volumes = (np.abs(np.random.randn(n)) * 100 + 10).tolist()

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/kyle-lambda",
        json={"prices": prices, "volumes": volumes},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "lambda_estimate" in data
    assert "r_squared" in data


def test_liquidity_score_api():
    """Test POST /api/microstructure/liquidity-score endpoint."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/liquidity-score",
        json={"spread_ticks": 5.0, "bid_depth_5": 5000, "ask_depth_5": 5000},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "score" in data
    assert "grade" in data


def test_slippage_predict_api():
    """Test POST /api/microstructure/slippage-predict endpoint."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/slippage-predict",
        json={
            "order_size": 500,
            "spread_ticks": 5.0,
            "depth": 5000,
            "volatility": 0.02,
            "model_coefficients": {
                "intercept": 1.0,
                "log_size": 0.5,
                "spread_ticks": 0.3,
                "inv_depth": 100.0,
                "volatility": 50.0,
            },
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "predicted_slippage_ticks" in data
    assert "risk_level" in data


# --- Slippage Calibration API ---

def test_slippage_calibrate_api():
    """Test POST /api/microstructure/slippage-calibrate endpoint."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    np.random.seed(42)
    n = 50
    sizes = np.abs(np.random.randn(n)) * 100 + 10
    spreads = np.abs(np.random.randn(n)) * 5 + 2
    depths = np.abs(np.random.randn(n)) * 1000 + 500
    vols = np.abs(np.random.randn(n)) * 0.02 + 0.01
    slippage = 1.0 + 0.5 * np.log(sizes) + 0.3 * spreads + np.random.randn(n) * 0.5

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/slippage-calibrate",
        json={
            "order_sizes": sizes.tolist(),
            "spreads_ticks": spreads.tolist(),
            "depths": depths.tolist(),
            "volatilities": vols.tolist(),
            "actual_slippage_ticks": slippage.tolist(),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "coefficients" in data
    assert "r_squared" in data
    assert "mae_ticks" in data
    assert "n_observations" in data
    assert "feature_names" in data


def test_slippage_calibrate_insufficient():
    """Fewer than 20 observations returns 422."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/slippage-calibrate",
        json={
            "order_sizes": [1.0] * 5,
            "spreads_ticks": [1.0] * 5,
            "depths": [1.0] * 5,
            "volatilities": [1.0] * 5,
            "actual_slippage_ticks": [1.0] * 5,
        },
    )
    assert resp.status_code == 422


def test_slippage_calibrate_length_mismatch():
    """Mismatched array lengths return 400."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/slippage-calibrate",
        json={
            "order_sizes": [1.0] * 25,
            "spreads_ticks": [1.0] * 25,
            "depths": [1.0] * 25,
            "volatilities": [1.0] * 25,
            "actual_slippage_ticks": [1.0] * 20,
        },
    )
    assert resp.status_code == 400
    assert "same length" in resp.json()["detail"]


# --- Rolling Kyle's Lambda API ---

def test_rolling_kyle_lambda_api():
    """Test POST /api/microstructure/rolling-kyle-lambda endpoint."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    np.random.seed(42)
    n = 300
    volumes = np.abs(np.random.randn(n)) * 100 + 10
    sides = np.random.choice([-1.0, 1.0], size=n)
    prices = np.cumsum(0.001 * volumes * sides + np.random.randn(n) * 0.01)

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/rolling-kyle-lambda",
        json={
            "prices": prices.tolist(),
            "volumes": volumes.tolist(),
            "sides": sides.tolist(),
            "window": 100,
            "min_observations": 30,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) > 0
    assert "lambda_estimate" in data[0]
    assert "r_squared" in data[0]


def test_rolling_kyle_lambda_bad_input():
    """Mismatched prices/volumes lengths return 400."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/rolling-kyle-lambda",
        json={
            "prices": [1.0, 2.0, 3.0],
            "volumes": [10.0, 20.0],
        },
    )
    assert resp.status_code == 400
    assert "same length" in resp.json()["detail"]


def test_rolling_kyle_lambda_too_large():
    """Input > 10,000 points returns 400."""
    from fastapi.testclient import TestClient
    from mentat.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/api/microstructure/rolling-kyle-lambda",
        json={
            "prices": [1.0] * 10_001,
            "volumes": [1.0] * 10_001,
        },
    )
    assert resp.status_code == 400
    assert "10,000" in resp.json()["detail"]
