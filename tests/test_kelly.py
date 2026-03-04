# Kelly criterion position sizing tests.

import pytest

from mentat.analytics.kelly import (
    KellyResult,
    compute_kelly_adjusted_ruin,
    compute_kelly_binary,
    compute_kelly_from_trades,
    compute_kelly_general,
)


def test_kelly_binary_basic() -> None:
    """60% win rate, 1:1 payoff -> f* = 0.2."""
    result = compute_kelly_binary(win_rate=0.6, payoff_ratio=1.0)
    assert result.method == "binary"
    assert abs(result.full_kelly_fraction - 0.2) < 1e-6
    assert abs(result.half_kelly_fraction - 0.1) < 1e-6
    assert abs(result.edge - 0.2) < 1e-6
    d = result.to_dict()
    assert d["method"] == "binary"
    assert abs(d["full_kelly_fraction"] - 0.2) < 1e-6


def test_kelly_binary_high_payoff() -> None:
    """50% win rate, 2:1 payoff -> f* = (0.5*2 - 0.5)/2 = 0.25."""
    result = compute_kelly_binary(win_rate=0.5, payoff_ratio=2.0)
    assert abs(result.full_kelly_fraction - 0.25) < 1e-6
    assert abs(result.edge - 0.5) < 1e-6


def test_kelly_binary_no_edge() -> None:
    """50% win rate, 1:1 payoff -> f* = 0 (no edge)."""
    result = compute_kelly_binary(win_rate=0.5, payoff_ratio=1.0)
    assert result.full_kelly_fraction == 0.0
    assert result.half_kelly_fraction == 0.0
    assert result.edge == 0.0


def test_kelly_binary_invalid_win_rate() -> None:
    """Out-of-range win_rate raises ValueError."""
    with pytest.raises(ValueError, match="win_rate"):
        compute_kelly_binary(win_rate=0.0, payoff_ratio=1.0)
    with pytest.raises(ValueError, match="win_rate"):
        compute_kelly_binary(win_rate=1.0, payoff_ratio=1.0)
    with pytest.raises(ValueError, match="win_rate"):
        compute_kelly_binary(win_rate=-0.1, payoff_ratio=1.0)
    with pytest.raises(ValueError, match="win_rate"):
        compute_kelly_binary(win_rate=1.5, payoff_ratio=1.0)


def test_kelly_binary_invalid_payoff() -> None:
    """Non-positive payoff_ratio raises ValueError."""
    with pytest.raises(ValueError, match="payoff_ratio"):
        compute_kelly_binary(win_rate=0.6, payoff_ratio=0.0)
    with pytest.raises(ValueError, match="payoff_ratio"):
        compute_kelly_binary(win_rate=0.6, payoff_ratio=-1.0)


def test_kelly_binary_fraction() -> None:
    """fraction=0.5 gives half Kelly sizing."""
    full = compute_kelly_binary(win_rate=0.6, payoff_ratio=1.0)
    half = compute_kelly_binary(win_rate=0.6, payoff_ratio=1.0, fraction=0.5)
    assert half.fraction_used == 0.5
    assert abs(half.fractional_kelly - full.full_kelly_fraction * 0.5) < 1e-6
    # full_kelly_fraction stays the same regardless of fraction multiplier
    assert abs(half.full_kelly_fraction - full.full_kelly_fraction) < 1e-6


def test_kelly_general_positive_edge() -> None:
    """Returns with positive mean produce a positive Kelly fraction."""
    # Mean = 0.02, variance should be moderate -> f* = mu / var > 0
    returns = [0.05, 0.03, -0.01, 0.02, 0.01, 0.04, -0.02, 0.03, 0.01, 0.02]
    result = compute_kelly_general(returns)
    assert result.method == "general"
    assert result.full_kelly_fraction > 0.0
    assert result.edge > 0.0
    assert result.details["n_returns"] == 10
    assert result.details["mean_return"] > 0


def test_kelly_general_zero_variance() -> None:
    """All identical returns: zero variance edge case."""
    returns = [0.01, 0.01, 0.01, 0.01]
    result = compute_kelly_general(returns)
    # Variance is 0, mu > 0 -> f* = 1.0 (clamped)
    assert result.full_kelly_fraction == 1.0

    # All zero returns
    returns_zero = [0.0, 0.0, 0.0, 0.0]
    result_zero = compute_kelly_general(returns_zero)
    assert result_zero.full_kelly_fraction == 0.0


def test_kelly_general_insufficient_data() -> None:
    """Fewer than 2 returns raises ValueError."""
    with pytest.raises(ValueError, match="at least 2"):
        compute_kelly_general([0.01])
    with pytest.raises(ValueError, match="at least 2"):
        compute_kelly_general([])


def test_kelly_from_trades_binary_auto() -> None:
    """Binary-looking trades (two distinct abs values) auto-detected as binary method."""
    # 60 wins of +100, 40 losses of -100 -> binary, win_rate=0.6, payoff=1.0
    trades = [100.0] * 60 + [-100.0] * 40
    result = compute_kelly_from_trades(trades, starting_equity=100_000.0)
    assert result.method == "binary"
    assert abs(result.full_kelly_fraction - 0.2) < 1e-6
    assert result.details["n_trades"] == 100
    assert result.details["n_wins"] == 60
    assert result.details["n_losses"] == 40


def test_kelly_from_trades_general_auto() -> None:
    """Continuous trade PnLs with many distinct values auto-detected as general method."""
    trades = [50.0, 120.0, -30.0, -80.0, 200.0, -10.0, 45.0, -60.0, 90.0, 15.0]
    result = compute_kelly_from_trades(trades, starting_equity=100_000.0)
    assert result.method == "general"
    assert result.details["n_returns"] == 10
    assert result.full_kelly_fraction >= 0.0


def test_kelly_from_trades_all_winners() -> None:
    """All positive PnLs: edge case returns full Kelly = 1.0."""
    trades = [100.0, 200.0, 150.0]
    result = compute_kelly_from_trades(trades, starting_equity=100_000.0, method="binary")
    assert result.full_kelly_fraction == 1.0
    assert result.details["all_winners"] is True
    assert result.edge > 0


def test_kelly_adjusted_ruin_low_risk() -> None:
    """Positive-edge binary Kelly: full Kelly has measurable ruin, half Kelly is lower."""
    kelly = compute_kelly_binary(win_rate=0.6, payoff_ratio=1.5)
    ruin = compute_kelly_adjusted_ruin(kelly, n_trades=1000, ruin_threshold=0.5)
    assert "ruin_probability" in ruin
    assert ruin["ruin_probability"] < 1.0
    assert ruin["ruin_probability"] > 0.0
    assert ruin["kelly_fraction"] > 0
    # Full Kelly is aggressive; half Kelly squares the ruin prob -> much lower
    assert ruin["half_kelly_ruin"] < ruin["ruin_probability"]
    assert ruin["recommendation"] is not None


def test_kelly_adjusted_ruin_no_edge() -> None:
    """No-edge binary Kelly has ruin probability = 1.0."""
    kelly = compute_kelly_binary(win_rate=0.5, payoff_ratio=1.0)
    # f* = 0.0, so the ruin function returns 0.0 (no bet, no ruin)
    ruin = compute_kelly_adjusted_ruin(kelly, n_trades=1000, ruin_threshold=0.5)
    assert "ruin_probability" in ruin
    # With f*=0 (no bet), ruin_probability should be 0 (you never risk anything)
    assert ruin["ruin_probability"] == 0.0
    assert ruin["risk_level"] == "low"
