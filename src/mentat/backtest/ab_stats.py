# Statistical utilities for model A/B testing.

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


@dataclass
class StatTestResult:
    """Result of a statistical test."""
    test_name: str
    statistic: float
    p_value: float
    significant: bool  # p_value < alpha
    alpha: float = 0.05
    effect_size: float | None = None
    ci_lower: float | None = None
    ci_upper: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_name": self.test_name,
            "statistic": round(self.statistic, 6),
            "p_value": round(self.p_value, 6),
            "significant": self.significant,
            "alpha": self.alpha,
            "effect_size": round(self.effect_size, 6) if self.effect_size is not None else None,
            "ci_lower": round(self.ci_lower, 6) if self.ci_lower is not None else None,
            "ci_upper": round(self.ci_upper, 6) if self.ci_upper is not None else None,
            "extra": self.extra,
        }


def paired_ttest(a: list[float] | np.ndarray, b: list[float] | np.ndarray, alpha: float = 0.05) -> StatTestResult:
    """Paired t-test on per-trade PnL arrays.

    Tests H0: mean(a) == mean(b). Uses scipy.stats.ttest_rel.
    """
    a_arr = np.asarray(a, dtype=np.float64)
    b_arr = np.asarray(b, dtype=np.float64)
    n = min(len(a_arr), len(b_arr))
    if n < 2:
        return StatTestResult(test_name="paired_ttest", statistic=0.0, p_value=1.0, significant=False, alpha=alpha)
    a_arr = a_arr[:n]
    b_arr = b_arr[:n]
    stat, pval = stats.ttest_rel(a_arr, b_arr)
    # Handle NaN (e.g., identical arrays → zero-variance diff)
    if math.isnan(stat) or math.isnan(pval):
        return StatTestResult(test_name="paired_ttest", statistic=0.0, p_value=1.0, significant=False, alpha=alpha, extra={"n_pairs": n})
    return StatTestResult(
        test_name="paired_ttest",
        statistic=float(stat),
        p_value=float(pval),
        significant=float(pval) < alpha,
        alpha=alpha,
        extra={"n_pairs": n},
    )


def bootstrap_ci(
    a: list[float] | np.ndarray,
    b: list[float] | np.ndarray,
    n_bootstrap: int = 10000,
    confidence: float = 0.95,
    alpha: float = 0.05,
    seed: int = 42,
) -> StatTestResult:
    """Bootstrap confidence interval for mean difference (a - b).

    Significant if CI doesn't include 0.
    """
    rng = np.random.RandomState(seed)
    a_arr = np.asarray(a, dtype=np.float64)
    b_arr = np.asarray(b, dtype=np.float64)
    n = min(len(a_arr), len(b_arr))
    if n < 2:
        return StatTestResult(test_name="bootstrap_ci", statistic=0.0, p_value=1.0, significant=False, alpha=alpha)
    a_arr = a_arr[:n]
    b_arr = b_arr[:n]
    diff = a_arr - b_arr
    observed_mean = float(diff.mean())

    boot_means = np.array([
        rng.choice(diff, size=n, replace=True).mean()
        for _ in range(n_bootstrap)
    ])

    tail = (1 - confidence) / 2
    ci_lower = float(np.percentile(boot_means, tail * 100))
    ci_upper = float(np.percentile(boot_means, (1 - tail) * 100))

    # p-value approximation: fraction of bootstrap samples on wrong side of 0
    if observed_mean >= 0:
        p_val = float(np.mean(boot_means <= 0)) * 2  # two-sided
    else:
        p_val = float(np.mean(boot_means >= 0)) * 2
    p_val = min(p_val, 1.0)

    sig = ci_lower > 0 or ci_upper < 0  # CI doesn't include 0

    return StatTestResult(
        test_name="bootstrap_ci",
        statistic=observed_mean,
        p_value=p_val,
        significant=sig,
        alpha=alpha,
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        extra={"n_bootstrap": n_bootstrap, "confidence": confidence, "n_pairs": n},
    )


def cohens_d(a: list[float] | np.ndarray, b: list[float] | np.ndarray) -> float:
    """Cohen's d effect size for paired samples.

    d = mean(a-b) / std(a-b). Small ~0.2, medium ~0.5, large ~0.8.
    """
    a_arr = np.asarray(a, dtype=np.float64)
    b_arr = np.asarray(b, dtype=np.float64)
    n = min(len(a_arr), len(b_arr))
    if n < 2:
        return 0.0
    diff = a_arr[:n] - b_arr[:n]
    std = float(diff.std(ddof=1))
    if std < 1e-12:
        # If mean is non-zero but std is 0 (all diffs identical), effect is infinite — cap at large value
        mean_d = float(diff.mean())
        if abs(mean_d) > 1e-12:
            return math.copysign(10.0, mean_d)
        return 0.0
    return float(diff.mean() / std)


def compute_stat_test(
    a: list[float] | np.ndarray,
    b: list[float] | np.ndarray,
    method: str = "paired_ttest",
    alpha: float = 0.05,
    **kwargs: Any,
) -> StatTestResult:
    """Dispatch to the appropriate statistical test."""
    if method == "paired_ttest":
        result = paired_ttest(a, b, alpha=alpha)
    elif method == "bootstrap_ci":
        result = bootstrap_ci(a, b, alpha=alpha, **kwargs)
    else:
        raise ValueError(f"Unknown stat test method: {method}")
    result.effect_size = cohens_d(a, b)
    return result
