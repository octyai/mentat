# Cross-venue evaluation: overlay economics, staleness sensitivity, bundle builder.

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class VenueConfig:
    """Configuration for a single venue evaluation."""
    name: str
    taker_fee_rate: float = 0.02  # fraction (e.g. 0.02 = 2%)
    maker_fee_rate: float = 0.01  # fraction (e.g. 0.01 = 1%)
    latency_ms: float = 0.0  # Signal staleness in ms


def evaluate_venue(
    predictions: np.ndarray,
    prices: np.ndarray,
    venue: VenueConfig,
    *,
    staleness_steps: int = 0,
) -> dict[str, Any]:
    """Evaluate strategy performance on a single venue configuration.

    Args:
        predictions: Model prediction scores per timestep.
        prices: Price series aligned with predictions.
        venue: Venue configuration with fees/latency.
        staleness_steps: Number of steps to delay predictions (signal staleness).

    Returns:
        Dict with per-venue metrics: net_pnl, sharpe, hit_rate, n_trades, avg_cost.
    """
    n = min(len(predictions), len(prices))
    preds = np.asarray(predictions[:n], dtype=np.float64)
    px = np.asarray(prices[:n], dtype=np.float64)

    if n < 10:
        return {
            "venue": venue.name, "net_pnl": 0.0, "sharpe": 0.0,
            "hit_rate": 0.0, "n_trades": 0, "avg_cost_ticks": 0.0,
        }

    # Apply staleness
    if staleness_steps > 0:
        preds = np.roll(preds, staleness_steps)
        preds[:staleness_steps] = 0.0

    # Simple signal: buy when pred > 0, sell when pred < 0
    signals = np.sign(preds)
    returns = np.diff(px) / px[:-1]
    signals = signals[:-1]  # align

    # Apply fees
    trade_cost = venue.taker_fee_rate
    trades = np.diff(signals)
    n_trades = int(np.count_nonzero(trades))

    pnls = signals * returns - np.abs(np.diff(np.concatenate([[0], signals]))) * trade_cost
    net_pnl = float(pnls.sum())

    # Sharpe
    sharpe = float(pnls.mean() / pnls.std() * np.sqrt(252)) if pnls.std() > 0 else 0.0

    # Hit rate
    correct = (signals * returns > 0)
    hit_rate = float(correct.mean()) if len(correct) > 0 else 0.0

    avg_cost = float(n_trades * trade_cost) if n_trades > 0 else 0.0

    return {
        "venue": venue.name,
        "net_pnl": round(net_pnl, 6),
        "sharpe": round(sharpe, 4),
        "hit_rate": round(hit_rate, 4),
        "n_trades": n_trades,
        "avg_cost_ticks": round(avg_cost * 100, 2),
        "fee_rate": venue.taker_fee_rate,
        "latency_ms": venue.latency_ms,
        "staleness_steps": staleness_steps,
    }


def staleness_sensitivity(
    predictions: np.ndarray,
    prices: np.ndarray,
    venue: VenueConfig,
    max_staleness: int = 10,
) -> list[dict[str, Any]]:
    """Sweep staleness from 0 to max_staleness and measure performance degradation."""
    results = []
    for steps in range(max_staleness + 1):
        metrics = evaluate_venue(predictions, prices, venue, staleness_steps=steps)
        metrics["staleness_steps"] = steps
        results.append(metrics)
    return results


def build_cross_venue_bundle(
    predictions: list[float] | np.ndarray,
    prices: list[float] | np.ndarray,
    venues: list[dict[str, Any]],
    output_dir: str | Path,
    *,
    max_staleness: int = 10,
    name: str | None = None,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Evaluate across venues and write a validated cross_venue bundle.

    Args:
        predictions: Model prediction scores.
        prices: Price series.
        venues: List of venue config dicts with name, taker_fee_rate, maker_fee_rate, latency_ms.
        output_dir: Bundle output directory.
        max_staleness: Max staleness steps for sensitivity sweep.
        name: Bundle name.
        artifacts_index_path: Path to artifacts index.

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter

    output_dir = Path(output_dir)
    preds = np.asarray(predictions, dtype=np.float64)
    px = np.asarray(prices, dtype=np.float64)

    venue_configs = [VenueConfig(**v) for v in venues]

    # Evaluate each venue
    venue_metrics = []
    staleness_data = {}
    for vc in venue_configs:
        # Compute staleness based on latency (rough: 1 step per 100ms)
        staleness_steps = max(0, int(vc.latency_ms / 100))
        metrics = evaluate_venue(preds, px, vc, staleness_steps=staleness_steps)
        venue_metrics.append(metrics)

        # Sensitivity sweep
        sensitivity = staleness_sensitivity(preds, px, vc, max_staleness=max_staleness)
        staleness_data[vc.name] = sensitivity

    # Write bundle
    bundle_name = name or "cross_venue_eval"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.CROSS_VENUE,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    xvenue_data = {
        "venues": venue_metrics,
        "staleness_sensitivity": staleness_data,
        "config": {
            "max_staleness": max_staleness,
            "n_predictions": len(preds),
        },
    }
    writer.add_json("xvenue_metrics.json", xvenue_data)

    # Report
    lines = ["# Cross-Venue Evaluation Report\n"]
    lines.append("## Venue Comparison\n")
    lines.append("| Venue | Net PnL | Sharpe | Hit Rate | Trades | Fee Rate | Latency (ms) |")
    lines.append("|-------|---------|--------|----------|--------|----------|--------------|")
    for m in venue_metrics:
        lines.append(
            f"| {m['venue']} | {m['net_pnl']:.4f} | {m['sharpe']:.4f} "
            f"| {m['hit_rate']:.4f} | {m['n_trades']} "
            f"| {m['fee_rate']} | {m['latency_ms']} |"
        )
    lines.append("")
    lines.append("## Staleness Sensitivity\n")
    for vname, sens in staleness_data.items():
        lines.append(f"### {vname}\n")
        lines.append("| Steps | Sharpe | Net PnL |")
        lines.append("|-------|--------|---------|")
        for s in sens:
            lines.append(f"| {s['staleness_steps']} | {s['sharpe']:.4f} | {s['net_pnl']:.4f} |")
        lines.append("")

    writer.write_report("\n".join(lines))

    ds_hash = hashlib.sha256(f"{len(preds)}:{float(preds.sum()):.4f}".encode()).hexdigest()[:16]
    writer.finalize(dataset_hash=ds_hash)

    validate_bundle(output_dir)
    logger.info("cross-venue bundle validated name=%s", bundle_name)

    return output_dir


@dataclass
class VenueComparisonResult:
    """Result of comparing strategy performance across venues."""
    venues: list[dict[str, Any]]
    best_venue: str
    sharpe_delta: float  # best - worst
    fee_drag_delta: float  # worst - best fee drag
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "venues": self.venues,
            "best_venue": self.best_venue,
            "sharpe_delta": round(self.sharpe_delta, 4),
            "fee_drag_delta": round(self.fee_drag_delta, 4),
            "summary": self.summary,
        }


def compare_venue_strategies(
    venue_metrics: list[dict[str, Any]],
) -> VenueComparisonResult:
    """Compare strategy performance across venues.

    Args:
        venue_metrics: List of per-venue metric dicts (from evaluate_venue).

    Returns:
        VenueComparisonResult with cross-venue comparison.
    """
    if not venue_metrics:
        return VenueComparisonResult(
            venues=[], best_venue="none",
            sharpe_delta=0.0, fee_drag_delta=0.0,
            summary="No venues to compare",
        )

    # Sort by Sharpe ratio
    sorted_venues = sorted(venue_metrics, key=lambda v: v.get("sharpe", 0), reverse=True)
    best = sorted_venues[0]
    worst = sorted_venues[-1]

    sharpe_delta = best.get("sharpe", 0) - worst.get("sharpe", 0)
    fee_drag_delta = worst.get("avg_cost_ticks", 0) - best.get("avg_cost_ticks", 0)

    summary_lines = ["Cross-Venue Comparison:"]
    for v in sorted_venues:
        summary_lines.append(
            f"  {v.get('venue', '?')}: sharpe={v.get('sharpe', 0):.4f} "
            f"pnl={v.get('net_pnl', 0):.4f} fee_rate={v.get('fee_rate', 0)}"
        )
    summary_lines.append(f"  best={best.get('venue', '?')} sharpe_delta={sharpe_delta:.4f}")

    return VenueComparisonResult(
        venues=sorted_venues,
        best_venue=str(best.get("venue", "unknown")),
        sharpe_delta=sharpe_delta,
        fee_drag_delta=fee_drag_delta,
        summary="\n".join(summary_lines),
    )
