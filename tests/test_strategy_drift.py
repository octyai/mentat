# Strategy drift detection tests (M-PRD-054).

from __future__ import annotations

import numpy as np
import pytest

from mentat.analytics.strategy_drift import (
    DriftScore,
    RegimeMismatchResult,
    SharpeDecayResult,
    SignalAgingResult,
    StrategyDriftDetector,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _stable_returns(n: int = 500, seed: int = 42) -> list[float]:
    """Generate reproducible, stable positive-mean daily returns.

    Uses a strong positive mean relative to std to ensure consistently
    positive rolling Sharpe across the series.
    """
    rng = np.random.default_rng(seed)
    return rng.normal(0.005, 0.01, n).tolist()


def _declining_returns(seed: int = 42) -> list[float]:
    """Good period followed by bad period -- triggers Sharpe decay."""
    rng = np.random.default_rng(seed)
    good = rng.normal(0.002, 0.01, 100)
    bad = rng.normal(-0.003, 0.02, 100)
    return np.concatenate([good, bad]).tolist()


# ---------------------------------------------------------------------------
# Sharpe decay
# ---------------------------------------------------------------------------


def test_sharpe_decay_no_alarm() -> None:
    """Stable returns should not trigger CUSUM alarm."""
    returns = _stable_returns(n=500)
    detector = StrategyDriftDetector(returns, window_size=60)
    result = detector.detect_sharpe_decay()

    assert isinstance(result, SharpeDecayResult)
    assert result.alarm is False
    assert result.current_sharpe > 0  # Positive mean returns
    assert len(result.rolling_sharpes) > 0


def test_sharpe_decay_alarm() -> None:
    """Declining returns should trigger CUSUM alarm."""
    returns = _declining_returns()
    detector = StrategyDriftDetector(returns, window_size=30)
    result = detector.detect_sharpe_decay()

    assert isinstance(result, SharpeDecayResult)
    assert result.alarm is True
    # Baseline (first half) should be higher than current
    assert result.baseline_sharpe > result.current_sharpe
    # Decay rate should be negative (declining)
    assert result.decay_rate < 0


def test_sharpe_decay_cusum() -> None:
    """CUSUM value should be larger for declining returns than stable ones."""
    stable = _stable_returns(n=500)
    declining = _declining_returns()

    stable_result = StrategyDriftDetector(stable, window_size=60).detect_sharpe_decay()
    decline_result = StrategyDriftDetector(declining, window_size=30).detect_sharpe_decay()

    assert decline_result.cusum_value > stable_result.cusum_value


def test_sharpe_decay_to_dict() -> None:
    """SharpeDecayResult.to_dict() has all expected keys."""
    returns = _stable_returns(n=500)
    detector = StrategyDriftDetector(returns, window_size=60)
    result = detector.detect_sharpe_decay()
    d = result.to_dict()

    expected_keys = {"current_sharpe", "baseline_sharpe", "cusum_value",
                     "cusum_threshold", "alarm", "decay_rate", "n_windows"}
    assert set(d.keys()) == expected_keys
    assert isinstance(d["alarm"], bool)
    assert isinstance(d["n_windows"], int)


# ---------------------------------------------------------------------------
# Signal aging
# ---------------------------------------------------------------------------


def test_signal_aging_no_decay() -> None:
    """Consistently correlated signals should not flag decay."""
    rng = np.random.default_rng(42)
    n = 100
    signals = rng.normal(0, 1, n)
    noise = rng.normal(0, 0.3, n)
    forward_returns = (signals * 0.5 + noise).tolist()
    returns = forward_returns  # Use same as returns for simplicity

    detector = StrategyDriftDetector(
        returns=returns,
        signals=signals.tolist(),
        forward_returns=forward_returns,
        window_size=20,
    )
    result = detector.detect_signal_aging()

    assert isinstance(result, SignalAgingResult)
    assert result.decay_detected is False
    assert result.baseline_ic > 0  # Signals are positively correlated


def test_signal_aging_decay() -> None:
    """Signals that degrade over time should be flagged."""
    rng = np.random.default_rng(42)
    n = 100
    signals = rng.normal(0, 1, n)
    # First half: strong signal; second half: pure noise
    forward_returns = np.zeros(n)
    forward_returns[:50] = signals[:50] * 0.8 + rng.normal(0, 0.2, 50)
    forward_returns[50:] = rng.normal(0, 1, 50)  # No relationship
    returns = forward_returns.tolist()

    detector = StrategyDriftDetector(
        returns=returns,
        signals=signals.tolist(),
        forward_returns=forward_returns.tolist(),
        window_size=20,
    )
    result = detector.detect_signal_aging()

    assert isinstance(result, SignalAgingResult)
    assert result.decay_detected is True
    # Baseline IC should be higher than current
    assert abs(result.baseline_ic) > abs(result.current_ic)


def test_signal_aging_fallback() -> None:
    """When no signals provided, uses returns autocorrelation fallback."""
    returns = _stable_returns(n=500)
    detector = StrategyDriftDetector(returns, window_size=60)
    result = detector.detect_signal_aging()

    assert isinstance(result, SignalAgingResult)
    # Should still produce rolling ICs from autocorrelation
    assert len(result.rolling_ics) > 0


# ---------------------------------------------------------------------------
# Regime mismatch
# ---------------------------------------------------------------------------


def test_regime_mismatch_same() -> None:
    """Same volatility regime returns mismatch=False."""
    rng = np.random.default_rng(42)
    returns = rng.normal(0.001, 0.01, 200).tolist()  # ~15.9% annualized vol -> normal
    training = rng.normal(0.001, 0.01, 200).tolist()

    detector = StrategyDriftDetector(returns, training_returns=training, window_size=30)
    result = detector.detect_regime_mismatch()

    assert isinstance(result, RegimeMismatchResult)
    assert result.mismatch is False
    assert result.current_regime == result.training_regime
    # Vol ratio should be near 1.0
    assert 0.5 < result.volatility_ratio < 2.0


def test_regime_mismatch_different() -> None:
    """Different volatility regimes return mismatch=True."""
    rng = np.random.default_rng(42)
    # Current: high vol (~47% annualized)
    returns = rng.normal(0, 0.03, 200).tolist()
    # Training: low vol (~6% annualized)
    training = rng.normal(0.001, 0.004, 200).tolist()

    detector = StrategyDriftDetector(returns, training_returns=training, window_size=30)
    result = detector.detect_regime_mismatch()

    assert result.mismatch is True
    assert result.current_regime != result.training_regime
    assert result.volatility_ratio > 2.0  # Much higher vol


def test_regime_classification() -> None:
    """Verify regime thresholds: low_vol, normal, high_vol, crisis."""
    detector = StrategyDriftDetector(_stable_returns(n=500), window_size=60)

    assert detector._classify_regime(0.05) == "low_vol"
    assert detector._classify_regime(0.09) == "low_vol"
    assert detector._classify_regime(0.10) == "normal"
    assert detector._classify_regime(0.20) == "normal"
    assert detector._classify_regime(0.25) == "high_vol"
    assert detector._classify_regime(0.40) == "high_vol"
    assert detector._classify_regime(0.50) == "crisis"
    assert detector._classify_regime(1.00) == "crisis"


# ---------------------------------------------------------------------------
# Composite drift score
# ---------------------------------------------------------------------------


def test_drift_score_low() -> None:
    """Stable strategy should get grade A (score < 20)."""
    returns = _stable_returns(n=500)
    detector = StrategyDriftDetector(returns, window_size=60)
    score = detector.compute_drift_score()

    assert isinstance(score, DriftScore)
    assert score.grade == "A"
    assert score.score < 20
    assert len(score.alerts) == 0


def test_drift_score_high() -> None:
    """Drifting strategy should get grade D or F."""
    rng = np.random.default_rng(42)
    n = 200
    # Good first half then bad second half
    good = rng.normal(0.002, 0.01, 100)
    bad = rng.normal(-0.003, 0.02, 100)
    returns = np.concatenate([good, bad]).tolist()

    # Signals that degrade: correlated first half, noise second half
    signals = rng.normal(0, 1, n)
    forward_returns = np.zeros(n)
    forward_returns[:100] = signals[:100] * 0.8 + rng.normal(0, 0.2, 100)
    forward_returns[100:] = rng.normal(0, 1, 100)

    # Training returns with low vol to trigger regime mismatch
    training = rng.normal(0.001, 0.005, 200).tolist()

    detector = StrategyDriftDetector(
        returns=returns,
        signals=signals.tolist(),
        forward_returns=forward_returns.tolist(),
        training_returns=training,
        window_size=30,
    )
    score = detector.compute_drift_score()

    assert isinstance(score, DriftScore)
    assert score.grade in ("D", "F")
    assert score.score >= 60
    assert len(score.alerts) > 0  # At least Sharpe decay alert


def test_drift_score_components() -> None:
    """All three component scores should be present."""
    returns = _stable_returns(n=500)
    detector = StrategyDriftDetector(returns, window_size=60)
    score = detector.compute_drift_score()

    assert "sharpe_decay" in score.components
    assert "signal_aging" in score.components
    assert "regime_mismatch" in score.components

    d = score.to_dict()
    assert "score" in d
    assert "grade" in d
    assert "components" in d
    assert "alerts" in d
    assert "checked_at" in d


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_min_data_requirement() -> None:
    """Fewer than 20 returns raises ValueError."""
    with pytest.raises(ValueError, match="at least 20"):
        StrategyDriftDetector([0.01] * 19)
    with pytest.raises(ValueError, match="at least 20"):
        StrategyDriftDetector([])
    with pytest.raises(ValueError, match="at least 20"):
        StrategyDriftDetector([0.001] * 10)

    # Exactly 20 should work
    detector = StrategyDriftDetector([0.001] * 20, window_size=5)
    score = detector.compute_drift_score()
    assert score.score >= 0
