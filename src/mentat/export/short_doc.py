# Short doc: labeling rule, train/val/test periods, signal thresholds for Crank.

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from mentat.export.onnx_export import ModelDoc

logger = logging.getLogger(__name__)


def write_short_doc(
    path: str | Path,
    *,
    labeling_rule: str = "Forward return over N snapshots; direction label (1 / -1) with threshold.",
    train_time_range: Optional[tuple[int, int]] = None,
    val_time_range: Optional[tuple[int, int]] = None,
    test_time_range: Optional[tuple[int, int]] = None,
    buy_threshold: float = 0.0,
    sell_threshold: float = 0.0,
    model_doc: Optional[ModelDoc] = None,
    extra: Optional[dict[str, Any]] = None,
    feature_importance: Optional[dict[str, float]] = None,
    model_version: Optional[str] = None,
    position_sizing: Optional[str] = None,
    backtest_scenarios: Optional[list[tuple[str, Any]]] = None,
    data_symbols: Optional[list[str]] = None,
    cross_validation: Optional[dict[str, Any]] = None,
    calibration: Optional[dict[str, float]] = None,
    per_symbol_backtest: Optional[list[tuple[str, Any]]] = None,
) -> None:
    """Write short doc for Crank: labeling rule, periods, thresholds. Part of export artifacts.

    Args:
        path: Output file path (e.g. .md or .txt).
        labeling_rule: Description of how labels were computed.
        train_time_range: (min_ts, max_ts) for training data.
        val_time_range: (min_ts, max_ts) for validation.
        test_time_range: (min_ts, max_ts) for test (Crank backtest parity).
        buy_threshold: Model score above this -> buy.
        sell_threshold: Model score below this -> sell.
        model_doc: Optional ModelDoc (input/output names and shapes).
        extra: Optional key-value pairs to append.
        feature_importance: Optional dict feature_name -> importance (e.g. from |coef_|); adds a section.
        model_version: Optional version tag (semver or run id) for registry; adds a Version section.
        position_sizing: Optional description of position sizing (e.g. "fixed_fraction 10% of equity"); when set, adds a Position sizing section.
        backtest_scenarios: Optional list of (scenario_name, BacktestResult) for stress-test runs; adds a Backtest scenarios section.
        data_symbols: Optional list of symbols used in training (e.g. from multi-symbol run); adds a Data symbols section.
        cross_validation: Optional dict with n_folds, val_mean, val_std, metric (e.g. val_accuracy or val_r2); adds Cross-validation section.
        calibration: Optional dict with A, B (Platt scaling); adds Calibration section; thresholds apply to calibrated score P(y=1).
        per_symbol_backtest: Optional list of (symbol, BacktestResult); adds Per-symbol backtest section.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Model short doc (for Crank)",
        "",
    ]
    if model_version:
        lines.extend([
            "## Version",
            model_version,
            "",
        ])
    lines.extend([
        "## Labeling rule",
        labeling_rule,
        "",
        "## Train/val/test periods (timestamp ranges)",
        f"- Train: {train_time_range or 'not set'}",
        f"- Val:   {val_time_range or 'not set'}",
        f"- Test:  {test_time_range or 'not set'}",
        "- Timestamp unit: same as Parquet data (typically milliseconds; document if seconds).",
        "",
    ])
    if data_symbols:
        lines.extend([
            "## Data symbols",
            ", ".join(data_symbols),
            "",
        ])
    if cross_validation:
        n_f = cross_validation.get("n_folds", 0)
        mean_m = cross_validation.get("val_mean", 0)
        std_m = cross_validation.get("val_std", 0)
        metric = cross_validation.get("metric", "val_accuracy")
        lines.extend([
            "## Cross-validation",
            f"- {metric} ({n_f} folds): {mean_m:.4f} ± {std_m:.4f}",
            "",
        ])
    if calibration:
        a_val = calibration.get("A", 0)
        b_val = calibration.get("B", 0)
        lines.extend([
            "## Calibration (Platt)",
            "Apply after ONNX inference: calibrated_score = 1 / (1 + exp(-(A*raw + B))). Thresholds below apply to calibrated_score (P(y=1)).",
            f"- A = {a_val:.6g}, B = {b_val:.6g}",
            "",
        ])
    lines.extend([
        "## Signal thresholds",
        f"- Buy:  score > {buy_threshold}",
        f"- Sell: score < {sell_threshold}",
        "",
    ])
    if position_sizing:
        lines.extend([
            "## Position sizing",
            position_sizing,
            "",
        ])
    if backtest_scenarios:
        lines.append("## Backtest scenarios (stress-test)")
        for name, res in backtest_scenarios:
            lines.append(f"- {name}: Sharpe={getattr(res, 'sharpe_ratio', 0):.4f}, net_pnl={getattr(res, 'net_pnl', 0):.2f}, max_dd={getattr(res, 'max_drawdown', 0):.2f}")
        lines.append("")
    if per_symbol_backtest:
        lines.append("## Per-symbol backtest")
        for sym, res in per_symbol_backtest:
            lines.append(f"- {sym}: Sharpe={getattr(res, 'sharpe_ratio', 0):.4f}, net_pnl={getattr(res, 'net_pnl', 0):.2f}, max_dd={getattr(res, 'max_drawdown', 0):.2f}, trades={getattr(res, 'num_trades', 0)}")
        lines.append("")
    if model_doc:
        lines.extend([
            "## Model contract (ONNX)",
            f"- Input:  name={model_doc.input_name}, shape={model_doc.input_shape}",
            f"- Output: name={model_doc.output_name}, shape={model_doc.output_shape}",
            f"- Signal: {model_doc.signal_mapping}",
            f"- Preprocessing: {model_doc.preprocessing}",
            "",
        ])
    if feature_importance:
        lines.append("## Feature importance (|coefficient|)")
        for name, imp in sorted(feature_importance.items(), key=lambda x: -x[1]):
            lines.append(f"- {name}: {imp:.6g}")
        lines.append("")
    if extra:
        lines.append("## Extra")
        for k, v in extra.items():
            lines.append(f"- {k}: {v}")
        lines.append("")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    logger.info("short_doc written path=%s", path)
