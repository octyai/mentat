# Risk-of-ruin simulator: analytic binary model, block bootstrap, sizing bands, bundle builder.

from __future__ import annotations

import hashlib
import json
import logging
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Analytic binary ruin probability
# ---------------------------------------------------------------------------


def compute_binary_ruin_probability(
    win_rate: float,
    payoff_ratio: float,
    fraction: float,
    n_trades: int = 1000,
) -> float:
    """Analytic P(ruin) for a binary win/loss model using gambler's ruin formula.

    Uses the classical result: if edge < 0, P(ruin) = 1; if edge > 0 and fraction > 0,
    P(ruin) ≈ ((1 - edge) / (1 + edge))^(1/fraction) where edge = win_rate * payoff_ratio - (1 - win_rate).

    Args:
        win_rate: Probability of winning each trade [0, 1].
        payoff_ratio: Average win / average loss (> 0).
        fraction: Position fraction of equity risked per trade (0, 1].
        n_trades: Number of trades (used for finite-horizon approximation).

    Returns:
        Probability of ruin in [0, 1].
    """
    if fraction <= 0 or fraction > 1:
        return 0.0 if fraction <= 0 else 1.0
    if win_rate <= 0:
        return 1.0
    if win_rate >= 1:
        return 0.0

    # Expected edge per trade
    avg_win = payoff_ratio * fraction
    avg_loss = fraction
    edge = win_rate * avg_win - (1 - win_rate) * avg_loss

    if edge <= 0:
        return 1.0  # Negative or zero edge → ruin certain

    # Classical gambler's ruin: P(ruin) = (q/p)^(units)
    # where p = prob of +1 unit, q = 1-p, units = 1/fraction
    p = win_rate
    q = 1 - win_rate
    if abs(p - q) < 1e-12:
        # Fair game → ruin certain in limit
        return 1.0

    ratio = (q / p) * (1.0 / payoff_ratio)
    if ratio >= 1.0:
        return 1.0

    units = 1.0 / fraction
    p_ruin = ratio ** units

    return max(0.0, min(1.0, p_ruin))


# ---------------------------------------------------------------------------
# Block bootstrap ruin simulator
# ---------------------------------------------------------------------------


@dataclass
class RuinCurvePoint:
    """Single point on a P(ruin) vs fraction curve."""
    fraction: float
    p_ruin: float
    mean_drawdown: float
    p95_drawdown: float


def simulate_ruin_curve(
    trade_pnls: list[float],
    fractions: list[float] | None = None,
    starting_equity: float = 100_000.0,
    n_runs: int = 1000,
    block_length: int = 5,
    ruin_threshold: float = 0.5,
    seed: int | None = None,
) -> list[RuinCurvePoint]:
    """Block bootstrap simulator: compute P(ruin) at each position fraction.

    For each fraction, scales trade PnLs proportionally, then runs block bootstrap
    Monte Carlo to estimate the probability that equity drops below ruin_threshold
    of starting equity.

    Args:
        trade_pnls: List of per-trade PnL values from a backtest.
        fractions: Position fractions to sweep (default: 0.01 to 0.5 in steps).
        starting_equity: Starting equity for simulation.
        n_runs: Number of bootstrap runs per fraction.
        block_length: Block length for block bootstrap (contiguous trade chunks).
        ruin_threshold: Fraction of equity below which we declare ruin (default: 0.5 = 50% drawdown).
        seed: Random seed for reproducibility.

    Returns:
        List of RuinCurvePoint sorted by fraction.
    """
    if not trade_pnls:
        return []

    if fractions is None:
        fractions = [round(0.01 * i, 2) for i in range(1, 51)]  # 0.01 to 0.50

    if seed is not None:
        rng = random.Random(seed)
    else:
        rng = random.Random()

    n_trades = len(trade_pnls)
    pnls = np.array(trade_pnls, dtype=np.float64)

    # Normalize PnLs to per-unit basis (divide by starting equity)
    # Then scale by fraction when simulating
    pnl_per_unit = pnls / starting_equity

    # Pre-compute blocks
    n_blocks = max(1, n_trades - block_length + 1)

    results: list[RuinCurvePoint] = []
    ruin_level = starting_equity * ruin_threshold

    for frac in sorted(fractions):
        scaled_pnls = pnl_per_unit * frac / (pnls.mean() / starting_equity if abs(pnls.mean()) > 1e-12 else 1.0)
        # Simpler: just scale trade pnls by fraction ratio
        # If original trades used fraction f_orig, new fraction f_new scales PnLs by f_new/f_orig
        # Since we don't know f_orig, we scale by fraction directly
        scaled = pnls * frac

        ruin_count = 0
        max_drawdowns: list[float] = []

        for _ in range(n_runs):
            # Block bootstrap: sample blocks of consecutive trades
            equity = starting_equity
            peak = equity
            max_dd = 0.0
            ruined = False

            n_sampled = 0
            while n_sampled < n_trades:
                # Pick a random block start
                block_start = rng.randint(0, n_blocks - 1)
                block_end = min(block_start + block_length, n_trades)

                for j in range(block_start, block_end):
                    equity += scaled[j]
                    if equity > peak:
                        peak = equity
                    dd = (peak - equity) / peak if peak > 0 else 0.0
                    if dd > max_dd:
                        max_dd = dd
                    if equity < ruin_level:
                        ruined = True
                        break
                    n_sampled += 1
                    if n_sampled >= n_trades:
                        break

                if ruined:
                    break

            if ruined:
                ruin_count += 1
            max_drawdowns.append(max_dd)

        p_ruin = ruin_count / n_runs
        dd_arr = np.array(max_drawdowns)
        results.append(RuinCurvePoint(
            fraction=frac,
            p_ruin=round(p_ruin, 4),
            mean_drawdown=round(float(dd_arr.mean()), 4),
            p95_drawdown=round(float(np.percentile(dd_arr, 95)), 4),
        ))

    return results


# ---------------------------------------------------------------------------
# Sizing bands
# ---------------------------------------------------------------------------


@dataclass
class SizingBands:
    """Recommended position fractions for different risk tolerance levels."""
    conservative: float  # P(ruin) <= 1%
    moderate: float      # P(ruin) <= 5%
    aggressive: float    # P(ruin) <= 10%


def compute_sizing_bands(
    ruin_curve: list[RuinCurvePoint],
    thresholds: dict[str, float] | None = None,
) -> SizingBands:
    """Find fraction values corresponding to target P(ruin) thresholds.

    For each threshold, finds the largest fraction where P(ruin) <= threshold.

    Args:
        ruin_curve: Sorted list of RuinCurvePoint.
        thresholds: Dict mapping band name to max P(ruin). Default: conservative=0.01, moderate=0.05, aggressive=0.10.

    Returns:
        SizingBands with recommended fractions.
    """
    thresholds = thresholds or {"conservative": 0.01, "moderate": 0.05, "aggressive": 0.10}

    def find_max_fraction(max_p_ruin: float) -> float:
        best = 0.0
        for pt in ruin_curve:
            if pt.p_ruin <= max_p_ruin:
                best = max(best, pt.fraction)
        return best

    return SizingBands(
        conservative=find_max_fraction(thresholds.get("conservative", 0.01)),
        moderate=find_max_fraction(thresholds.get("moderate", 0.05)),
        aggressive=find_max_fraction(thresholds.get("aggressive", 0.10)),
    )


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------


def generate_ruin_report(
    ruin_curve: list[RuinCurvePoint],
    sizing: SizingBands,
    scenarios: list[dict[str, Any]] | None = None,
    trade_stats: dict[str, Any] | None = None,
) -> str:
    """Generate a markdown report for a ruin bundle."""
    lines: list[str] = []
    lines.append("# Risk-of-Ruin Report\n")

    # Trade statistics
    if trade_stats:
        lines.append("## Trade Statistics\n")
        for k, v in trade_stats.items():
            lines.append(f"- {k}: {v}")
        lines.append("")

    # Sizing bands
    lines.append("## Sizing Bands\n")
    lines.append("| Risk Level | Max Fraction | Target P(ruin) |")
    lines.append("|------------|-------------|----------------|")
    lines.append(f"| Conservative | {sizing.conservative:.4f} | ≤ 1% |")
    lines.append(f"| Moderate | {sizing.moderate:.4f} | ≤ 5% |")
    lines.append(f"| Aggressive | {sizing.aggressive:.4f} | ≤ 10% |")
    lines.append("")

    # Ruin curve (sampled)
    lines.append("## Ruin Curve (P(ruin) vs Fraction)\n")
    lines.append("| Fraction | P(ruin) | Mean DD | P95 DD |")
    lines.append("|----------|---------|---------|--------|")
    # Show every 5th point to keep report manageable
    step = max(1, len(ruin_curve) // 10)
    for i in range(0, len(ruin_curve), step):
        pt = ruin_curve[i]
        lines.append(f"| {pt.fraction:.2f} | {pt.p_ruin:.4f} | {pt.mean_drawdown:.4f} | {pt.p95_drawdown:.4f} |")
    lines.append("")

    # Scenarios
    if scenarios:
        lines.append("## Scenario Comparison\n")
        lines.append("| Scenario | Params | P(ruin) @ Moderate | Sizing |")
        lines.append("|----------|--------|--------------------|--------|")
        for s in scenarios:
            lines.append(
                f"| {s.get('name', 'unnamed')} | {s.get('params', {})} "
                f"| {s.get('p_ruin_moderate', 'n/a')} | {s.get('sizing_moderate', 'n/a')} |"
            )
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Bundle builder
# ---------------------------------------------------------------------------


def build_ruin_bundle(
    trade_pnls: list[float],
    output_dir: str | Path,
    *,
    starting_equity: float = 100_000.0,
    n_runs: int = 1000,
    block_length: int = 5,
    ruin_threshold: float = 0.5,
    fractions: list[float] | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    name: str | None = None,
    artifacts_index_path: Path | None = None,
    seed: int = 42,
) -> Path:
    """Run ruin simulation and write a validated ruin bundle.

    Args:
        trade_pnls: List of per-trade PnL values.
        output_dir: Bundle output directory.
        starting_equity: Starting equity.
        n_runs: Bootstrap runs per fraction.
        block_length: Block bootstrap block length.
        ruin_threshold: Equity fraction below which = ruin (default 0.5 = 50% loss).
        fractions: Position fractions to sweep.
        scenarios: Optional list of scenario dicts with keys: name, trade_pnls (or slippage_ticks modifications).
        name: Bundle name.
        artifacts_index_path: Path to artifacts index.
        seed: Random seed.

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter

    output_dir = Path(output_dir)

    # Compute trade stats
    pnls = np.array(trade_pnls, dtype=np.float64)
    wins = pnls[pnls > 0]
    losses = pnls[pnls < 0]
    win_rate = float(len(wins) / len(pnls)) if len(pnls) > 0 else 0.0
    avg_win = float(wins.mean()) if len(wins) > 0 else 0.0
    avg_loss = float(abs(losses.mean())) if len(losses) > 0 else 0.0
    payoff_ratio = avg_win / avg_loss if avg_loss > 0 else 0.0

    trade_stats = {
        "n_trades": len(trade_pnls),
        "win_rate": round(win_rate, 4),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "payoff_ratio": round(payoff_ratio, 4),
        "net_pnl": round(float(pnls.sum()), 2),
    }

    # Baseline ruin curve
    logger.info("computing ruin curve n_runs=%d block_length=%d", n_runs, block_length)
    ruin_curve = simulate_ruin_curve(
        trade_pnls, fractions=fractions,
        starting_equity=starting_equity, n_runs=n_runs,
        block_length=block_length, ruin_threshold=ruin_threshold,
        seed=seed,
    )

    sizing = compute_sizing_bands(ruin_curve)

    # Scenarios
    scenario_results: list[dict[str, Any]] = []
    if scenarios:
        for sc in scenarios:
            sc_pnls = sc.get("trade_pnls", trade_pnls)
            sc_name = sc.get("name", "unnamed")
            sc_curve = simulate_ruin_curve(
                sc_pnls, fractions=fractions,
                starting_equity=starting_equity, n_runs=n_runs,
                block_length=block_length, ruin_threshold=ruin_threshold,
                seed=seed,
            )
            sc_sizing = compute_sizing_bands(sc_curve)
            # Find P(ruin) at the moderate sizing fraction
            p_ruin_moderate = 0.0
            for pt in sc_curve:
                if abs(pt.fraction - sc_sizing.moderate) < 0.005:
                    p_ruin_moderate = pt.p_ruin
                    break
            scenario_results.append({
                "name": sc_name,
                "params": {k: v for k, v in sc.items() if k not in ("trade_pnls", "name")},
                "ruin_curve": [{"fraction": p.fraction, "p_ruin": p.p_ruin, "mean_drawdown": p.mean_drawdown, "p95_drawdown": p.p95_drawdown} for p in sc_curve],
                "sizing": {"conservative": sc_sizing.conservative, "moderate": sc_sizing.moderate, "aggressive": sc_sizing.aggressive},
                "p_ruin_moderate": p_ruin_moderate,
                "sizing_moderate": sc_sizing.moderate,
            })

    # Write bundle
    bundle_name = name or "ruin_analysis"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.RUIN,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    # ruin_curve.json
    ruin_curve_data = {
        "trade_stats": trade_stats,
        "ruin_threshold": ruin_threshold,
        "n_runs": n_runs,
        "block_length": block_length,
        "seed": seed,
        "curve": [
            {"fraction": p.fraction, "p_ruin": p.p_ruin, "mean_drawdown": p.mean_drawdown, "p95_drawdown": p.p95_drawdown}
            for p in ruin_curve
        ],
        "sizing_bands": {
            "conservative": sizing.conservative,
            "moderate": sizing.moderate,
            "aggressive": sizing.aggressive,
        },
    }
    writer.add_json("ruin_curve.json", ruin_curve_data)

    # scenario_bundle.json
    scenario_data = {
        "baseline": {
            "trade_stats": trade_stats,
            "sizing": {"conservative": sizing.conservative, "moderate": sizing.moderate, "aggressive": sizing.aggressive},
        },
        "scenarios": scenario_results,
    }
    writer.add_json("scenario_bundle.json", scenario_data)

    # Report
    report = generate_ruin_report(ruin_curve, sizing, scenario_results, trade_stats)
    writer.write_report(report)

    ds_hash = hashlib.sha256(f"{len(trade_pnls)}:{sum(trade_pnls):.6f}".encode()).hexdigest()[:16]
    bundle = writer.finalize(dataset_hash=ds_hash, seed=seed)

    # Validate
    validate_bundle(output_dir)
    logger.info("ruin bundle validated name=%s path=%s", bundle_name, output_dir)

    return output_dir
