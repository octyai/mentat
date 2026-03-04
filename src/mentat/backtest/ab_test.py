# Model A/B testing: compare champion vs challenger on historical data.

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from mentat.backtest.ab_stats import StatTestResult, compute_stat_test, cohens_d
from mentat.backtest.runner import BacktestConfig, BacktestResult, run_backtest

logger = logging.getLogger(__name__)


@dataclass
class ABTestConfig:
    """Configuration for an A/B test between two models."""
    champion_id: str
    challenger_id: str
    stat_method: str = "paired_ttest"  # "paired_ttest" or "bootstrap_ci"
    alpha: float = 0.05
    promotion_policy: str = "all"  # "all" or "any"
    metrics: list[str] = field(default_factory=lambda: ["net_pnl", "sharpe_ratio", "max_drawdown"])
    backtest_config: BacktestConfig | None = None
    n_bootstrap: int = 10000
    bootstrap_seed: int = 42

    def to_dict(self) -> dict[str, Any]:
        return {
            "champion_id": self.champion_id,
            "challenger_id": self.challenger_id,
            "stat_method": self.stat_method,
            "alpha": self.alpha,
            "promotion_policy": self.promotion_policy,
            "metrics": self.metrics,
            "n_bootstrap": self.n_bootstrap,
            "bootstrap_seed": self.bootstrap_seed,
        }


@dataclass
class ModelMetrics:
    """Aggregate metrics for a model in an A/B test."""
    model_id: str
    backtest_result: BacktestResult
    trade_pnls: list[float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "net_pnl": self.backtest_result.net_pnl,
            "sharpe_ratio": self.backtest_result.sharpe_ratio,
            "sortino_ratio": self.backtest_result.sortino_ratio,
            "max_drawdown": self.backtest_result.max_drawdown,
            "win_rate": self.backtest_result.win_rate,
            "num_trades": self.backtest_result.num_trades,
            "n_trade_pnls": len(self.trade_pnls),
        }


@dataclass
class ABTestResult:
    """Complete result of an A/B test."""
    test_id: str
    config: ABTestConfig
    champion_metrics: ModelMetrics
    challenger_metrics: ModelMetrics
    stat_results: dict[str, StatTestResult]  # metric_name -> StatTestResult
    metric_deltas: dict[str, float]  # metric_name -> challenger - champion
    recommendation: str  # "promote_challenger" | "keep_champion" | "inconclusive"
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "config": self.config.to_dict(),
            "champion": self.champion_metrics.to_dict(),
            "challenger": self.challenger_metrics.to_dict(),
            "stat_results": {k: v.to_dict() for k, v in self.stat_results.items()},
            "metric_deltas": {k: round(v, 6) for k, v in self.metric_deltas.items()},
            "recommendation": self.recommendation,
            "summary": self.summary,
        }


def _extract_metric(result: BacktestResult, metric: str) -> float:
    """Extract a scalar metric from BacktestResult."""
    return float(getattr(result, metric, 0.0))


def _compute_metric_delta(champion_val: float, challenger_val: float, metric: str) -> float:
    """Compute delta: challenger - champion. For max_drawdown, lower is better so invert."""
    delta = challenger_val - champion_val
    if metric == "max_drawdown":
        delta = -delta  # positive delta = challenger has lower drawdown = better
    return delta


def run_ab_test(
    df: pd.DataFrame,
    champion_model: Any,
    challenger_model: Any,
    config: ABTestConfig,
    *,
    test_id: str = "",
    champion_predict_fn: Any = None,
    challenger_predict_fn: Any = None,
    scaler: Any = None,
    feature_indices: list[int] | None = None,
    precomputed_X: np.ndarray | None = None,
) -> ABTestResult:
    """Run an A/B test comparing champion vs challenger on the same data.

    Both models run on identical data. Per-trade PnL arrays are used for
    statistical testing. Scalar metrics (sharpe, sortino) are reported
    as delta only — honest about single-point significance.

    Args:
        df: Snapshot DataFrame for backtesting.
        champion_model: Champion model (sklearn-like).
        challenger_model: Challenger model (sklearn-like).
        config: ABTestConfig with stat method, alpha, promotion policy.
        test_id: Unique ID for this test run.
        champion_predict_fn: Optional custom predict function for champion.
        challenger_predict_fn: Optional custom predict function for challenger.
        scaler: Optional scaler (shared by both models).
        feature_indices: Optional feature indices (shared).
        precomputed_X: Optional precomputed feature matrix (shared).

    Returns:
        ABTestResult with statistical comparison and recommendation.
    """
    from uuid import uuid4
    if not test_id:
        test_id = str(uuid4())

    bt_config = config.backtest_config or BacktestConfig()

    # Run champion backtest
    logger.info("A/B test %s: running champion=%s", test_id, config.champion_id)
    champ_result = run_backtest(
        df, champion_model,
        config=bt_config,
        predict_fn=champion_predict_fn,
        scaler=scaler,
        feature_indices=feature_indices,
        precomputed_X=precomputed_X,
        return_equity_curve=True,
    )

    # Run challenger backtest
    logger.info("A/B test %s: running challenger=%s", test_id, config.challenger_id)
    chall_result = run_backtest(
        df, challenger_model,
        config=bt_config,
        predict_fn=challenger_predict_fn,
        scaler=scaler,
        feature_indices=feature_indices,
        precomputed_X=precomputed_X,
        return_equity_curve=True,
    )

    champ_pnls = champ_result.trade_pnls or []
    chall_pnls = chall_result.trade_pnls or []

    champion_metrics = ModelMetrics(
        model_id=config.champion_id,
        backtest_result=champ_result,
        trade_pnls=champ_pnls,
    )
    challenger_metrics = ModelMetrics(
        model_id=config.challenger_id,
        backtest_result=chall_result,
        trade_pnls=chall_pnls,
    )

    # Statistical tests on per-trade PnL
    stat_results: dict[str, StatTestResult] = {}
    metric_deltas: dict[str, float] = {}

    # Per-trade stat test on net_pnl (the main paired test)
    if "net_pnl" in config.metrics:
        if len(champ_pnls) >= 2 and len(chall_pnls) >= 2:
            kwargs: dict[str, Any] = {}
            if config.stat_method == "bootstrap_ci":
                kwargs = {"n_bootstrap": config.n_bootstrap, "seed": config.bootstrap_seed}
            stat_results["net_pnl"] = compute_stat_test(
                chall_pnls, champ_pnls,  # challenger - champion: positive = challenger better
                method=config.stat_method,
                alpha=config.alpha,
                **kwargs,
            )
        # Always compute the delta even if insufficient trades for stat test
        metric_deltas["net_pnl"] = chall_result.net_pnl - champ_result.net_pnl

    # Scalar metric deltas (no per-trade stat test possible)
    for metric in config.metrics:
        if metric == "net_pnl":
            continue  # already handled above
        champ_val = _extract_metric(champ_result, metric)
        chall_val = _extract_metric(chall_result, metric)
        metric_deltas[metric] = _compute_metric_delta(champ_val, chall_val, metric)

    # Determine recommendation
    recommendation = _determine_recommendation(config, stat_results, metric_deltas)

    # Build summary
    summary_lines = [f"A/B Test: {config.champion_id} vs {config.challenger_id}"]
    for m, d in metric_deltas.items():
        summary_lines.append(f"  {m}: delta={d:+.4f}")
    if "net_pnl" in stat_results:
        sr = stat_results["net_pnl"]
        summary_lines.append(f"  stat test ({sr.test_name}): p={sr.p_value:.4f} sig={sr.significant}")
    summary_lines.append(f"  recommendation: {recommendation}")

    result = ABTestResult(
        test_id=test_id,
        config=config,
        champion_metrics=champion_metrics,
        challenger_metrics=challenger_metrics,
        stat_results=stat_results,
        metric_deltas=metric_deltas,
        recommendation=recommendation,
        summary="\n".join(summary_lines),
    )

    logger.info("A/B test %s done: recommendation=%s", test_id, recommendation)
    return result


def _determine_recommendation(
    config: ABTestConfig,
    stat_results: dict[str, StatTestResult],
    metric_deltas: dict[str, float],
) -> str:
    """Determine promotion recommendation based on policy."""
    # If we have a stat test result for net_pnl, use it
    net_pnl_sig = stat_results.get("net_pnl")
    if net_pnl_sig and not net_pnl_sig.significant:
        return "inconclusive"

    # Check metric deltas (positive = challenger better)
    challenger_wins = [m for m, d in metric_deltas.items() if d > 0]
    challenger_losses = [m for m, d in metric_deltas.items() if d < 0]

    if config.promotion_policy == "all":
        if len(challenger_wins) == len(metric_deltas) and len(metric_deltas) > 0:
            return "promote_challenger"
        elif len(challenger_losses) == len(metric_deltas) and len(metric_deltas) > 0:
            return "keep_champion"
        else:
            return "inconclusive"
    else:  # "any"
        if len(challenger_wins) > 0 and net_pnl_sig and net_pnl_sig.significant:
            return "promote_challenger"
        elif len(challenger_wins) == 0:
            return "keep_champion"
        else:
            return "inconclusive"
