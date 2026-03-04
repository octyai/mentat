# Hypothesis engine: framework for running attack vectors and collecting evidence.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class HypothesisResult:
    """Result from a single attack vector / hypothesis test."""

    name: str
    description: str
    p_value: float | None = None  # None if not a statistical test
    effect_size: float | None = None
    evidence: str = ""  # Human-readable summary
    params: dict[str, Any] = field(default_factory=dict)
    significant: bool = False
    confidence: float = 0.0  # 0.0 to 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "p_value": self.p_value,
            "effect_size": self.effect_size,
            "evidence": self.evidence,
            "params": self.params,
            "significant": self.significant,
            "confidence": round(self.confidence, 4),
        }


class AttackVector(Protocol):
    """Protocol for an attack vector that tests a strategy hypothesis."""

    @property
    def name(self) -> str: ...

    @property
    def min_events(self) -> int: ...

    def run(self, df: pd.DataFrame, **kwargs: Any) -> HypothesisResult: ...


# ──────────────────────────────────────────────────────────
# A1: Time-of-day clustering
# ──────────────────────────────────────────────────────────


class TimeOfDayClustering:
    """Detect non-uniform time-of-day distribution of trades.

    Uses chi-squared test against uniform distribution across hour buckets.
    """

    name = "tod_clustering"
    min_events = 20

    def __init__(self, n_bins: int = 8) -> None:
        self.n_bins = n_bins

    def run(self, df: pd.DataFrame, **kwargs: Any) -> HypothesisResult:
        from scipy import stats as sp_stats

        if "hour" not in df.columns:
            return HypothesisResult(
                name=self.name,
                description="Time-of-day clustering",
                evidence="Missing 'hour' column",
            )

        hours = df["hour"].values
        # Bin into n_bins equal segments
        bin_edges = np.linspace(0, 24, self.n_bins + 1)
        observed, _ = np.histogram(hours, bins=bin_edges)
        expected = np.full(self.n_bins, len(hours) / self.n_bins)

        chi2, p = sp_stats.chisquare(observed, f_exp=expected)
        effect = float(chi2 / len(hours))  # Cramér's V approximation

        # Find peak hours
        peak_bin = int(np.argmax(observed))
        peak_start = bin_edges[peak_bin]
        peak_end = bin_edges[peak_bin + 1]
        peak_pct = observed[peak_bin] / len(hours) * 100

        significant = p < 0.05
        confidence = min(1.0, 1.0 - p) if p is not None else 0.0

        return HypothesisResult(
            name=self.name,
            description="Time-of-day clustering (chi-squared vs uniform)",
            p_value=float(p),
            effect_size=round(effect, 4),
            evidence=(
                f"Peak activity: {peak_start:.0f}-{peak_end:.0f}h UTC ({peak_pct:.1f}% of trades). "
                f"Chi2={chi2:.2f}, p={p:.4f}."
            ),
            params={
                "n_bins": self.n_bins,
                "observed": observed.tolist(),
                "peak_hour_range": [peak_start, peak_end],
                "peak_pct": round(peak_pct, 2),
            },
            significant=significant,
            confidence=round(confidence, 4),
        )


# ──────────────────────────────────────────────────────────
# A2: Inter-trade interval signatures
# ──────────────────────────────────────────────────────────


class InterTradeInterval:
    """Analyze inter-trade interval distribution.

    Computes dispersion index (variance/mean) to detect bursty vs regular patterns.
    Tests against Poisson assumption using chi-squared goodness-of-fit.
    """

    name = "inter_trade_interval"
    min_events = 20

    def run(self, df: pd.DataFrame, **kwargs: Any) -> HypothesisResult:
        if "delta_t_ms" not in df.columns:
            return HypothesisResult(
                name=self.name,
                description="Inter-trade interval analysis",
                evidence="Missing 'delta_t_ms' column",
            )

        dt = df["delta_t_ms"].values[1:]  # skip first (always 0)
        dt = dt[dt > 0].astype(np.float64)

        if len(dt) < 10:
            return HypothesisResult(
                name=self.name,
                description="Inter-trade interval analysis",
                evidence=f"Too few intervals ({len(dt)})",
            )

        mean_dt = float(np.mean(dt))
        var_dt = float(np.var(dt))
        std_dt = float(np.std(dt))
        median_dt = float(np.median(dt))

        # Dispersion index: var/mean. Poisson → 1.0. >1 = bursty, <1 = regular
        dispersion = var_dt / mean_dt if mean_dt > 0 else 0.0

        # Coefficient of variation
        cv = std_dt / mean_dt if mean_dt > 0 else 0.0

        # Classify pattern
        if dispersion < 0.5:
            pattern = "regular (clock-like)"
        elif dispersion < 2.0:
            pattern = "Poisson-like (random)"
        else:
            pattern = "bursty (self-exciting)"

        # Significance: test if CV differs significantly from 1 (Poisson)
        # Use bootstrap CI for CV
        n_boot = 500
        rng = np.random.RandomState(42)
        cv_boots = []
        for _ in range(n_boot):
            sample = rng.choice(dt, size=len(dt), replace=True)
            s_mean = sample.mean()
            s_std = sample.std()
            cv_boots.append(s_std / s_mean if s_mean > 0 else 0.0)
        cv_boots = np.array(cv_boots)
        ci_lo = float(np.percentile(cv_boots, 2.5))
        ci_hi = float(np.percentile(cv_boots, 97.5))

        # Significant if CI doesn't contain 1.0 (Poisson expectation)
        significant = ci_lo > 1.0 or ci_hi < 1.0
        confidence = min(1.0, abs(cv - 1.0)) if cv > 0 else 0.0

        return HypothesisResult(
            name=self.name,
            description="Inter-trade interval signatures (dispersion analysis)",
            p_value=None,
            effect_size=round(dispersion, 4),
            evidence=(
                f"Pattern: {pattern}. Mean Δt={mean_dt:.0f}ms, median={median_dt:.0f}ms, "
                f"CV={cv:.3f}, dispersion={dispersion:.2f}. "
                f"CV 95% CI: [{ci_lo:.3f}, {ci_hi:.3f}]."
            ),
            params={
                "mean_dt_ms": round(mean_dt, 2),
                "median_dt_ms": round(median_dt, 2),
                "std_dt_ms": round(std_dt, 2),
                "dispersion_index": round(dispersion, 4),
                "cv": round(cv, 4),
                "cv_ci_95": [round(ci_lo, 4), round(ci_hi, 4)],
                "pattern": pattern,
            },
            significant=significant,
            confidence=round(confidence, 4),
        )


# ──────────────────────────────────────────────────────────
# B5: Instrument family preference
# ──────────────────────────────────────────────────────────


class InstrumentPreference:
    """Detect concentration in instrument/market selection.

    Uses Herfindahl-Hirschman Index (HHI) and entropy to measure concentration.
    """

    name = "instrument_preference"
    min_events = 10

    def run(self, df: pd.DataFrame, **kwargs: Any) -> HypothesisResult:
        if "instrument" not in df.columns and "market_id" not in df.columns:
            return HypothesisResult(
                name=self.name,
                description="Instrument preference analysis",
                evidence="Missing instrument/market_id column",
            )

        col = "instrument" if "instrument" in df.columns else "market_id"
        counts = df[col].value_counts()
        n_instruments = len(counts)
        total = counts.sum()

        if n_instruments < 2:
            return HypothesisResult(
                name=self.name,
                description="Instrument preference analysis",
                evidence=f"Only {n_instruments} instrument(s), cannot assess preference",
            )

        shares = counts.values / total

        # HHI: sum of squared shares. 1/N = perfectly uniform, 1.0 = single instrument
        hhi = float(np.sum(shares ** 2))
        hhi_uniform = 1.0 / n_instruments

        # Entropy
        entropy = -float(np.sum(shares * np.log(shares + 1e-10)))
        max_entropy = np.log(n_instruments)
        normalized_entropy = entropy / max_entropy if max_entropy > 0 else 0.0

        # Top-3 instruments
        top_k = min(3, n_instruments)
        top_instruments = counts.head(top_k)
        top_pcts = (top_instruments / total * 100).round(1)

        # Significant if HHI is more than 2x the uniform baseline
        significant = hhi > 2 * hhi_uniform
        concentration = "high" if hhi > 0.25 else ("moderate" if hhi > 0.15 else "low")
        confidence = min(1.0, max(0.0, (hhi - hhi_uniform) / (1.0 - hhi_uniform)))

        top_str = ", ".join(f"{k} ({v:.1f}%)" for k, v in top_pcts.items())

        return HypothesisResult(
            name=self.name,
            description="Instrument family preference (HHI + entropy)",
            p_value=None,
            effect_size=round(hhi, 4),
            evidence=(
                f"Concentration: {concentration} (HHI={hhi:.4f}, uniform={hhi_uniform:.4f}). "
                f"Normalized entropy={normalized_entropy:.3f}. "
                f"{n_instruments} instruments. Top: {top_str}."
            ),
            params={
                "hhi": round(hhi, 4),
                "hhi_uniform": round(hhi_uniform, 4),
                "entropy": round(entropy, 4),
                "normalized_entropy": round(normalized_entropy, 4),
                "n_instruments": n_instruments,
                "concentration": concentration,
                "top_instruments": {str(k): int(v) for k, v in top_instruments.items()},
            },
            significant=significant,
            confidence=round(confidence, 4),
        )


# ──────────────────────────────────────────────────────────
# C8-C11: Directional signal coupling
# ──────────────────────────────────────────────────────────


class DirectionalSignalCoupling:
    """Test whether trade direction correlates with spot momentum/mean-reversion signals.

    Computes:
        - Point-biserial correlation: side vs spot returns at multiple horizons
        - Win rate conditioned on momentum/reversion regime
    """

    name = "directional_signal"
    min_events = 30

    def run(self, df: pd.DataFrame, **kwargs: Any) -> HypothesisResult:
        from scipy import stats as sp_stats

        # Need side + at least one spot return column
        if "side" not in df.columns:
            return HypothesisResult(
                name=self.name,
                description="Directional signal coupling",
                evidence="Missing 'side' column",
            )

        return_cols = [c for c in df.columns if c.startswith("spot_return_")]
        if not return_cols:
            return HypothesisResult(
                name=self.name,
                description="Directional signal coupling",
                evidence="No spot_return_* columns found (provide spot data)",
            )

        # Encode side as numeric: buy=1, sell=-1
        side_num = np.where(df["side"] == "buy", 1.0, -1.0)

        # Test correlation at each horizon
        best_corr = 0.0
        best_p = 1.0
        best_horizon = ""
        correlations = {}

        for col in return_cols:
            vals = df[col].values.astype(np.float64)
            mask = ~np.isnan(vals)
            if mask.sum() < 20:
                continue

            r, p = sp_stats.pointbiserialr(side_num[mask], vals[mask])
            correlations[col] = {"r": round(float(r), 4), "p": round(float(p), 6)}
            if abs(r) > abs(best_corr):
                best_corr = float(r)
                best_p = float(p)
                best_horizon = col

        if not correlations:
            return HypothesisResult(
                name=self.name,
                description="Directional signal coupling",
                evidence="Insufficient valid spot return data",
            )

        # Win rate by momentum regime (if spot_return_5 available)
        regime_stats: dict[str, Any] = {}
        for regime_col in ["spot_return_5", "spot_return_15"]:
            if regime_col in df.columns:
                vals = df[regime_col].values
                wins = (df["realized_pnl"] > 0).values
                mask = ~np.isnan(vals)
                if mask.sum() >= 20:
                    momentum = vals[mask] > 0
                    wr_up = float(wins[mask][momentum].mean()) if momentum.sum() > 5 else None
                    wr_down = float(wins[mask][~momentum].mean()) if (~momentum).sum() > 5 else None
                    regime_stats[regime_col] = {
                        "win_rate_momentum_up": round(wr_up, 4) if wr_up is not None else None,
                        "win_rate_momentum_down": round(wr_down, 4) if wr_down is not None else None,
                    }

        # Classify coupling type
        if abs(best_corr) > 0.2:
            if best_corr > 0:
                coupling = "momentum-following (buys on up moves)"
            else:
                coupling = "mean-reversion (buys on down moves)"
        else:
            coupling = "no clear directional signal"

        significant = best_p < 0.05 and abs(best_corr) > 0.1
        confidence = min(1.0, abs(best_corr) * 2) if significant else abs(best_corr)

        return HypothesisResult(
            name=self.name,
            description="Directional signal coupling (point-biserial correlation)",
            p_value=round(best_p, 6),
            effect_size=round(best_corr, 4),
            evidence=(
                f"Coupling: {coupling}. "
                f"Best horizon: {best_horizon} (r={best_corr:.4f}, p={best_p:.6f})."
            ),
            params={
                "correlations": correlations,
                "best_horizon": best_horizon,
                "best_r": round(best_corr, 4),
                "coupling_type": coupling,
                "regime_win_rates": regime_stats,
            },
            significant=significant,
            confidence=round(confidence, 4),
        )


# ──────────────────────────────────────────────────────────
# Hypothesis suite orchestrator
# ──────────────────────────────────────────────────────────

# Default attack vector instances
DEFAULT_VECTORS: list[AttackVector] = [
    TimeOfDayClustering(),
    InterTradeInterval(),
    InstrumentPreference(),
    DirectionalSignalCoupling(),
]


def run_hypothesis_suite(
    df: pd.DataFrame,
    vectors: list[AttackVector] | None = None,
    alpha: float = 0.05,
    **kwargs: Any,
) -> list[HypothesisResult]:
    """Run all attack vectors against trade data and collect results.

    Args:
        df: Enriched trade DataFrame (with time/market/spot features).
        vectors: Attack vectors to run (default: DEFAULT_VECTORS).
        alpha: Significance threshold for Bonferroni correction.
        **kwargs: Passed through to each vector's run() method.

    Returns:
        List of HypothesisResult, sorted by confidence descending.
    """
    if vectors is None:
        vectors = DEFAULT_VECTORS

    n_tests = len(vectors)
    corrected_alpha = alpha / n_tests  # Bonferroni

    results: list[HypothesisResult] = []
    for vec in vectors:
        if len(df) < vec.min_events:
            results.append(HypothesisResult(
                name=vec.name,
                description=f"Skipped: need {vec.min_events} events, have {len(df)}",
            ))
            continue

        try:
            result = vec.run(df, **kwargs)
            # Apply Bonferroni correction
            if result.p_value is not None:
                result.significant = result.p_value < corrected_alpha
            results.append(result)
        except Exception as e:
            logger.warning("attack vector %s failed: %s", vec.name, e)
            results.append(HypothesisResult(
                name=vec.name,
                description=f"Error: {e}",
            ))

    # Sort by confidence descending
    results.sort(key=lambda r: r.confidence, reverse=True)

    n_sig = sum(1 for r in results if r.significant)
    logger.info(
        "hypothesis suite: %d vectors, %d significant (alpha=%.4f, corrected=%.4f)",
        len(results), n_sig, alpha, corrected_alpha,
    )
    return results
