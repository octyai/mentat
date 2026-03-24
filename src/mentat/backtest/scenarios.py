# Preset backtest scenarios for stress-testing before export.

from __future__ import annotations

from typing import Any

from mentat.backtest.runner import BacktestConfig


# Named scenarios: override selected BacktestConfig fields for stress-test runs.
# Used by pipeline to run additional backtests (e.g. high slippage) and report in short doc.
BACKTEST_SCENARIOS: dict[str, dict[str, Any]] = {
    "default": {},
    "high_slippage": {"slippage_ticks": 5.0, "taker_fee_rate": 0.03},
    "low_liquidity": {"slippage_ticks": 3.0, "taker_fee_rate": 0.04},
}


def apply_scenario(base: BacktestConfig, scenario_name: str) -> BacktestConfig:
    """Return a new BacktestConfig with scenario overrides applied.

    If scenario_name is unknown, returns base unchanged.
    """
    if scenario_name not in BACKTEST_SCENARIOS:
        return base
    overrides = BACKTEST_SCENARIOS[scenario_name].copy()
    d = {
        "starting_equity": base.starting_equity,
        "taker_fee_rate": base.taker_fee_rate,
        "slippage_ticks": base.slippage_ticks,
        "size": base.size,
        "position_size_mode": base.position_size_mode,
        "position_fraction": base.position_fraction,
        "latency_snapshots": base.latency_snapshots,
    }
    d.update(overrides)
    return BacktestConfig(**d)
