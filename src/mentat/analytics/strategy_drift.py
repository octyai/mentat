"""Strategy drift detection: Sharpe decay, signal aging, regime mismatch.

Detects when a strategy's performance characteristics drift from
its historical norms, indicating potential model staleness.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SharpeDecayResult:
    """Rolling Sharpe ratio decay detection via CUSUM."""
    current_sharpe: float
    baseline_sharpe: float
    cusum_value: float  # Cumulative sum of Sharpe deviations
    cusum_threshold: float
    alarm: bool  # True if CUSUM exceeds threshold
    decay_rate: float  # Rate of Sharpe decline (slope)
    rolling_sharpes: list[float] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_sharpe": round(self.current_sharpe, 6),
            "baseline_sharpe": round(self.baseline_sharpe, 6),
            "cusum_value": round(self.cusum_value, 6),
            "cusum_threshold": round(self.cusum_threshold, 6),
            "alarm": self.alarm,
            "decay_rate": round(self.decay_rate, 8),
            "n_windows": len(self.rolling_sharpes),
        }


@dataclass
class SignalAgingResult:
    """Signal aging via Information Coefficient (IC) decay."""
    current_ic: float
    baseline_ic: float
    ic_half_life: float | None  # Estimated half-life of IC decay (in periods)
    decay_detected: bool
    rolling_ics: list[float] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_ic": round(self.current_ic, 6),
            "baseline_ic": round(self.baseline_ic, 6),
            "ic_half_life": round(self.ic_half_life, 2) if self.ic_half_life is not None else None,
            "decay_detected": self.decay_detected,
            "n_windows": len(self.rolling_ics),
        }


@dataclass
class RegimeMismatchResult:
    """Regime mismatch detection."""
    current_regime: str  # "low_vol" | "normal" | "high_vol" | "crisis"
    training_regime: str
    mismatch: bool
    volatility_ratio: float  # current_vol / training_vol
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_regime": self.current_regime,
            "training_regime": self.training_regime,
            "mismatch": self.mismatch,
            "volatility_ratio": round(self.volatility_ratio, 4),
            "details": self.details,
        }


@dataclass
class DriftScore:
    """Composite strategy drift score."""
    score: float  # 0-100 (0 = no drift, 100 = severe drift)
    grade: str  # "A" | "B" | "C" | "D" | "F"
    components: dict[str, float]  # Individual component scores
    alerts: list[str]
    checked_at: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": round(self.score, 2),
            "grade": self.grade,
            "components": {k: round(v, 2) for k, v in self.components.items()},
            "alerts": self.alerts,
            "checked_at": self.checked_at,
        }


class StrategyDriftDetector:
    """Detect strategy performance drift using multiple methods.

    Methods:
    1. Rolling Sharpe CUSUM -- detect persistent Sharpe ratio decline
    2. Signal aging (IC decay) -- detect information coefficient degradation
    3. Regime mismatch -- detect when current market regime differs from training
    4. Composite score -- weighted combination of all methods
    """

    # Weights for composite score
    SHARPE_WEIGHT = 0.40
    IC_WEIGHT = 0.35
    REGIME_WEIGHT = 0.25

    def __init__(
        self,
        returns: list[float],
        signals: list[float] | None = None,
        forward_returns: list[float] | None = None,
        *,
        training_returns: list[float] | None = None,
        window_size: int = 30,
    ) -> None:
        """
        Args:
            returns: Strategy return series (recent).
            signals: Model signal/prediction series (same length as returns).
            forward_returns: Actual forward returns corresponding to signals.
            training_returns: Returns from the training period (for regime comparison).
            window_size: Window size for rolling computations.
        """
        if len(returns) < 20:
            raise ValueError(f"Need at least 20 returns, got {len(returns)}")

        self._returns = np.array(returns, dtype=np.float64)
        self._n = len(returns)
        self._window = min(window_size, self._n // 2)

        self._signals = np.array(signals, dtype=np.float64) if signals is not None else None
        self._forward_returns = np.array(forward_returns, dtype=np.float64) if forward_returns is not None else None
        self._training_returns = np.array(training_returns, dtype=np.float64) if training_returns is not None else None

        self._history: list[DriftScore] = []

    def detect_sharpe_decay(
        self,
        cusum_threshold: float = 3.0,
    ) -> SharpeDecayResult:
        """Detect Sharpe ratio decay using CUSUM (Cumulative Sum Control Chart).

        Computes rolling Sharpe ratios and applies CUSUM to detect
        persistent downward drift from the baseline.

        Args:
            cusum_threshold: Number of std devs for CUSUM alarm.
        """
        # Compute rolling Sharpe ratios
        rolling_sharpes: list[float] = []
        for i in range(self._window, self._n + 1):
            window_rets = self._returns[i - self._window:i]
            mean = float(np.mean(window_rets))
            std = float(np.std(window_rets, ddof=1))
            sharpe = (mean / std * math.sqrt(252)) if std > 1e-12 else 0.0
            rolling_sharpes.append(sharpe)

        if not rolling_sharpes:
            return SharpeDecayResult(0, 0, 0, cusum_threshold, False, 0, [])

        # Baseline = first half of rolling sharpes
        baseline_n = max(1, len(rolling_sharpes) // 2)
        baseline = float(np.mean(rolling_sharpes[:baseline_n]))
        current = rolling_sharpes[-1] if rolling_sharpes else 0.0

        # CUSUM: detect negative shifts (one-sided lower CUSUM)
        sharpe_std = float(np.std(rolling_sharpes)) if len(rolling_sharpes) > 1 else 1.0
        allowance = 0.5 * sharpe_std  # Slack parameter

        cusum = 0.0
        max_cusum = 0.0
        for s in rolling_sharpes:
            deviation = baseline - s  # Positive when Sharpe drops
            cusum = max(0, cusum + deviation - allowance)
            max_cusum = max(max_cusum, cusum)

        # Use the final cusum for alarm -- it reflects persistent (not transient) drift.
        # max_cusum is stored for diagnostics.
        alarm = bool(cusum > cusum_threshold * sharpe_std)

        # Linear trend (decay rate)
        if len(rolling_sharpes) >= 2:
            x = np.arange(len(rolling_sharpes))
            x_mean = np.mean(x)
            y_mean = np.mean(rolling_sharpes)
            numerator = float(np.sum((x - x_mean) * (rolling_sharpes - y_mean)))
            denominator = float(np.sum((x - x_mean) ** 2))
            decay_rate = numerator / denominator if denominator > 0 else 0.0
        else:
            decay_rate = 0.0

        return SharpeDecayResult(
            current_sharpe=float(current),
            baseline_sharpe=float(baseline),
            cusum_value=cusum,
            cusum_threshold=cusum_threshold * sharpe_std,
            alarm=alarm,
            decay_rate=decay_rate,
            rolling_sharpes=[round(s, 6) for s in rolling_sharpes],
        )

    def detect_signal_aging(
        self,
        decay_threshold: float = 0.5,
    ) -> SignalAgingResult:
        """Detect signal aging via Information Coefficient (IC) decay.

        IC = rank correlation between signals and forward returns.
        Tracks rolling IC and estimates its half-life.

        Args:
            decay_threshold: IC must drop below this fraction of baseline to flag decay.
        """
        if self._signals is None or self._forward_returns is None:
            # Fallback: use returns autocorrelation as proxy
            return self._detect_ic_from_returns(decay_threshold)

        if len(self._signals) != self._n or len(self._forward_returns) != self._n:
            raise ValueError("signals and forward_returns must match returns length")

        # Rolling IC (Spearman rank correlation)
        rolling_ics: list[float] = []
        for i in range(self._window, self._n + 1):
            sig_window = self._signals[i - self._window:i]
            ret_window = self._forward_returns[i - self._window:i]

            # Rank correlation
            sig_ranks = np.argsort(np.argsort(sig_window)).astype(np.float64)
            ret_ranks = np.argsort(np.argsort(ret_window)).astype(np.float64)

            sig_ranks -= np.mean(sig_ranks)
            ret_ranks -= np.mean(ret_ranks)

            denom = np.sqrt(np.sum(sig_ranks ** 2) * np.sum(ret_ranks ** 2))
            ic = float(np.sum(sig_ranks * ret_ranks) / denom) if denom > 1e-12 else 0.0
            rolling_ics.append(ic)

        if not rolling_ics:
            return SignalAgingResult(0, 0, None, False, [])

        baseline_n = max(1, len(rolling_ics) // 2)
        baseline_ic = float(np.mean(rolling_ics[:baseline_n]))
        current_ic = float(rolling_ics[-1])

        # Estimate half-life via exponential decay fit
        half_life = self._estimate_half_life(rolling_ics)

        # Decay detected if current IC < decay_threshold * baseline
        decay_detected = abs(current_ic) < abs(baseline_ic) * decay_threshold if abs(baseline_ic) > 0.01 else False

        return SignalAgingResult(
            current_ic=current_ic,
            baseline_ic=baseline_ic,
            ic_half_life=half_life,
            decay_detected=decay_detected,
            rolling_ics=[round(ic, 6) for ic in rolling_ics],
        )

    def _detect_ic_from_returns(self, decay_threshold: float) -> SignalAgingResult:
        """Fallback IC detection using returns autocorrelation."""
        rolling_ics: list[float] = []
        for i in range(self._window + 1, self._n + 1):
            curr = self._returns[i - self._window:i]
            prev = self._returns[i - self._window - 1:i - 1]

            # Simple correlation as IC proxy
            c_mean = np.mean(curr)
            p_mean = np.mean(prev)
            num = float(np.sum((curr - c_mean) * (prev - p_mean)))
            den = math.sqrt(float(np.sum((curr - c_mean) ** 2) * np.sum((prev - p_mean) ** 2)))
            ic = num / den if den > 1e-12 else 0.0
            rolling_ics.append(ic)

        if not rolling_ics:
            return SignalAgingResult(0, 0, None, False, [])

        baseline_n = max(1, len(rolling_ics) // 2)
        baseline_ic = float(np.mean(rolling_ics[:baseline_n]))
        current_ic = float(rolling_ics[-1])
        half_life = self._estimate_half_life(rolling_ics)
        decay_detected = abs(current_ic) < abs(baseline_ic) * decay_threshold if abs(baseline_ic) > 0.01 else False

        return SignalAgingResult(current_ic, baseline_ic, half_life, decay_detected,
                                [round(ic, 6) for ic in rolling_ics])

    def detect_regime_mismatch(self) -> RegimeMismatchResult:
        """Detect if current market regime differs from training regime.

        Uses realized volatility as the primary regime indicator.
        """
        current_vol = float(np.std(self._returns, ddof=1)) * math.sqrt(252)

        if self._training_returns is not None and len(self._training_returns) >= 10:
            training_vol = float(np.std(self._training_returns, ddof=1)) * math.sqrt(252)
        else:
            # Use first half as "training" proxy
            half = max(10, self._n // 2)
            training_vol = float(np.std(self._returns[:half], ddof=1)) * math.sqrt(252)

        training_vol = max(training_vol, 1e-8)
        vol_ratio = current_vol / training_vol

        # Classify regimes
        current_regime = self._classify_regime(current_vol)
        training_regime = self._classify_regime(training_vol)

        mismatch = current_regime != training_regime

        return RegimeMismatchResult(
            current_regime=current_regime,
            training_regime=training_regime,
            mismatch=mismatch,
            volatility_ratio=vol_ratio,
            details={
                "current_vol_annualized": round(current_vol, 6),
                "training_vol_annualized": round(training_vol, 6),
            },
        )

    def compute_drift_score(self) -> DriftScore:
        """Compute composite drift score from all detection methods.

        Score: 0 = no drift, 100 = severe drift.
        Grade: A (0-20), B (20-40), C (40-60), D (60-80), F (80-100).
        """
        alerts: list[str] = []
        components: dict[str, float] = {}

        # 1. Sharpe decay
        sharpe_result = self.detect_sharpe_decay()
        if sharpe_result.alarm:
            sharpe_score = min(100, sharpe_result.cusum_value / max(sharpe_result.cusum_threshold, 1e-8) * 100)
            alerts.append(f"Sharpe decay detected: {sharpe_result.current_sharpe:.3f} vs baseline {sharpe_result.baseline_sharpe:.3f}")
        else:
            # Score based on relative decline
            if abs(sharpe_result.baseline_sharpe) > 0.01:
                decline = max(0, 1 - sharpe_result.current_sharpe / sharpe_result.baseline_sharpe) * 100
            else:
                decline = 0
            sharpe_score = min(100, decline)
        components["sharpe_decay"] = sharpe_score

        # 2. Signal aging
        ic_result = self.detect_signal_aging()
        if ic_result.decay_detected:
            alerts.append(f"Signal aging: IC dropped from {ic_result.baseline_ic:.3f} to {ic_result.current_ic:.3f}")
            ic_score = min(100, (1 - abs(ic_result.current_ic) / max(abs(ic_result.baseline_ic), 1e-8)) * 100)
        else:
            ic_score = 0.0
        components["signal_aging"] = max(0, ic_score)

        # 3. Regime mismatch
        regime_result = self.detect_regime_mismatch()
        if regime_result.mismatch:
            alerts.append(f"Regime mismatch: current={regime_result.current_regime}, training={regime_result.training_regime}")
            # Score based on volatility ratio deviation from 1.0
            regime_score = min(100, abs(regime_result.volatility_ratio - 1.0) * 100)
        else:
            regime_score = max(0, min(50, abs(regime_result.volatility_ratio - 1.0) * 50))
        components["regime_mismatch"] = regime_score

        # Weighted composite
        score = (
            components["sharpe_decay"] * self.SHARPE_WEIGHT
            + components["signal_aging"] * self.IC_WEIGHT
            + components["regime_mismatch"] * self.REGIME_WEIGHT
        )
        score = max(0, min(100, score))

        # Grade
        if score < 20:
            grade = "A"
        elif score < 40:
            grade = "B"
        elif score < 60:
            grade = "C"
        elif score < 80:
            grade = "D"
        else:
            grade = "F"

        drift_score = DriftScore(
            score=score,
            grade=grade,
            components=components,
            alerts=alerts,
        )

        self._history.append(drift_score)
        return drift_score

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get recent drift score history."""
        return [d.to_dict() for d in self._history[-limit:]]

    def _classify_regime(self, annualized_vol: float) -> str:
        """Classify volatility regime."""
        if annualized_vol < 0.10:
            return "low_vol"
        elif annualized_vol < 0.25:
            return "normal"
        elif annualized_vol < 0.50:
            return "high_vol"
        else:
            return "crisis"

    def _estimate_half_life(self, series: list[float]) -> float | None:
        """Estimate exponential decay half-life of a series."""
        if len(series) < 3:
            return None

        arr = np.array(series)
        # Use log-linear regression on absolute values
        abs_arr = np.abs(arr)
        # Filter zeros
        mask = abs_arr > 1e-12
        if np.sum(mask) < 3:
            return None

        log_vals = np.log(abs_arr[mask])
        x = np.arange(len(log_vals), dtype=np.float64)

        x_mean = np.mean(x)
        y_mean = np.mean(log_vals)

        num = float(np.sum((x - x_mean) * (log_vals - y_mean)))
        den = float(np.sum((x - x_mean) ** 2))

        if den < 1e-12:
            return None

        slope = num / den

        if slope >= 0:
            return None  # Not decaying

        half_life = -math.log(2) / slope
        return half_life if half_life > 0 else None
