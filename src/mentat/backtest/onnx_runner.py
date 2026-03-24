# Run backtest from ONNX + feature config (no training). Used by CLI and parity script.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dataclasses import asdict

from mentat.backtest.runner import BacktestConfig, BacktestResult, run_backtest
from mentat.features.config import load_feature_config
from mentat.loaders import load_snapshots


def _make_onnx_predict_fn(onnx_path: Path, num_features: int) -> Any:
    """Return predict_fn(X) for run_backtest. X is (batch, num_features) float."""
    import numpy as np
    import onnxruntime as ort

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    output_name = session.get_outputs()[0].name

    def predict_fn(X: Any) -> Any:
        X = np.asarray(X, dtype=np.float32)
        if X.ndim == 1:
            X = X.reshape(1, -1)
        out = session.run([output_name], {input_name: X})[0]
        return np.asarray(out).ravel()

    return predict_fn


def _scaler_from_normalization(config: dict[str, Any]) -> Any | None:
    """Build a scaler-like object with .transform(X) from feature config normalization, or None."""
    norm = config.get("normalization")
    if not norm:
        return None
    names = config.get("feature_names", [])
    if not names:
        return None
    import numpy as np
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler()
    scaler.mean_ = np.array([norm[n]["mean"] for n in names], dtype=np.float64)
    scaler.scale_ = np.array([norm[n]["std"] for n in names], dtype=np.float64)
    scaler.n_features_in_ = len(names)
    return scaler


def run_backtest_onnx(
    data_path: Path,
    onnx_path: Path,
    feature_config_path: Path,
    *,
    output_path: Path | None = None,
    output_equity_curve_path: Path | None = None,
    return_equity_curve: bool = False,
    buy_threshold: float = 0.0,
    sell_threshold: float = 0.0,
    latency_snapshots: int = 0,
    starting_equity: float = 100_000.0,
    slippage_ticks: float = 0.0,
    taker_fee_rate: float = 0.02,
    size: float = 1.0,
    position_size_mode: str = "fixed",
    position_fraction: float = 0.1,
) -> BacktestResult:
    """Run backtest using ONNX model and data; return BacktestResult (and optionally write JSON).

    Args:
        data_path: Parquet snapshot file.
        onnx_path: Exported ONNX model file.
        feature_config_path: Feature config JSON (names, normalization).
        output_path: If set, write BacktestResult metrics (no equity curve) to JSON.
        output_equity_curve_path: If set, write equity_curve and trade_pnls to JSON.
        return_equity_curve: If True, result.equity_curve and result.trade_pnls are populated (e.g. for API response).
        buy_threshold: Score > this -> buy.
        sell_threshold: Score < this -> sell.
        latency_snapshots: Fill delay in snapshots.
        starting_equity: Starting equity for backtest.
        slippage_ticks: Slippage in ticks (1 tick = 1 cent = $0.01).
        taker_fee_rate: Taker fee as fraction (e.g. 0.02 = 2%).
        size: Fixed size per trade (used when position_size_mode == "fixed").
        position_size_mode: "fixed" or "fixed_fraction".
        position_fraction: Fraction of equity per trade when position_size_mode == "fixed_fraction".

    Returns:
        BacktestResult; equity_curve and trade_pnls populated if output_equity_curve_path or return_equity_curve.
    """
    df = load_snapshots(data_path)
    df = df.sort_values("timestamp").reset_index(drop=True)
    config = load_feature_config(feature_config_path)
    num_features = len(config.get("feature_names", []))
    if num_features == 0:
        raise ValueError("Feature config has no feature_names")
    predict_fn = _make_onnx_predict_fn(onnx_path, num_features)
    scaler = _scaler_from_normalization(config)
    backtest_cfg = BacktestConfig(
        size=size,
        position_size_mode=position_size_mode,
        position_fraction=position_fraction,
        taker_fee_rate=taker_fee_rate,
        slippage_ticks=slippage_ticks,
        starting_equity=starting_equity,
        latency_snapshots=latency_snapshots,
    )
    result = run_backtest(
        df,
        model=None,
        predict_fn=predict_fn,
        config=backtest_cfg,
        buy_threshold=buy_threshold,
        sell_threshold=sell_threshold,
        scaler=scaler,
        return_equity_curve=return_equity_curve or output_equity_curve_path is not None,
    )
    if output_path:
        d = asdict(result)
        d.pop("equity_curve", None)
        d.pop("trade_pnls", None)
        with open(output_path, "w") as f:
            json.dump(d, f, indent=2)
    if output_equity_curve_path and result.equity_curve is not None:
        with open(output_equity_curve_path, "w") as f:
            json.dump(
                {"equity_curve": result.equity_curve, "trade_pnls": result.trade_pnls or []},
                f,
                indent=2,
            )
    return result
