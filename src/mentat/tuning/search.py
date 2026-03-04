# Grid and random hyperparameter search over pipeline config. Saves best config and model.

from __future__ import annotations

import itertools
import json
import logging
import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from mentat.pipeline.run import PipelineConfig, PipelineResult, run_pipeline

logger = logging.getLogger(__name__)


# Param names that can be tuned; type for parsing from CLI/TOML.
TUNEABLE_PARAMS: dict[str, type] = {
    "C": float,
    "alpha": float,
    "forward_n_steps": int,
    "buy_threshold": float,
    "sell_threshold": float,
    "latency_snapshots": int,
    "train_ratio": float,
    "val_ratio": float,
    "test_ratio": float,
    "max_iter": int,
}


@dataclass
class TuneResult:
    """Result of a single tuning trial (one pipeline run with a param combination)."""

    trial_id: int
    params: dict[str, Any]
    sharpe_ratio: float
    net_pnl: float
    num_trades: int
    max_drawdown: float
    output_dir: Path
    success: bool
    error: str | None = None  # If success is False.


def _apply_param(config: PipelineConfig, param: str, value: Any) -> PipelineConfig:
    """Return a new config with one param overridden. Value is already the correct type."""
    if param not in TUNEABLE_PARAMS:
        raise ValueError(f"Unknown tuneable param {param!r}; allowed: {list(TUNEABLE_PARAMS)}")
    return replace(config, **{param: value})


def _apply_params(config: PipelineConfig, params: dict[str, Any]) -> PipelineConfig:
    """Return a new config with all params overridden."""
    out = config
    for k, v in params.items():
        out = replace(out, **{k: v})
    return out


def _product_grid(search_space: dict[str, list[Any]]) -> list[dict[str, Any]]:
    """Cartesian product of search space; each item is a dict param -> value."""
    keys = list(search_space.keys())
    value_lists = [search_space[k] for k in keys]
    combos = []
    for values in itertools.product(*value_lists):
        combos.append(dict(zip(keys, values)))
    return combos


def run_grid_search(
    base_config: PipelineConfig,
    search_space: dict[str, list[Any]],
    *,
    metric: str = "sharpe_ratio",
    keep_trials: bool = True,
) -> tuple[PipelineConfig, PipelineResult, list[TuneResult]]:
    """Run pipeline for each combination in the grid; return best config, best result, and all trials.

    Each trial writes artifacts to base_config.output_dir / "trial_{id}". The best trial's
    artifacts are then copied to base_config.output_dir (so the final model is at the base path).
    A report is written to base_config.output_dir / "tune_report.json".

    Args:
        base_config: Base pipeline config; data_path, model_type, etc. Must have output_dir set.
        search_space: Dict of param name -> list of values (e.g. {"C": [0.1, 1.0, 10.0]}).
            Param names must be in TUNEABLE_PARAMS.
        metric: Metric to maximize; one of "sharpe_ratio", "net_pnl", "-max_drawdown" (negate so higher is better).
        keep_trials: If True, keep trial_0, trial_1, ... dirs; else remove them after copying best.

    Returns:
        (best_config, best_pipeline_result, list of TuneResult for all trials).

    Raises:
        ValueError: If no trials succeed or search_space is empty.
    """
    combos = _product_grid(search_space)
    if not combos:
        raise ValueError("search_space has no combinations")
    logger.info("grid_search space=%s combos=%d metric=%s", list(search_space.keys()), len(combos), metric)
    base_out = Path(base_config.output_dir)
    base_out.mkdir(parents=True, exist_ok=True)
    results: list[TuneResult] = []
    best_result: PipelineResult | None = None
    best_config: PipelineConfig | None = None
    best_metric_value: float = -float("inf")

    def metric_value(pr: PipelineResult) -> float:
        if metric == "sharpe_ratio":
            return pr.backtest_result.sharpe_ratio
        if metric == "net_pnl":
            return pr.backtest_result.net_pnl
        if metric == "-max_drawdown":
            return -pr.backtest_result.max_drawdown
        raise ValueError(f"Unknown metric {metric!r}; use sharpe_ratio, net_pnl, or -max_drawdown")

    for i, params in enumerate(combos):
        trial_dir = base_out / f"trial_{i}"
        trial_dir.mkdir(parents=True, exist_ok=True)
        config = _apply_params(base_config, {**params, "output_dir": trial_dir})
        try:
            pipeline_result = run_pipeline(config)
            value = metric_value(pipeline_result)
            logger.info("trial %d/%d params=%s sharpe=%.4f", i, len(combos), params, pipeline_result.backtest_result.sharpe_ratio)
            results.append(
                TuneResult(
                    trial_id=i,
                    params=params,
                    sharpe_ratio=pipeline_result.backtest_result.sharpe_ratio,
                    net_pnl=pipeline_result.backtest_result.net_pnl,
                    num_trades=pipeline_result.backtest_result.num_trades,
                    max_drawdown=pipeline_result.backtest_result.max_drawdown,
                    output_dir=trial_dir,
                    success=True,
                )
            )
            if value > best_metric_value:
                best_metric_value = value
                best_result = pipeline_result
                best_config = config
        except (ValueError, FileNotFoundError, NotADirectoryError) as e:
            logger.warning("trial %d/%d failed: %s", i, len(combos), e)
            results.append(
                TuneResult(
                    trial_id=i,
                    params=params,
                    sharpe_ratio=0.0,
                    net_pnl=0.0,
                    num_trades=0,
                    max_drawdown=0.0,
                    output_dir=trial_dir,
                    success=False,
                    error=str(e),
                )
            )

    if best_result is None or best_config is None:
        raise ValueError("No trial succeeded; check data and search space.")

    succeeded = sum(1 for r in results if r.success)
    logger.info("grid_search done succeeded=%d/%d best_metric=%.4f", succeeded, len(combos), best_metric_value)
    # Copy best trial artifacts to base output_dir (so model.onnx etc. are at base path).
    best_trial_dir = Path(best_config.output_dir)
    model_name = base_config.model_name
    for name in [f"{model_name}.onnx", f"{model_name}_feature_config.json", f"{model_name}_short_doc.md"]:
        src = best_trial_dir / name
        if src.is_file():
            shutil.copy2(src, base_out / name)

    # Write tune report (serializable).
    report = [
        {
            "trial_id": r.trial_id,
            "params": r.params,
            "sharpe_ratio": r.sharpe_ratio,
            "net_pnl": r.net_pnl,
            "num_trades": r.num_trades,
            "max_drawdown": r.max_drawdown,
            "success": r.success,
            "error": r.error,
        }
        for r in results
    ]
    with open(base_out / "tune_report.json", "w") as f:
        json.dump(report, f, indent=2)

    if not keep_trials:
        for r in results:
            if r.output_dir.is_dir() and r.output_dir != base_out:
                shutil.rmtree(r.output_dir, ignore_errors=True)

    # best_result has paths pointing to trial dir; caller gets best_config with base output_dir.
    final_best_config = replace(best_config, output_dir=base_out)
    return final_best_config, best_result, results


def run_random_search(
    base_config: PipelineConfig,
    search_space: dict[str, list[Any]],
    n_trials: int,
    *,
    metric: str = "sharpe_ratio",
    random_state: int = 42,
    keep_trials: bool = True,
) -> tuple[PipelineConfig, PipelineResult, list[TuneResult]]:
    """Sample n_trials random combinations from the grid; same semantics as run_grid_search."""
    import random
    combos = _product_grid(search_space)
    if len(combos) <= n_trials:
        # Fewer combos than trials: use all (no sampling).
        sampled = combos
    else:
        rng = random.Random(random_state)
        sampled = rng.sample(combos, n_trials)
    # Build a "single-choice" grid so run_grid_search runs exactly these.
    # We pass trials as trial_0, trial_1, ... by using a dummy grid that we iterate in order.
    single_space = {f"_trial_{i}": [s] for i, s in enumerate(sampled)}
    # That would create param _trial_0, _trial_1 which aren't in PipelineConfig. Instead:
    # Run each sampled combo manually, same as grid but with sampled list.
    base_out = Path(base_config.output_dir)
    base_out.mkdir(parents=True, exist_ok=True)
    results: list[TuneResult] = []
    best_result: PipelineResult | None = None
    best_config: PipelineConfig | None = None
    best_metric_value: float = -float("inf")

    def metric_value(pr: PipelineResult) -> float:
        if metric == "sharpe_ratio":
            return pr.backtest_result.sharpe_ratio
        if metric == "net_pnl":
            return pr.backtest_result.net_pnl
        if metric == "-max_drawdown":
            return -pr.backtest_result.max_drawdown
        raise ValueError(f"Unknown metric {metric!r}")

    for i, params in enumerate(sampled):
        trial_dir = base_out / f"trial_{i}"
        trial_dir.mkdir(parents=True, exist_ok=True)
        config = _apply_params(base_config, {**params, "output_dir": trial_dir})
        try:
            pipeline_result = run_pipeline(config)
            value = metric_value(pipeline_result)
            results.append(
                TuneResult(
                    trial_id=i,
                    params=params,
                    sharpe_ratio=pipeline_result.backtest_result.sharpe_ratio,
                    net_pnl=pipeline_result.backtest_result.net_pnl,
                    num_trades=pipeline_result.backtest_result.num_trades,
                    max_drawdown=pipeline_result.backtest_result.max_drawdown,
                    output_dir=trial_dir,
                    success=True,
                )
            )
            if value > best_metric_value:
                best_metric_value = value
                best_result = pipeline_result
                best_config = config
        except (ValueError, FileNotFoundError, NotADirectoryError) as e:
            results.append(
                TuneResult(
                    trial_id=i,
                    params=params,
                    sharpe_ratio=0.0,
                    net_pnl=0.0,
                    num_trades=0,
                    max_drawdown=0.0,
                    output_dir=trial_dir,
                    success=False,
                    error=str(e),
                )
            )

    if best_result is None or best_config is None:
        raise ValueError("No trial succeeded.")

    best_trial_dir = Path(best_config.output_dir)
    model_name = base_config.model_name
    for name in [f"{model_name}.onnx", f"{model_name}_feature_config.json", f"{model_name}_short_doc.md"]:
        src = best_trial_dir / name
        if src.is_file():
            shutil.copy2(src, base_out / name)

    report = [
        {
            "trial_id": r.trial_id,
            "params": r.params,
            "sharpe_ratio": r.sharpe_ratio,
            "net_pnl": r.net_pnl,
            "num_trades": r.num_trades,
            "max_drawdown": r.max_drawdown,
            "success": r.success,
            "error": r.error,
        }
        for r in results
    ]
    with open(base_out / "tune_report.json", "w") as f:
        json.dump(report, f, indent=2)

    if not keep_trials:
        for r in results:
            if r.output_dir.is_dir() and r.output_dir != base_out:
                shutil.rmtree(r.output_dir, ignore_errors=True)

    final_best_config = replace(best_config, output_dir=base_out)
    return final_best_config, best_result, results
