# Strategy inference bundle builder: run hypothesis suite and produce validated bundle.

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def compute_account_stats(df: pd.DataFrame) -> dict[str, Any]:
    """Compute summary statistics for an account's trade history."""
    n = len(df)
    if n == 0:
        return {"n_trades": 0}

    wins = (df["realized_pnl"] > 0).sum()
    losses = (df["realized_pnl"] < 0).sum()
    total_pnl = float(df["realized_pnl"].sum())
    mean_pnl = float(df["realized_pnl"].mean())

    win_pnls = df.loc[df["realized_pnl"] > 0, "realized_pnl"]
    loss_pnls = df.loc[df["realized_pnl"] < 0, "realized_pnl"]
    avg_win = float(win_pnls.mean()) if len(win_pnls) > 0 else 0.0
    avg_loss = float(loss_pnls.mean()) if len(loss_pnls) > 0 else 0.0
    payoff_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else float("inf")

    # Time span
    ts_min = int(df["event_ts_ms"].min())
    ts_max = int(df["event_ts_ms"].max())
    span_days = (ts_max - ts_min) / (1000 * 86400) if ts_max > ts_min else 0.0

    # Unique instruments
    instr_col = "instrument" if "instrument" in df.columns else "market_id"
    n_instruments = int(df[instr_col].nunique()) if instr_col in df.columns else 0

    return {
        "n_trades": n,
        "n_wins": int(wins),
        "n_losses": int(losses),
        "win_rate": round(int(wins) / n, 4),
        "total_pnl": round(total_pnl, 4),
        "mean_pnl": round(mean_pnl, 6),
        "avg_win": round(avg_win, 4),
        "avg_loss": round(avg_loss, 4),
        "payoff_ratio": round(payoff_ratio, 4) if payoff_ratio != float("inf") else None,
        "n_instruments": n_instruments,
        "ts_min_ms": ts_min,
        "ts_max_ms": ts_max,
        "span_days": round(span_days, 2),
    }


def generate_inference_report(
    account_stats: dict[str, Any],
    hypothesis_results: list[dict[str, Any]],
    feature_names: list[str],
    *,
    rules_data: dict[str, Any] | None = None,
    candidates_data: list[dict[str, Any]] | None = None,
    validation_data: dict[str, Any] | None = None,
    placebo_data: dict[str, Any] | None = None,
    latency_data: dict[str, Any] | None = None,
) -> str:
    """Generate markdown report for strategy inference bundle."""
    lines = ["# Strategy Inference Report\n"]

    # Account overview
    lines.append("## Account Overview\n")
    lines.append(f"- Trades: {account_stats['n_trades']}")
    lines.append(f"- Win rate: {account_stats.get('win_rate', 0):.2%}")
    lines.append(f"- Total PnL: {account_stats.get('total_pnl', 0):.4f}")
    lines.append(f"- Payoff ratio: {account_stats.get('payoff_ratio', 'N/A')}")
    lines.append(f"- Instruments: {account_stats.get('n_instruments', 0)}")
    lines.append(f"- Span: {account_stats.get('span_days', 0):.1f} days")
    lines.append("")

    # Feature set
    lines.append("## Feature Set\n")
    lines.append(f"{len(feature_names)} features: {', '.join(feature_names[:20])}")
    if len(feature_names) > 20:
        lines.append(f"  ... and {len(feature_names) - 20} more")
    lines.append("")

    # Hypothesis results
    lines.append("## Hypothesis Results\n")
    lines.append("| Vector | Significant | Confidence | Effect Size | p-value |")
    lines.append("|--------|-------------|------------|-------------|---------|")
    for h in hypothesis_results:
        sig = "YES" if h.get("significant") else "no"
        conf = h.get("confidence", 0.0)
        eff = h.get("effect_size")
        pv = h.get("p_value")
        lines.append(
            f"| {h['name']} | {sig} | {conf:.4f} "
            f"| {eff if eff is not None else 'N/A'} "
            f"| {pv if pv is not None else 'N/A'} |"
        )
    lines.append("")

    # Evidence details
    significant = [h for h in hypothesis_results if h.get("significant")]
    if significant:
        lines.append("## Significant Findings\n")
        for h in significant:
            lines.append(f"### {h['name']}\n")
            lines.append(f"{h.get('evidence', 'No evidence text.')}\n")
    else:
        lines.append("## No Significant Findings\n")
        lines.append("No attack vectors reached statistical significance after Bonferroni correction.\n")

    # Rules section (PRDM2)
    if rules_data is not None:
        meta = rules_data.get("metadata", {})
        rules_list = rules_data.get("rules", [])
        lines.append("## Extracted Rules\n")
        lines.append(f"- Rules extracted: {meta.get('n_rules', 0)}")
        lines.append(f"- Tree depth: {meta.get('max_depth_used', 0)}")
        lines.append(f"- Train accuracy: {meta.get('accuracy_train', 0):.4f}\n")
        if rules_list:
            lines.append("| # | Condition | Prediction | Support | Confidence | Lift |")
            lines.append("|---|-----------|------------|---------|------------|------|")
            for i, r in enumerate(rules_list[:10]):
                cond = r["condition"][:60] + "..." if len(r["condition"]) > 60 else r["condition"]
                lines.append(
                    f"| {i+1} | {cond} | {r['prediction']} "
                    f"| {r['support']} | {r['confidence']:.4f} | {r['lift']:.2f} |"
                )
            lines.append("")

    # Candidates section (PRDM2)
    if candidates_data:
        lines.append("## Strategy Candidates\n")
        for c in candidates_data:
            lines.append(f"### {c['name']}\n")
            lines.append(f"{c.get('description', '')}\n")

    # Validation section (PRDM2)
    if validation_data is not None and "error" not in validation_data:
        lines.append("## Walk-Forward Validation\n")
        lines.append(f"- Folds: {validation_data.get('n_folds', 0)}")
        lines.append(f"- OOS accuracy: {validation_data.get('oos_accuracy', 0):.4f}")
        lines.append(f"- OOS Sharpe: {validation_data.get('oos_sharpe', 0):.4f}")
        lines.append(f"- OOS total PnL: {validation_data.get('oos_total_pnl', 0):.4f}")
        lines.append(f"- OOS max drawdown: {validation_data.get('oos_max_drawdown', 0):.4f}")
        lines.append(f"- Trades taken: {validation_data.get('oos_n_trades_taken', 0)}\n")

    # Placebo section (PRDM2)
    if placebo_data is not None and "error" not in placebo_data:
        lines.append("## Placebo Test\n")
        lines.append(f"- Real accuracy: {placebo_data.get('real_accuracy', 0):.4f}")
        lines.append(f"- Placebo mean: {placebo_data.get('placebo_mean', 0):.4f}")
        lines.append(f"- Placebo p95: {placebo_data.get('placebo_p95', 0):.4f}")
        lines.append(f"- p-value (empirical): {placebo_data.get('p_value_empirical', 1.0):.4f}")
        sig_str = "YES" if placebo_data.get("significant") else "no"
        lines.append(f"- Significant: {sig_str}\n")

    # Latency sensitivity section (PRDM2)
    if latency_data is not None and "error" not in latency_data:
        lines.append("## Latency Sensitivity\n")
        lines.append(f"- Sensitivity: {latency_data.get('sensitivity', 'unknown')}")
        lines.append(f"- Decay at 2 steps: {latency_data.get('decay_at_2_steps', 0):.2%}\n")
        curve = latency_data.get("curve", [])
        if curve:
            lines.append("| Delay | Accuracy | PnL | % of Baseline |")
            lines.append("|-------|----------|-----|---------------|")
            for pt in curve[:6]:
                lines.append(
                    f"| {pt['delay_steps']} | {pt['accuracy']:.4f} "
                    f"| {pt['total_pnl']:.4f} | {pt['pnl_pct_of_baseline']:.1f}% |"
                )
            lines.append("")

    return "\n".join(lines)


def build_strategy_inference_bundle(
    trade_data_path: Path,
    output_dir: Path,
    *,
    spot_prices: list[float] | np.ndarray | None = None,
    spot_timestamps: list[int] | np.ndarray | None = None,
    name: str | None = None,
    alpha: float = 0.05,
    run_rules: bool = True,
    run_validation: bool = True,
    n_folds: int = 5,
    max_depth: int = 4,
    n_placebo_shuffles: int = 100,
    max_delay_steps: int = 10,
    random_state: int = 42,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Run full strategy inference pipeline and produce a validated bundle.

    Args:
        trade_data_path: Path to trade data (CSV, JSON, or Parquet).
        output_dir: Bundle output directory.
        spot_prices: Optional spot price series for signal coupling analysis.
        spot_timestamps: Timestamps (ms) for spot prices.
        name: Bundle name.
        alpha: Significance threshold (before Bonferroni).
        run_rules: Whether to run rule extraction (PRDM2).
        run_validation: Whether to run walk-forward validation (PRDM2).
        n_folds: Walk-forward folds.
        max_depth: Tree max depth for rule extraction.
        n_placebo_shuffles: Number of placebo shuffles.
        max_delay_steps: Max delay for latency sensitivity.
        random_state: Random seed.
        artifacts_index_path: Path to artifacts index.

    Returns:
        Path to the bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.inference.hypothesis import run_hypothesis_suite
    from mentat.inference.schema import load_trade_events
    from mentat.inference.trade_features import compute_all_trade_features

    output_dir = Path(output_dir)

    # Load and normalize
    trades_df = load_trade_events(trade_data_path)

    # Compute features
    enriched_df, feature_names = compute_all_trade_features(
        trades_df,
        spot_prices=np.asarray(spot_prices) if spot_prices is not None else None,
        spot_timestamps=np.asarray(spot_timestamps) if spot_timestamps is not None else None,
    )

    # Account stats
    account_stats = compute_account_stats(enriched_df)

    # Run hypothesis suite
    results = run_hypothesis_suite(enriched_df, alpha=alpha)
    results_dicts = [r.to_dict() for r in results]

    # Rule extraction + validation (PRDM2)
    rules_data: dict[str, Any] | None = None
    candidates_data: list[dict[str, Any]] | None = None
    validation_data: dict[str, Any] | None = None
    placebo_data: dict[str, Any] | None = None
    latency_data: dict[str, Any] | None = None

    # Exclude leaky features (derived from realized_pnl which is the target)
    leaky = {"pnl_pct"}
    safe_features = [f for f in feature_names if f not in leaky]

    if run_rules and len(enriched_df) >= 30:
        from mentat.inference.rules import extract_rules_from_trades, generate_candidates
        rules_list, rules_meta = extract_rules_from_trades(
            enriched_df, safe_features,
            max_depth=max_depth, random_state=random_state,
        )
        rules_data = {
            "metadata": rules_meta,
            "rules": [r.to_dict() for r in rules_list],
        }

        candidates = generate_candidates(rules_list, results_dicts, safe_features)
        candidates_data = [c.to_dict() for c in candidates]

    if run_validation and len(enriched_df) >= 50:
        from mentat.inference.validation import (
            latency_sensitivity,
            placebo_test,
            walk_forward_validate,
        )
        validation_data = walk_forward_validate(
            enriched_df, safe_features,
            n_folds=n_folds, max_depth=max_depth, random_state=random_state,
        )
        placebo_data = placebo_test(
            enriched_df, safe_features,
            n_shuffles=n_placebo_shuffles, max_depth=max_depth, random_state=random_state,
        )
        latency_data = latency_sensitivity(
            enriched_df, safe_features,
            max_delay_steps=max_delay_steps, max_depth=max_depth, random_state=random_state,
        )

    # Write bundle
    bundle_name = name or "strategy_inference"
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.STRATEGY_INFERENCE,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    writer.add_json("hypothesis_results.json", {
        "alpha": alpha,
        "n_vectors": len(results_dicts),
        "n_significant": sum(1 for r in results_dicts if r.get("significant")),
        "results": results_dicts,
    })

    writer.add_json("account_stats.json", account_stats)

    if rules_data is not None:
        writer.add_json("rules.json", rules_data)
    if candidates_data is not None:
        writer.add_json("candidates.json", candidates_data)
    if validation_data is not None:
        writer.add_json("validation.json", {
            "walk_forward": validation_data,
            "placebo": placebo_data,
            "latency_sensitivity": latency_data,
        })

    # Report
    report = generate_inference_report(
        account_stats, results_dicts, feature_names,
        rules_data=rules_data,
        candidates_data=candidates_data,
        validation_data=validation_data,
        placebo_data=placebo_data,
        latency_data=latency_data,
    )
    writer.write_report(report)

    ds_hash = hashlib.sha256(
        f"{len(trades_df)}:{account_stats.get('total_pnl', 0):.4f}".encode()
    ).hexdigest()[:16]
    writer.finalize(dataset_hash=ds_hash, seed=random_state)

    validate_bundle(output_dir)
    logger.info("strategy inference bundle validated name=%s", bundle_name)

    return output_dir
