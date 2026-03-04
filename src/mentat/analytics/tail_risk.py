"""Tail risk analytics: CVaR, Expected Shortfall, EVT, stress testing.

Provides parametric and historical CVaR, Expected Shortfall decomposition,
Extreme Value Theory (GPD) tail estimation, and stress testing framework.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class CVaRResult:
    """Conditional Value at Risk result."""
    confidence_level: float  # e.g. 0.95
    var: float  # Value at Risk
    cvar: float  # Conditional VaR (Expected Shortfall)
    method: str  # "historical" or "parametric"
    n_observations: int
    n_tail: int  # Number of observations in the tail
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "confidence_level": self.confidence_level,
            "var": round(self.var, 8),
            "cvar": round(self.cvar, 8),
            "method": self.method,
            "n_observations": self.n_observations,
            "n_tail": self.n_tail,
            "details": self.details,
        }


@dataclass
class ESDecomposition:
    """Expected Shortfall decomposition by component/factor."""
    total_es: float
    component_contributions: dict[str, float]
    component_percentages: dict[str, float]
    confidence_level: float
    n_observations: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_es": round(self.total_es, 8),
            "component_contributions": {k: round(v, 8) for k, v in self.component_contributions.items()},
            "component_percentages": {k: round(v, 4) for k, v in self.component_percentages.items()},
            "confidence_level": self.confidence_level,
            "n_observations": self.n_observations,
        }


@dataclass
class EVTResult:
    """Extreme Value Theory (GPD) tail estimation result."""
    threshold: float
    shape_xi: float  # GPD shape parameter
    scale_sigma: float  # GPD scale parameter
    n_exceedances: int
    n_total: int
    tail_index: float  # 1/xi (Pareto tail index)
    var_estimates: dict[str, float]  # VaR at various confidence levels
    cvar_estimates: dict[str, float]  # CVaR at various levels

    def to_dict(self) -> dict[str, Any]:
        return {
            "threshold": round(self.threshold, 8),
            "shape_xi": round(self.shape_xi, 6),
            "scale_sigma": round(self.scale_sigma, 6),
            "n_exceedances": self.n_exceedances,
            "n_total": self.n_total,
            "tail_index": round(self.tail_index, 4) if not math.isinf(self.tail_index) else None,
            "var_estimates": {k: round(v, 8) for k, v in self.var_estimates.items()},
            "cvar_estimates": {k: round(v, 8) for k, v in self.cvar_estimates.items()},
        }


@dataclass
class StressTestResult:
    """Result of a stress test scenario."""
    scenario_name: str
    shock_magnitude: float
    portfolio_impact: float
    var_impact: float
    cvar_impact: float
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_name": self.scenario_name,
            "shock_magnitude": round(self.shock_magnitude, 6),
            "portfolio_impact": round(self.portfolio_impact, 8),
            "var_impact": round(self.var_impact, 8),
            "cvar_impact": round(self.cvar_impact, 8),
            "details": self.details,
        }


class TailRiskAnalyzer:
    """Comprehensive tail risk analysis.

    Provides:
    - Parametric CVaR (normal distribution assumption)
    - Historical CVaR (empirical distribution)
    - Expected Shortfall decomposition
    - EVT/GPD tail estimation
    - Stress testing
    """

    def __init__(self, returns: list[float]) -> None:
        if len(returns) < 10:
            raise ValueError(f"Need at least 10 returns, got {len(returns)}")
        self._returns = np.array(returns, dtype=np.float64)
        self._n = len(returns)
        self._mean = float(np.mean(self._returns))
        self._std = float(np.std(self._returns, ddof=1))

    @property
    def n_observations(self) -> int:
        return self._n

    def compute_historical_cvar(self, confidence: float = 0.95) -> CVaRResult:
        """Historical (empirical) CVaR.

        VaR = quantile at (1 - confidence) of the loss distribution.
        CVaR = mean of returns below VaR.
        """
        if not 0.5 < confidence < 1.0:
            raise ValueError(f"confidence must be in (0.5, 1.0), got {confidence}")

        alpha = 1 - confidence
        sorted_returns = np.sort(self._returns)
        var_idx = int(np.floor(alpha * self._n))
        var_idx = max(0, min(var_idx, self._n - 1))
        var = float(sorted_returns[var_idx])

        # CVaR = mean of returns <= VaR
        tail = sorted_returns[sorted_returns <= var]
        if len(tail) == 0:
            tail = sorted_returns[:max(1, var_idx + 1)]
        cvar = float(np.mean(tail))

        return CVaRResult(
            confidence_level=confidence,
            var=var,
            cvar=cvar,
            method="historical",
            n_observations=self._n,
            n_tail=len(tail),
            details={
                "mean": round(self._mean, 8),
                "std": round(self._std, 8),
                "min": round(float(np.min(self._returns)), 8),
                "max": round(float(np.max(self._returns)), 8),
                "skewness": round(float(self._compute_skewness()), 6),
                "kurtosis": round(float(self._compute_kurtosis()), 6),
            },
        )

    def compute_parametric_cvar(self, confidence: float = 0.95) -> CVaRResult:
        """Parametric CVaR assuming normal distribution.

        VaR = mu + sigma * z_alpha
        CVaR = mu - sigma * phi(z_alpha) / alpha
        """
        from scipy import stats

        if not 0.5 < confidence < 1.0:
            raise ValueError(f"confidence must be in (0.5, 1.0), got {confidence}")

        alpha = 1 - confidence
        z_alpha = stats.norm.ppf(alpha)
        var = self._mean + self._std * z_alpha

        # CVaR for normal: mu - sigma * phi(z_alpha) / alpha
        phi_z = stats.norm.pdf(z_alpha)
        cvar = self._mean - self._std * phi_z / alpha

        return CVaRResult(
            confidence_level=confidence,
            var=var,
            cvar=cvar,
            method="parametric",
            n_observations=self._n,
            n_tail=int(np.floor(alpha * self._n)),
            details={
                "mean": round(self._mean, 8),
                "std": round(self._std, 8),
                "z_alpha": round(z_alpha, 6),
                "phi_z_alpha": round(phi_z, 6),
                "normal_assumption": True,
            },
        )

    def compute_es_decomposition(
        self,
        component_returns: dict[str, list[float]],
        confidence: float = 0.95,
    ) -> ESDecomposition:
        """Decompose Expected Shortfall by component/factor.

        Uses Euler allocation: each component's contribution is the average
        of its returns conditional on the total being in the tail.

        Args:
            component_returns: Dict mapping component name to its return series.
                Each must have the same length as self._returns.
            confidence: Confidence level for ES.
        """
        alpha = 1 - confidence
        sorted_indices = np.argsort(self._returns)
        n_tail = max(1, int(np.floor(alpha * self._n)))
        tail_indices = sorted_indices[:n_tail]

        total_es = float(np.mean(self._returns[tail_indices]))

        contributions: dict[str, float] = {}
        for name, comp_ret in component_returns.items():
            comp = np.array(comp_ret, dtype=np.float64)
            if len(comp) != self._n:
                raise ValueError(f"Component '{name}' has {len(comp)} returns, expected {self._n}")
            contributions[name] = float(np.mean(comp[tail_indices]))

        # Percentages
        total_abs = sum(abs(v) for v in contributions.values()) or 1e-12
        percentages = {k: abs(v) / total_abs * 100 for k, v in contributions.items()}

        return ESDecomposition(
            total_es=total_es,
            component_contributions=contributions,
            component_percentages=percentages,
            confidence_level=confidence,
            n_observations=self._n,
        )

    def compute_evt_gpd(
        self,
        threshold_quantile: float = 0.90,
    ) -> EVTResult:
        """Extreme Value Theory: fit Generalized Pareto Distribution to tail.

        Uses the Peaks-Over-Threshold (POT) method.
        Fits GPD to losses exceeding a threshold (negative returns below the quantile).

        Args:
            threshold_quantile: Quantile for threshold selection (0.8-0.99).
        """
        if not 0.5 < threshold_quantile < 1.0:
            raise ValueError("threshold_quantile must be in (0.5, 1.0)")

        # Work with losses (negated returns)
        losses = -self._returns
        threshold = float(np.quantile(losses, threshold_quantile))

        exceedances = losses[losses > threshold] - threshold
        n_exceed = len(exceedances)

        if n_exceed < 5:
            # Not enough exceedances for reliable GPD fit
            logger.warning("Only %d exceedances for EVT; results may be unreliable", n_exceed)
            # Fall back to empirical
            shape_xi = 0.0
            scale_sigma = float(np.std(exceedances)) if n_exceed > 1 else 0.01
        else:
            # Method of moments estimation for GPD
            mean_excess = float(np.mean(exceedances))
            var_excess = float(np.var(exceedances, ddof=1))

            if mean_excess > 0:
                shape_xi = 0.5 * (mean_excess ** 2 / var_excess - 1) if var_excess > 0 else 0.0
                scale_sigma = mean_excess * (1 + shape_xi) / 2 if shape_xi > -0.5 else mean_excess
            else:
                shape_xi = 0.0
                scale_sigma = max(0.001, float(np.std(exceedances)))

        # Clamp shape parameter
        shape_xi = max(-0.5, min(2.0, shape_xi))
        scale_sigma = max(1e-8, scale_sigma)

        tail_index = 1.0 / shape_xi if abs(shape_xi) > 1e-6 else float("inf")

        # VaR and CVaR at various confidence levels using GPD
        exceed_prob = n_exceed / self._n
        var_estimates: dict[str, float] = {}
        cvar_estimates: dict[str, float] = {}

        for conf_str, conf in [("0.95", 0.95), ("0.99", 0.99), ("0.999", 0.999)]:
            p = 1 - conf
            if exceed_prob > 0 and scale_sigma > 0:
                if abs(shape_xi) > 1e-6:
                    var_gpd = threshold + (scale_sigma / shape_xi) * ((p / exceed_prob) ** (-shape_xi) - 1)
                else:
                    var_gpd = threshold + scale_sigma * math.log(exceed_prob / p)

                # CVaR from GPD
                if shape_xi < 1:
                    cvar_gpd = var_gpd / (1 - shape_xi) + (scale_sigma - shape_xi * threshold) / (1 - shape_xi)
                else:
                    cvar_gpd = var_gpd * 1.5  # Approximation when shape >= 1
            else:
                var_gpd = threshold
                cvar_gpd = threshold

            var_estimates[conf_str] = -var_gpd  # Convert back to returns (negative)
            cvar_estimates[conf_str] = -cvar_gpd

        return EVTResult(
            threshold=-threshold,  # Convert to return space
            shape_xi=shape_xi,
            scale_sigma=scale_sigma,
            n_exceedances=n_exceed,
            n_total=self._n,
            tail_index=tail_index,
            var_estimates=var_estimates,
            cvar_estimates=cvar_estimates,
        )

    def run_stress_test(
        self,
        scenarios: list[dict[str, Any]] | None = None,
        confidence: float = 0.95,
    ) -> list[StressTestResult]:
        """Run stress test scenarios.

        Each scenario applies a shock to the return distribution and
        measures the impact on VaR and CVaR.

        Args:
            scenarios: List of dicts with 'name' and 'shock' (multiplicative or additive).
                Default scenarios if None.
            confidence: Confidence level for VaR/CVaR impact calculation.
        """
        if scenarios is None:
            scenarios = [
                {"name": "mild_downturn", "shock": -0.02, "type": "additive"},
                {"name": "moderate_crash", "shock": -0.05, "type": "additive"},
                {"name": "severe_crash", "shock": -0.10, "type": "additive"},
                {"name": "volatility_spike", "shock": 2.0, "type": "vol_multiply"},
                {"name": "tail_extension", "shock": 1.5, "type": "tail_multiply"},
            ]

        # Baseline CVaR
        baseline = self.compute_historical_cvar(confidence)

        results: list[StressTestResult] = []
        for scenario in scenarios:
            name = scenario.get("name", "unnamed")
            shock = scenario.get("shock", 0.0)
            shock_type = scenario.get("type", "additive")

            if shock_type == "additive":
                stressed = self._returns + shock
            elif shock_type == "vol_multiply":
                stressed = self._mean + (self._returns - self._mean) * shock
            elif shock_type == "tail_multiply":
                # Only amplify the left tail
                stressed = self._returns.copy()
                tail_mask = stressed < self._mean
                stressed[tail_mask] = self._mean + (stressed[tail_mask] - self._mean) * shock
            else:
                stressed = self._returns + shock

            # Compute stressed CVaR
            stressed_analyzer = TailRiskAnalyzer(stressed.tolist())
            stressed_cvar = stressed_analyzer.compute_historical_cvar(confidence)

            portfolio_impact = float(np.mean(stressed) - self._mean)

            results.append(StressTestResult(
                scenario_name=name,
                shock_magnitude=shock,
                portfolio_impact=portfolio_impact,
                var_impact=stressed_cvar.var - baseline.var,
                cvar_impact=stressed_cvar.cvar - baseline.cvar,
                details={
                    "type": shock_type,
                    "baseline_var": round(baseline.var, 8),
                    "stressed_var": round(stressed_cvar.var, 8),
                    "baseline_cvar": round(baseline.cvar, 8),
                    "stressed_cvar": round(stressed_cvar.cvar, 8),
                },
            ))

        return results

    def generate_report(self, confidence: float = 0.95) -> dict[str, Any]:
        """Generate a comprehensive tail risk report."""
        hist_cvar = self.compute_historical_cvar(confidence)
        param_cvar = self.compute_parametric_cvar(confidence)
        evt = self.compute_evt_gpd()
        stress = self.run_stress_test(confidence=confidence)

        return {
            "historical_cvar": hist_cvar.to_dict(),
            "parametric_cvar": param_cvar.to_dict(),
            "evt_gpd": evt.to_dict(),
            "stress_tests": [s.to_dict() for s in stress],
            "summary": {
                "n_observations": self._n,
                "mean_return": round(self._mean, 8),
                "std_dev": round(self._std, 8),
                "skewness": round(float(self._compute_skewness()), 6),
                "kurtosis": round(float(self._compute_kurtosis()), 6),
                "confidence_level": confidence,
            },
        }

    def _compute_skewness(self) -> float:
        """Sample skewness."""
        if self._std < 1e-12:
            return 0.0
        return float(np.mean(((self._returns - self._mean) / self._std) ** 3))

    def _compute_kurtosis(self) -> float:
        """Excess kurtosis (kurtosis - 3)."""
        if self._std < 1e-12:
            return 0.0
        return float(np.mean(((self._returns - self._mean) / self._std) ** 4) - 3)
