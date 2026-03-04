# Strategy artifact builder: convert validated candidates into deployable specifications.

from __future__ import annotations

import enum
import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class StrategyStatus(str, enum.Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    ACTIVE = "active"
    RETIRED = "retired"


VALID_TRANSITIONS: dict[StrategyStatus, list[StrategyStatus]] = {
    StrategyStatus.DRAFT: [StrategyStatus.VALIDATED],
    StrategyStatus.VALIDATED: [StrategyStatus.ACTIVE, StrategyStatus.RETIRED],
    StrategyStatus.ACTIVE: [StrategyStatus.RETIRED],
    StrategyStatus.RETIRED: [],
}


def validate_status_transition(current: str, target: str) -> bool:
    """Return True if current->target is a valid status transition."""
    try:
        cur = StrategyStatus(current)
        tgt = StrategyStatus(target)
    except ValueError:
        return False
    return tgt in VALID_TRANSITIONS.get(cur, [])


@dataclass
class StrategySpec:
    """Deployable strategy specification for Crank consumption."""

    name: str
    version: str = "1.0.0"
    status: str = "draft"
    compatibility_version: str = "1"

    # Decision rules
    rules: list[dict[str, Any]] = field(default_factory=list)
    rule_logic: str = "any"  # "any" (OR) or "all" (AND)

    # Feature contract
    feature_names: list[str] = field(default_factory=list)

    # Thresholds
    entry_confidence: float = 0.6  # min confidence to enter
    exit_confidence: float = 0.4  # below this → exit

    # Sizing
    position_size_mode: str = "fixed_fraction"
    position_fraction: float = 0.05  # 5% of equity per trade
    max_position_fraction: float = 0.20

    # Risk limits
    max_daily_loss_pct: float = 5.0
    max_drawdown_pct: float = 15.0
    max_concurrent_positions: int = 3

    # Validation summary
    oos_sharpe: float | None = None
    oos_accuracy: float | None = None
    placebo_significant: bool = False
    latency_sensitivity: str = "unknown"

    # Provenance
    dataset_hash: str | None = None
    inference_bundle_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": self.status,
            "compatibility_version": self.compatibility_version,
            "rules": self.rules,
            "rule_logic": self.rule_logic,
            "feature_contract": {
                "feature_names": self.feature_names,
            },
            "thresholds": {
                "entry_confidence": self.entry_confidence,
                "exit_confidence": self.exit_confidence,
            },
            "sizing": {
                "position_size_mode": self.position_size_mode,
                "position_fraction": self.position_fraction,
                "max_position_fraction": self.max_position_fraction,
            },
            "risk_limits": {
                "max_daily_loss_pct": self.max_daily_loss_pct,
                "max_drawdown_pct": self.max_drawdown_pct,
                "max_concurrent_positions": self.max_concurrent_positions,
            },
            "validation": {
                "oos_sharpe": self.oos_sharpe,
                "oos_accuracy": self.oos_accuracy,
                "placebo_significant": self.placebo_significant,
                "latency_sensitivity": self.latency_sensitivity,
            },
            "provenance": {
                "dataset_hash": self.dataset_hash,
                "inference_bundle_path": self.inference_bundle_path,
            },
        }


def build_strategy_spec(
    candidates: list[dict[str, Any]],
    validation: dict[str, Any] | None = None,
    *,
    name: str = "inferred_strategy",
    min_confidence: float = 0.6,
    max_rules: int = 5,
) -> StrategySpec:
    """Convert best strategy candidate + validation results into a deployable spec.

    Args:
        candidates: List of candidate dicts (from generate_candidates).
        validation: Validation results dict (walk_forward, placebo, latency_sensitivity).
        name: Strategy name.
        min_confidence: Minimum rule confidence to include.
        max_rules: Maximum rules in the spec.

    Returns:
        StrategySpec ready for serialization.
    """
    # Collect rules from all candidates, deduplicate by condition
    all_rules: list[dict[str, Any]] = []
    seen_conditions: set[str] = set()
    feature_names: list[str] = []

    for cand in candidates:
        if not feature_names and cand.get("feature_names"):
            feature_names = cand["feature_names"]
        for rule in cand.get("rules", []):
            cond = rule.get("condition", "")
            if cond not in seen_conditions and rule.get("confidence", 0) >= min_confidence:
                all_rules.append(rule)
                seen_conditions.add(cond)

    # Sort by lift and take top-N
    all_rules.sort(key=lambda r: r.get("lift", 0), reverse=True)
    spec_rules = all_rules[:max_rules]

    # Extract validation metrics
    oos_sharpe = None
    oos_accuracy = None
    placebo_sig = False
    latency_sens = "unknown"

    if validation:
        wf = validation.get("walk_forward", {})
        oos_sharpe = wf.get("oos_sharpe")
        oos_accuracy = wf.get("oos_accuracy")

        placebo = validation.get("placebo", {})
        placebo_sig = placebo.get("significant", False)

        lat = validation.get("latency_sensitivity", {})
        latency_sens = lat.get("sensitivity", "unknown")

    spec = StrategySpec(
        name=name,
        rules=spec_rules,
        feature_names=feature_names,
        oos_sharpe=oos_sharpe,
        oos_accuracy=oos_accuracy,
        placebo_significant=placebo_sig,
        latency_sensitivity=latency_sens,
    )

    logger.info("strategy spec built name=%s rules=%d", name, len(spec_rules))
    return spec


def generate_artifact_report(spec: StrategySpec) -> str:
    """Generate markdown report for strategy artifact bundle."""
    lines = ["# Strategy Artifact Report\n"]

    lines.append("## Strategy Overview\n")
    lines.append(f"- Name: {spec.name}")
    lines.append(f"- Version: {spec.version}")
    lines.append(f"- Rules: {len(spec.rules)}")
    lines.append(f"- Rule logic: {spec.rule_logic}")
    lines.append(f"- Features: {len(spec.feature_names)}\n")

    lines.append("## Decision Rules\n")
    if spec.rules:
        lines.append("| # | Condition | Confidence | Lift |")
        lines.append("|---|-----------|------------|------|")
        for i, r in enumerate(spec.rules):
            cond = r.get("condition", "")
            if len(cond) > 60:
                cond = cond[:57] + "..."
            lines.append(
                f"| {i+1} | {cond} | {r.get('confidence', 0):.4f} | {r.get('lift', 0):.2f} |"
            )
    else:
        lines.append("No rules met confidence threshold.\n")
    lines.append("")

    lines.append("## Thresholds\n")
    lines.append(f"- Entry confidence: {spec.entry_confidence}")
    lines.append(f"- Exit confidence: {spec.exit_confidence}\n")

    lines.append("## Sizing\n")
    lines.append(f"- Mode: {spec.position_size_mode}")
    lines.append(f"- Fraction: {spec.position_fraction}")
    lines.append(f"- Max fraction: {spec.max_position_fraction}\n")

    lines.append("## Risk Limits\n")
    lines.append(f"- Max daily loss: {spec.max_daily_loss_pct}%")
    lines.append(f"- Max drawdown: {spec.max_drawdown_pct}%")
    lines.append(f"- Max concurrent positions: {spec.max_concurrent_positions}\n")

    lines.append("## Validation Summary\n")
    lines.append(f"- OOS Sharpe: {spec.oos_sharpe}")
    lines.append(f"- OOS accuracy: {spec.oos_accuracy}")
    lines.append(f"- Placebo significant: {'YES' if spec.placebo_significant else 'no'}")
    lines.append(f"- Latency sensitivity: {spec.latency_sensitivity}\n")

    lines.append("## Feature Contract\n")
    if spec.feature_names:
        lines.append(f"{len(spec.feature_names)} features: {', '.join(spec.feature_names[:15])}")
        if len(spec.feature_names) > 15:
            lines.append(f"  ... and {len(spec.feature_names) - 15} more")
    lines.append("")

    return "\n".join(lines)


def build_strategy_artifact_bundle(
    trade_data_path: Path,
    output_dir: Path,
    *,
    spot_prices: list[float] | np.ndarray | None = None,
    spot_timestamps: list[int] | np.ndarray | None = None,
    name: str | None = None,
    alpha: float = 0.05,
    n_folds: int = 5,
    max_depth: int = 4,
    n_placebo_shuffles: int = 100,
    max_delay_steps: int = 10,
    min_confidence: float = 0.6,
    max_rules: int = 5,
    random_state: int = 42,
    artifacts_index_path: Path | None = None,
) -> Path:
    """Full pipeline: inference → rules → validation → spec → artifact bundle.

    This is the end-to-end strategy inference pipeline that produces a
    deployable strategy artifact for Crank.

    Returns:
        Path to the artifact bundle directory.
    """
    from mentat.export.artifact_schema import BundleType
    from mentat.export.bundle_validator import validate_bundle
    from mentat.export.bundle_writer import BundleWriter
    from mentat.inference.bundle import compute_account_stats
    from mentat.inference.hypothesis import run_hypothesis_suite
    from mentat.inference.rules import extract_rules_from_trades, generate_candidates
    from mentat.inference.schema import load_trade_events
    from mentat.inference.trade_features import compute_all_trade_features
    from mentat.inference.validation import (
        latency_sensitivity,
        placebo_test,
        walk_forward_validate,
    )

    output_dir = Path(output_dir)
    bundle_name = name or "strategy_artifact"

    # Load and enrich
    trades_df = load_trade_events(trade_data_path)
    enriched_df, feature_names = compute_all_trade_features(
        trades_df,
        spot_prices=np.asarray(spot_prices) if spot_prices is not None else None,
        spot_timestamps=np.asarray(spot_timestamps) if spot_timestamps is not None else None,
    )

    account_stats = compute_account_stats(enriched_df)

    # Hypothesis suite
    results = run_hypothesis_suite(enriched_df, alpha=alpha)
    results_dicts = [r.to_dict() for r in results]

    # Exclude leaky features
    leaky = {"pnl_pct"}
    safe_features = [f for f in feature_names if f not in leaky]

    # Rule extraction
    rules_list, rules_meta = extract_rules_from_trades(
        enriched_df, safe_features,
        max_depth=max_depth, random_state=random_state,
    )

    # Candidates
    candidates = generate_candidates(rules_list, results_dicts, safe_features)
    candidates_data = [c.to_dict() for c in candidates]

    # Validation
    validation_data: dict[str, Any] = {}
    if len(enriched_df) >= 50:
        validation_data["walk_forward"] = walk_forward_validate(
            enriched_df, safe_features,
            n_folds=n_folds, max_depth=max_depth, random_state=random_state,
        )
        validation_data["placebo"] = placebo_test(
            enriched_df, safe_features,
            n_shuffles=n_placebo_shuffles, max_depth=max_depth, random_state=random_state,
        )
        validation_data["latency_sensitivity"] = latency_sensitivity(
            enriched_df, safe_features,
            max_delay_steps=max_delay_steps, max_depth=max_depth, random_state=random_state,
        )

    # Build spec
    spec = build_strategy_spec(
        candidates_data,
        validation_data if validation_data else None,
        name=bundle_name,
        min_confidence=min_confidence,
        max_rules=max_rules,
    )

    ds_hash = hashlib.sha256(
        f"{len(trades_df)}:{account_stats.get('total_pnl', 0):.4f}".encode()
    ).hexdigest()[:16]
    spec.dataset_hash = ds_hash

    # Write bundle
    writer = BundleWriter(
        output_dir=output_dir,
        bundle_type=BundleType.STRATEGY_ARTIFACT,
        name=bundle_name,
        artifacts_index_path=artifacts_index_path,
    )

    writer.add_json("strategy_spec.json", spec.to_dict())

    # Feature mapping
    from mentat.inference.feature_mapping import build_feature_mapping
    fm = build_feature_mapping(bundle_name, safe_features, compatibility_version=spec.compatibility_version)
    writer.add_json("feature_mapping.json", fm.to_dict())

    writer.add_json("account_stats.json", account_stats)
    writer.add_json("hypothesis_results.json", {
        "alpha": alpha,
        "n_vectors": len(results_dicts),
        "n_significant": sum(1 for r in results_dicts if r.get("significant")),
        "results": results_dicts,
    })

    if validation_data:
        writer.add_json("validation.json", validation_data)

    report = generate_artifact_report(spec)
    writer.write_report(report)

    writer.finalize(dataset_hash=ds_hash, seed=random_state)

    validate_bundle(output_dir)
    logger.info("strategy artifact bundle validated name=%s", bundle_name)

    return output_dir
