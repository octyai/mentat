# Convexity validation: gamma proxy, tail metrics, crisis alpha, bundle builder.

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Gamma proxy (quadratic regression)
# ---------------------------------------------------------------------------


def compute_gamma_proxy(
    strategy_returns: np.ndarray,
    benchmark_returns: np.ndarray,
) -> dict[str, float]:
    """Quadratic regression: R_s = alpha + beta * R_b + gamma * R_b^2 + eps.

    Gamma > 0 indicates positive convexity (strategy benefits from large moves).

    Returns:
        Dict with alpha, beta, gamma coefficients and r_squared.
    """
    s = np.asarray(strategy_returns, dtype=np.float64)
    b = np.asarray(benchmark_returns, dtype=np.float64)

    # Align lengths
    n = min(len(s), len(b))
    s, b = s[:n], b[:n]

    # Remove NaN
    mask = ~(np.isnan(s) | np.isnan(b))
    s, b = s[mask], b[mask]

    if len(s) < 10:
        return {"alpha": 0.0, "beta": 0.0, "gamma": 0.0, "r_squared": 0.0}

    # X = [1, b, b^2]
    X = np.column_stack([np.ones(len(b)), b, b ** 2])
    # OLS
    try:
        coeffs, residuals, _, _ = np.linalg.lstsq(X, s, rcond=None)
    except np.linalg.LinAlgError:
        return {"alpha": 0.0, "beta": 0.0, "gamma": 0.0, "r_squared": 0.0}

    alpha, beta, gamma = float(coeffs[0]), float(coeffs[1]), float(coeffs[2])

    # R-squared
    y_pred = X @ coeffs
    ss_res = float(np.sum((s - y_pred) ** 2))
    ss_tot = float(np.sum((s - s.mean()) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0

    return {
        "alpha": round(alpha, 8),
        "beta": round(beta, 6),
        "gamma": round(gamma, 6),
        "r_squared": round(r_squared, 6),
    }


# ---------------------------------------------------------------------------
# Tail metrics
# ---------------------------------------------------------------------------


def compute_tail_metrics(returns: np.ndarray) -> dict[str, float]:
    """Compute distribution tail metrics: skew, kurtosis, tail ratio, VaR, CVaR.

    Args:
        returns: Array of period returns.

    Returns:
        Dict with skewness, kurtosis, tail_ratio_95_5, var_5pct, cvar_5pct.
    """
    r = np.asarray(returns, dtype=np.float64)
    r = r[~np.isnan(r)]

    if len(r) < 10:
        return {
            "skewness": 0.0, "kurtosis": 0.0, "tail_ratio_95_5": 1.0,
            "var_5pct": 0.0, "cvar_5pct": 0.0, "n_obs": len(r),
        }

    skew = float(np.mean(((r - r.mean()) / r.std()) ** 3)) if r.std() > 0 else 0.0
    kurt = float(np.mean(((r - r.mean()) / r.std()) ** 4) - 3.0) if r.std() > 0 else 0.0

    p5 = float(np.percentile(r, 5))
    p95 = float(np.percentile(r, 95))
    median = float(np.median(r))
    tail_ratio = abs(p95 - median) / abs(p5 - median) if abs(p5 - median) > 1e-12 else 1.0

    var_5 = float(np.percentile(r, 5))  # 5th percentile (loss tail)
    cvar_5 = float(r[r <= var_5].mean()) if np.any(r <= var_5) else var_5

    return {
        "skewness": round(skew, 6),
        "kurtosis": round(kurt, 6),
        "tail_ratio_95_5": round(tail_ratio, 6),
        "var_5pct": round(var_5, 6),
        "cvar_5pct": round(cvar_5, 6),
        "n_obs": int(len(r)),
    }


# ---------------------------------------------------------------------------
# Crisis alpha
# ---------------------------------------------------------------------------


@dataclass
class CrisisWindow:
    """A period where benchmark experienced a significant drawdown."""
    start_idx: int
    end_idx: int
    benchmark_return: float
    strategy_return: float
    crisis_alpha: float


def compute_crisis_alpha(
    strategy_returns: np.ndarray,
    benchmark_returns: np.ndarray,
    crisis_threshold: float = -0.05,
    window_size: int = 20,
) -> dict[str, Any]:
    """Identify crisis windows and compute strategy alpha during crises.

    A crisis window is defined as a rolling period where cumulative benchmark
    return falls below crisis_threshold.

    Args:
        strategy_returns: Strategy period returns.
        benchmark_returns: Benchmark period returns.
        crisis_threshold: Cumulative return threshold for crisis (default -5%).
        window_size: Rolling window size (default 20 periods).

    Returns:
        Dict with crisis_windows list, mean_crisis_alpha, and n_crises.
    """
    s = np.asarray(strategy_returns, dtype=np.float64)
    b = np.asarray(benchmark_returns, dtype=np.float64)
    n = min(len(s), len(b))
    s, b = s[:n], b[:n]

    if n < window_size:
        return {"crisis_windows": [], "mean_crisis_alpha": 0.0, "n_crises": 0}

    # Rolling cumulative benchmark return
    windows: list[CrisisWindow] = []
    visited = set()

    for i in range(n - window_size + 1):
        if i in visited:
            continue
        b_cum = float(np.sum(b[i:i + window_size]))
        if b_cum < crisis_threshold:
            s_cum = float(np.sum(s[i:i + window_size]))
            alpha = s_cum - b_cum
            windows.append(CrisisWindow(
                start_idx=i,
                end_idx=i + window_size - 1,
                benchmark_return=round(b_cum, 6),
                strategy_return=round(s_cum, 6),
                crisis_alpha=round(alpha, 6),
            ))
            # Skip overlapping windows
            for j in range(i, i + window_size):
                visited.add(j)

    mean_alpha = float(np.mean([w.crisis_alpha for w in windows])) if windows else 0.0

    return {
        "crisis_windows": [
            {
                "start_idx": w.start_idx,
                "end_idx": w.end_idx,
                "benchmark_return": w.benchmark_return,
                "strategy_return": w.strategy_return,
                "crisis_alpha": w.crisis_alpha,
            }
            for w in windows
        ],
        "mean_crisis_alpha": round(mean_alpha, 6),
        "n_crises": len(windows),
    }


# ---------------------------------------------------------------------------
# Report and bundle
# ---------------------------------------------------------------------------


def generate_convexity_report(
    gamma: dict[str, float],
    tails: dict[str, float],
    crisis: dict[str, Any],
) -> str:
    """Generate markdown report for convexity bundle."""
    lines: list[str] = []
    lines.append("# Convexity Validation Report\n")

    lines.append("## Gamma Proxy (Quadratic Regression)\n")
    lines.append(f"- Alpha: {gamma['alpha']:.8f}")
    lines.append(f"- Beta: {gamma['beta']:.6f}")
    lines.append(f"- Gamma: {gamma['gamma']:.6f}")
    lines.append(f"- R²: {gamma['r_squared']:.6f}")
    lines.append(f"- Convexity: {'Positive (gamma > 0)' if gamma['gamma'] > 0 else 'Negative/flat'}\n")

    lines.append("## Tail Metrics\n")
    lines.append(f"- Skewness: {tails['skewness']:.4f}")
    lines.append(f"- Excess kurtosis: {tails['kurtosis']:.4f}")
    lines.append(f"- Tail ratio (95/5): {tails['tail_ratio_95_5']:.4f}")
    lines.append(f"- VaR (5%): {tails['var_5pct']:.6f}")
    lines.append(f"- CVaR (5%): {tails['cvar_5pct']:.6f}")
    lines.append(f"- Observations: {tails['n_obs']}\n")

    lines.append("## Crisis Alpha\n")
    lines.append(f"- Crisis windows: {crisis['n_crises']}")
    lines.append(f"- Mean crisis alpha: {crisis['mean_crisis_alpha']:.6f}\n")
    if crisis["crisis_windows"]:
        lines.append("| Window | Benchmark | Strategy | Alpha |")
        lines.append("|--------|-----------|----------|-------|")
        for w in crisis["crisis_windows"][:20]:  # Cap display
            lines.append(
                f"| {w['start_idx']}-{w['end_idx']} "
                f"| {w['benchmark_return']:.4f} "
                f"| {w['strategy_return']:.4f} "
                f"| {w['crisis_alpha']:.4f} |"
            )
        lines.append("")

    return "\n".join(lines)


def build_convexity_bundle(
    strategy_returns: list[float] | np.ndarray,
    benchmark_returns: list[float] | np.ndarray,
    output_dir: str | Path,
    *,
    crisis_threshold: float = -0.05,
    crisis_window_size: int = 20,
    name: str | None = None,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Run convexity validation and write a validated bundle.

    Args:
        strategy_returns: Strategy period returns.
        benchmark_returns: Benchmark period returns.
        output_dir: Bundle output directory.
        crisis_threshold: Cumulative return threshold for crisis windows.
        crisis_window_size: Rolling window size for crisis detection.
        name: Bundle name.
        artifacts_index_path: Path to artifacts index.

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter

    output_dir = Path(output_dir)
    s = np.asarray(strategy_returns, dtype=np.float64)
    b = np.asarray(benchmark_returns, dtype=np.float64)

    # Compute metrics
    gamma = compute_gamma_proxy(s, b)
    tails = compute_tail_metrics(s)
    crisis = compute_crisis_alpha(s, b, crisis_threshold=crisis_threshold, window_size=crisis_window_size)

    # Write bundle
    bundle_name = name or "convexity_validation"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.CONVEXITY,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    metrics = {
        "gamma_proxy": gamma,
        "tail_metrics": tails,
        "crisis_alpha": crisis,
        "config": {
            "crisis_threshold": crisis_threshold,
            "crisis_window_size": crisis_window_size,
        },
    }
    writer.add_json("convexity_metrics.json", metrics)

    report = generate_convexity_report(gamma, tails, crisis)
    writer.write_report(report)

    ds_hash = hashlib.sha256(f"{len(s)}:{float(s.sum()):.6f}".encode()).hexdigest()[:16]
    writer.finalize(dataset_hash=ds_hash)

    validate_bundle(output_dir)
    logger.info("convexity bundle validated name=%s path=%s", bundle_name, output_dir)

    return output_dir
