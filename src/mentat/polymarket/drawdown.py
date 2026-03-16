# Drawdown analysis: equity curve reconstruction and classification.
#
# Reconstructs cumulative PnL from closed positions, computes peak-to-trough
# drawdown metrics, and classifies drawdown quality.

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from mentat.polymarket.crawler_config import (
    DD_CLEAN_MAX,
    DD_CLEAN_RECOVERY,
    DD_CLEAN_VOL,
    DD_MODERATE_MAX,
    DD_MODERATE_RECOVERY,
)

logger = logging.getLogger(__name__)


@dataclass
class DrawdownMetrics:
    """Complete drawdown profile for a leader."""

    max_drawdown_pct: float  # worst peak-to-trough as fraction (0.15 = 15%)
    drawdown_duration_days: float  # longest time underwater
    recovery_factor: float  # total_pnl / max_drawdown_abs (higher = better)
    drawdown_volatility: float  # std of drawdown series
    calmar_ratio: float  # annualized_return / max_drawdown
    classification: str  # "clean", "moderate", "volatile"

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_drawdown_pct": round(self.max_drawdown_pct, 4),
            "drawdown_duration_days": round(self.drawdown_duration_days, 1),
            "recovery_factor": round(self.recovery_factor, 2),
            "drawdown_volatility": round(self.drawdown_volatility, 4),
            "calmar_ratio": round(self.calmar_ratio, 2),
            "classification": self.classification,
        }


def compute_drawdown_metrics(
    pnl_values: list[float],
    timestamps_secs: list[int],
) -> DrawdownMetrics:
    """Compute drawdown metrics from a PnL series sorted by timestamp.

    Args:
        pnl_values: Per-position realized PnL values, sorted by close time.
        timestamps_secs: Corresponding close timestamps in epoch seconds.

    Returns:
        DrawdownMetrics with all computed fields.
    """
    if len(pnl_values) < 2:
        return DrawdownMetrics(
            max_drawdown_pct=0.0,
            drawdown_duration_days=0.0,
            recovery_factor=0.0,
            drawdown_volatility=0.0,
            calmar_ratio=0.0,
            classification="unknown",
        )

    pnl = np.array(pnl_values, dtype=np.float64)
    ts = np.array(timestamps_secs, dtype=np.float64)

    # Cumulative equity curve (starting from 0)
    cumulative = np.cumsum(pnl)

    # Running peak
    peak = np.maximum.accumulate(cumulative)

    # Drawdown at each point (as absolute value)
    drawdown_abs = peak - cumulative

    # Drawdown as fraction of peak (avoid division by zero).
    # When peak <= 0 (equity never went positive), use absolute drawdown
    # relative to the high-water mark. If the curve is entirely non-positive,
    # flag max_drawdown_pct = 1.0 so the classifier correctly marks "volatile".
    peak_max = float(np.max(peak))
    if peak_max <= 0:
        # Equity never went positive — worst possible drawdown
        max_dd_pct = 1.0
        max_dd_abs = float(np.max(drawdown_abs)) if len(drawdown_abs) > 0 else 0.0
        drawdown_pct = np.ones_like(drawdown_abs)
    else:
        with np.errstate(divide="ignore", invalid="ignore"):
            drawdown_pct = np.where(peak > 0, drawdown_abs / peak, 0.0)
        drawdown_pct = np.nan_to_num(drawdown_pct, nan=0.0, posinf=0.0, neginf=0.0)
        max_dd_pct = float(np.max(drawdown_pct)) if len(drawdown_pct) > 0 else 0.0
        max_dd_abs = float(np.max(drawdown_abs)) if len(drawdown_abs) > 0 else 0.0

    # Cap at 1.0 — drawdown cannot exceed 100%
    max_dd_pct = min(max_dd_pct, 1.0)

    # Total PnL
    total_pnl = float(cumulative[-1])

    # Recovery factor: total_pnl / max_drawdown_abs
    recovery_factor = total_pnl / max_dd_abs if max_dd_abs > 1e-10 else 0.0

    # Drawdown duration: longest consecutive period underwater
    dd_duration_days = _longest_underwater_days(drawdown_abs, ts)

    # Drawdown volatility: std of drawdown pct series
    dd_volatility = float(np.std(drawdown_pct)) if len(drawdown_pct) > 1 else 0.0

    # Calmar ratio: recovery_factor * annualization
    calmar = _calmar_ratio(total_pnl, max_dd_abs, ts)

    # Classification
    classification = _classify_drawdown(max_dd_pct, recovery_factor, dd_volatility)

    return DrawdownMetrics(
        max_drawdown_pct=max_dd_pct,
        drawdown_duration_days=dd_duration_days,
        recovery_factor=recovery_factor,
        drawdown_volatility=dd_volatility,
        calmar_ratio=calmar,
        classification=classification,
    )


def build_equity_curve(
    closed_positions: list[dict[str, Any]],
) -> tuple[list[float], list[int]]:
    """Build sorted PnL series from closed position dicts.

    Expects dicts with 'realized_pnl' (or 'realizedPnl') and 'timestamp'
    (or 'closedAt') fields. Returns (pnl_values, timestamps_secs) sorted
    by timestamp ascending.
    """
    entries: list[tuple[int, float]] = []
    for pos in closed_positions:
        pnl = _read_float(pos, ["realized_pnl", "realizedPnl"])
        ts = _read_int(pos, ["timestamp", "closedAt", "closed_at", "ts"])
        if ts == 0:
            continue
        # Normalize seconds vs milliseconds
        if ts > 1_000_000_000_000:
            ts = ts // 1000
        entries.append((ts, pnl))

    entries.sort(key=lambda x: x[0])
    timestamps = [e[0] for e in entries]
    pnls = [e[1] for e in entries]
    return pnls, timestamps


def _longest_underwater_days(drawdown_abs: np.ndarray, ts: np.ndarray) -> float:
    """Find the longest continuous period where drawdown > 0."""
    if len(drawdown_abs) < 2:
        return 0.0

    underwater = drawdown_abs > 1e-10
    max_duration_secs = 0.0
    current_start: float | None = None

    for i in range(len(underwater)):
        if underwater[i]:
            if current_start is None:
                current_start = ts[i]
        else:
            if current_start is not None:
                duration = ts[i] - current_start
                max_duration_secs = max(max_duration_secs, duration)
                current_start = None

    # Handle case where still underwater at end
    if current_start is not None:
        duration = ts[-1] - current_start
        max_duration_secs = max(max_duration_secs, duration)

    return max_duration_secs / 86400.0  # Convert to days


def _calmar_ratio(total_pnl: float, max_dd_abs: float, ts: np.ndarray) -> float:
    """Compute Calmar-like ratio: recovery_factor * annualization.

    True Calmar = annualized_return / max_drawdown, which requires initial
    capital. Without it, we use (total_pnl / max_dd_abs) * (365 / span_days),
    which is recovery_factor scaled by time. This preserves correct relative
    ranking between candidates. Capped at 50.0 to avoid extreme values from
    short track records.
    """
    if max_dd_abs < 1e-10 or len(ts) < 2 or total_pnl <= 0:
        return 0.0
    span_days = (ts[-1] - ts[0]) / 86400.0
    if span_days < 1.0:
        return 0.0
    annualized_factor = 365.0 / span_days
    recovery_factor = total_pnl / max_dd_abs
    return min(recovery_factor * annualized_factor, 50.0)


def _classify_drawdown(max_dd_pct: float, recovery_factor: float, dd_volatility: float) -> str:
    """Classify drawdown quality as clean, moderate, or volatile."""
    if (
        max_dd_pct < DD_CLEAN_MAX
        and recovery_factor > DD_CLEAN_RECOVERY
        and dd_volatility < DD_CLEAN_VOL
    ):
        return "clean"
    if max_dd_pct < DD_MODERATE_MAX and recovery_factor > DD_MODERATE_RECOVERY:
        return "moderate"
    return "volatile"


def _read_float(d: dict[str, Any], keys: list[str]) -> float:
    for k in keys:
        v = d.get(k)
        if v is not None:
            try:
                return float(v)
            except (ValueError, TypeError):
                continue
    return 0.0


def _read_int(d: dict[str, Any], keys: list[str]) -> int:
    for k in keys:
        v = d.get(k)
        if v is not None:
            try:
                return int(v)
            except (ValueError, TypeError):
                continue
    return 0
