import numpy as np
import pandas as pd
import pytest

from mentat.evaluation.metrics import (
    economic_impact,
    label_stability,
    transition_matrix_similarity,
)


# ---------------------------------------------------------------------------
# label_stability
# ---------------------------------------------------------------------------

def test_label_stability_constant_labels():
    # diff() produces NaN at index 0, so the first element is never counted as
    # "unchanged"; stability approaches but does not reach 1.0 for finite series.
    labels = pd.Series([1] * 50)
    result = label_stability(labels, window=10)
    assert result > 0.95


def test_label_stability_alternating_labels():
    labels = pd.Series([1, -1] * 25)
    result = label_stability(labels, window=10)
    assert 0.0 <= result <= 1.0
    assert result < 0.5


def test_label_stability_short_series_returns_one():
    labels = pd.Series([1, -1, 1])
    result = label_stability(labels, window=10)
    assert result == pytest.approx(1.0)


def test_label_stability_exactly_window_length():
    labels = pd.Series([1] * 5 + [-1] * 5)
    result = label_stability(labels, window=10)
    assert 0.0 <= result <= 1.0


def test_label_stability_single_element():
    labels = pd.Series([1])
    result = label_stability(labels, window=10)
    assert result == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# transition_matrix_similarity
# ---------------------------------------------------------------------------

def test_transition_matrix_similarity_identical_matrices():
    mat = np.array([[0.8, 0.2], [0.3, 0.7]])
    result = transition_matrix_similarity(mat, mat)
    assert result == pytest.approx(0.0, abs=1e-10)


def test_transition_matrix_similarity_different_matrices():
    mat_a = np.array([[0.8, 0.2], [0.3, 0.7]])
    mat_b = np.array([[0.5, 0.5], [0.5, 0.5]])
    result = transition_matrix_similarity(mat_a, mat_b)
    assert result > 0.0


def test_transition_matrix_similarity_returns_float():
    mat_a = np.eye(3)
    mat_b = np.ones((3, 3)) / 3.0
    result = transition_matrix_similarity(mat_a, mat_b)
    assert isinstance(result, float)


def test_transition_matrix_similarity_shape_mismatch_raises():
    mat_a = np.eye(2)
    mat_b = np.eye(3)
    with pytest.raises(ValueError, match="shapes must match"):
        transition_matrix_similarity(mat_a, mat_b)


def test_transition_matrix_similarity_near_identical():
    mat_a = np.array([[0.9, 0.1], [0.2, 0.8]])
    mat_b = mat_a + np.full_like(mat_a, 1e-8)
    result = transition_matrix_similarity(mat_a, mat_b)
    assert result < 1e-4


# ---------------------------------------------------------------------------
# economic_impact
# ---------------------------------------------------------------------------

def _make_price_df(n=100, seed=42):
    rng = np.random.RandomState(seed)
    prices = 100.0 + np.cumsum(rng.randn(n) * 0.5)
    labels = np.where(rng.randn(n) > 0, 1, -1)
    return pd.DataFrame({"close": prices, "regime_label": labels})


def test_economic_impact_returns_two_floats():
    df = _make_price_df()
    sharpe, net_pnl = economic_impact(df, label_col="regime_label", price_col="close", fee_rate=0.001)
    assert isinstance(sharpe, float)
    assert isinstance(net_pnl, float)


def test_economic_impact_zero_fee():
    df = _make_price_df()
    sharpe_no_fee, pnl_no_fee = economic_impact(df, fee_rate=0.0)
    sharpe_with_fee, pnl_with_fee = economic_impact(df, fee_rate=0.002)
    assert pnl_no_fee >= pnl_with_fee


def test_economic_impact_zero_std_returns_zero_sharpe():
    # Flat price series → zero returns → zero std → sharpe must be 0.0
    df = pd.DataFrame({
        "close": [100.0] * 50,
        "regime_label": [1] * 50,
    })
    sharpe, _ = economic_impact(df, label_col="regime_label", price_col="close", fee_rate=0.0)
    assert sharpe == pytest.approx(0.0)


def test_economic_impact_all_flat_position():
    df = pd.DataFrame({
        "close": [100.0 + i * 0.1 for i in range(30)],
        "regime_label": [0] * 30,
    })
    sharpe, net_pnl = economic_impact(df)
    assert net_pnl == pytest.approx(0.0, abs=1e-10)


def test_economic_impact_custom_columns():
    rng = np.random.RandomState(7)
    prices = 50.0 + np.cumsum(rng.randn(40) * 0.3)
    df = pd.DataFrame({
        "px": prices,
        "lbl": np.where(rng.randn(40) > 0, 1, 0),
    })
    sharpe, net_pnl = economic_impact(df, label_col="lbl", price_col="px", fee_rate=0.0005)
    assert isinstance(sharpe, float)
    assert isinstance(net_pnl, float)
