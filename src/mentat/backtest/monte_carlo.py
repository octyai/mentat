# Monte Carlo bootstrap for backtest result. Wire-ready for Crank Control (num_runs, percentiles, 95% CI).

from __future__ import annotations

import logging
import random
from dataclasses import dataclass

from mentat.backtest.runner import BacktestResult, _compute_sharpe

logger = logging.getLogger(__name__)


@dataclass
class MonteCarloResult:
    """Monte Carlo bootstrap summary for Backtest Lab UI.

    When Mentat includes this on the backtest response, Crank Control can render
    MonteCarloSection without type changes (num_runs, pnl_percentiles, sharpe_percentiles,
    confidence_interval_95).
    """

    num_runs: int
    """Number of bootstrap runs performed."""

    pnl_percentiles: dict[str, float]
    """Net PnL percentiles: p5, p50, p95 (keys as strings)."""

    sharpe_percentiles: dict[str, float]
    """Sharpe ratio percentiles: p5, p50, p95 (keys as strings)."""

    confidence_interval_95: list[float]
    """95% CI for net PnL [lower, upper] (2.5th and 97.5th percentiles)."""


def run_monte_carlo(
    result: BacktestResult,
    num_runs: int,
    starting_equity: float,
    *,
    seed: int | None = None,
) -> MonteCarloResult:
    """Run bootstrap Monte Carlo on a backtest result; return percentiles and 95% CI.

    Resamples trade_pnls with replacement to build synthetic equity curves, then
    computes net_pnl and sharpe_ratio per run. Aggregates into p5/p50/p95 and
    95% confidence interval for net PnL. When there are no trades, percentiles
    and CI are single-point (the observed value) and num_runs is still reported.

    Args:
        result: BacktestResult from run_backtest (must have trade_pnls when num_trades > 0).
        num_runs: Number of bootstrap iterations.
        starting_equity: Starting equity used in the backtest (for equity curve construction).
        seed: Optional RNG seed for reproducibility.

    Returns:
        MonteCarloResult with num_runs, pnl_percentiles, sharpe_percentiles, confidence_interval_95.
    """
    if seed is not None:
        random.seed(seed)

    trade_pnls = result.trade_pnls or []
    n_trades = len(trade_pnls)

    if num_runs <= 0:
        return MonteCarloResult(
            num_runs=0,
            pnl_percentiles={"p5": result.net_pnl, "p50": result.net_pnl, "p95": result.net_pnl},
            sharpe_percentiles={"p5": result.sharpe_ratio, "p50": result.sharpe_ratio, "p95": result.sharpe_ratio},
            confidence_interval_95=[result.net_pnl, result.net_pnl],
        )

    if n_trades == 0:
        # No trades: every run yields same net_pnl and sharpe; report single point.
        return MonteCarloResult(
            num_runs=num_runs,
            pnl_percentiles={"p5": result.net_pnl, "p50": result.net_pnl, "p95": result.net_pnl},
            sharpe_percentiles={"p5": result.sharpe_ratio, "p50": result.sharpe_ratio, "p95": result.sharpe_ratio},
            confidence_interval_95=[result.net_pnl, result.net_pnl],
        )

    net_pnls: list[float] = []
    sharpes: list[float] = []

    for _ in range(num_runs):
        # Resample trade PnLs with replacement.
        resampled = [trade_pnls[random.randint(0, n_trades - 1)] for _ in range(n_trades)]
        # Build synthetic equity curve: start at starting_equity, add each trade PnL.
        curve = [starting_equity]
        for p in resampled:
            curve.append(curve[-1] + p)
        net_pnl = curve[-1] - starting_equity
        sharpe = _compute_sharpe(curve)
        net_pnls.append(net_pnl)
        sharpes.append(sharpe)

    def percentiles(values: list[float]) -> dict[str, float]:
        sorted_vals = sorted(values)
        n = len(sorted_vals)
        return {
            "p5": sorted_vals[int((n - 1) * 0.05)] if n else 0.0,
            "p50": sorted_vals[int((n - 1) * 0.50)] if n else 0.0,
            "p95": sorted_vals[int((n - 1) * 0.95)] if n else 0.0,
        }

    pnl_pct = percentiles(net_pnls)
    sharpe_pct = percentiles(sharpes)
    sorted_pnl = sorted(net_pnls)
    n = len(sorted_pnl)
    ci95 = [
        sorted_pnl[int((n - 1) * 0.025)] if n else result.net_pnl,
        sorted_pnl[int((n - 1) * 0.975)] if n else result.net_pnl,
    ]

    logger.info(
        "monte_carlo num_runs=%d pnl p5=%.2f p50=%.2f p95=%.2f",
        num_runs, pnl_pct["p5"], pnl_pct["p50"], pnl_pct["p95"],
    )
    return MonteCarloResult(
        num_runs=num_runs,
        pnl_percentiles=pnl_pct,
        sharpe_percentiles=sharpe_pct,
        confidence_interval_95=ci95,
    )
