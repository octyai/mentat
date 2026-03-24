# Load and save PipelineConfig from/to TOML. CLI can use --config path.

from __future__ import annotations

from pathlib import Path
from typing import Any

from mentat.pipeline.run import PipelineConfig


def _toml_load(path: Path) -> dict[str, Any]:
    """Load TOML file; use tomllib on 3.11+, else tomli."""
    with open(path, "rb") as f:
        try:
            import tomllib
            return tomllib.load(f)
        except ImportError:
            import tomli
            return tomli.load(f)


def load_config(path: str | Path) -> PipelineConfig:
    """Load PipelineConfig from a TOML file.

    Expected section [pipeline] with keys matching PipelineConfig (snake_case).
    data_path is required; other keys are optional and use PipelineConfig defaults.

    Args:
        path: Path to the TOML file.

    Returns:
        PipelineConfig with values from the file (and defaults for missing keys).
    """
    path = Path(path)
    data = _toml_load(path)
    section = data.get("pipeline") or data.get("mentat") or data
    if not isinstance(section, dict):
        raise ValueError(f"Config must have [pipeline] or [mentat] table; got {type(section)}")
    config_dir = path.parent
    raw_paths = _list_or_none(section.get("data_paths"))
    if raw_paths:
        data_paths = [config_dir / str(p) for p in raw_paths]
        data_path = data_paths[0]
    else:
        data_path = section.get("data_path")
        if data_path is None:
            raise ValueError("Config must set pipeline.data_path or pipeline.data_paths")
        data_path = config_dir / str(data_path)
        data_paths = None
    def get(key: str, default: Any = None) -> Any:
        return section.get(key, default)
    model_type_val = str(get("model_type", "classifier"))
    if model_type_val not in ("classifier", "regressor"):
        raise ValueError(f"pipeline.model_type must be 'classifier' or 'regressor'; got {model_type_val!r}")
    return PipelineConfig(
        data_path=data_path,
        from_directory=bool(get("from_directory", False)),
        data_paths=data_paths,
        append_paths=([config_dir / str(p) for p in raw] if (raw := _list_or_none(section.get("append_paths"))) else None),
        time_min_ms=int(get("time_min_ms")) if get("time_min_ms") is not None else None,
        time_max_ms=int(get("time_max_ms")) if get("time_max_ms") is not None else None,
        symbol=str(get("symbol")) if get("symbol") is not None else None,
        forward_n_steps=int(get("forward_n_steps", 1)),
        label_threshold=float(get("label_threshold", 0.0)),
        train_ratio=float(get("train_ratio", 0.7)),
        val_ratio=float(get("val_ratio", 0.15)),
        test_ratio=float(get("test_ratio", 0.15)),
        min_train=int(get("min_train", 100)),
        min_val=int(get("min_val", 20)),
        min_test=int(get("min_test", 20)),
        min_samples_per_class=int(get("min_samples_per_class")) if get("min_samples_per_class") is not None else None,
        model_type=model_type_val,
        estimator=_estimator_from_section(section, model_type_val),
        scale=bool(get("scale", True)),
        C=float(get("C", 1.0)),
        max_iter=int(get("max_iter", 1000)),
        random_state=int(get("random_state", 42)),
        alpha=float(get("alpha", 1.0)),
        n_estimators=int(get("n_estimators", 100)),
        max_depth=int(get("max_depth")) if get("max_depth") is not None else None,
        hidden_layer_sizes=_hidden_layer_sizes(section.get("hidden_layer_sizes")),
        mlp_max_iter=int(get("mlp_max_iter", 200)),
        buy_threshold=float(get("buy_threshold", 0.0)),
        sell_threshold=float(get("sell_threshold", 0.0)),
        backtest_size=float(get("backtest_size", 1.0)),
        position_size_mode=_position_size_mode(section.get("position_size_mode", "fixed")),
        position_fraction=float(get("position_fraction", 0.1)),
        taker_fee_rate=float(get("taker_fee_rate", 0.02)),
        slippage_ticks=float(get("slippage_ticks", 0.0)),
        starting_equity=float(get("starting_equity", 100_000.0)),
        latency_snapshots=int(get("latency_snapshots", 0)),
        min_sharpe_for_export=float(get("min_sharpe_for_export")) if get("min_sharpe_for_export") is not None else None,
        max_drawdown_pct_for_export=float(get("max_drawdown_pct_for_export")) if get("max_drawdown_pct_for_export") is not None else None,
        backtest_scenarios=_list_or_none(section.get("backtest_scenarios")),
        cv_folds=int(section["cv_folds"]) if section.get("cv_folds") is not None else None,
        calibrate=bool(section.get("calibrate", False)),
        per_symbol_backtest=bool(section.get("per_symbol_backtest", False)),
        feature_names_override=_list_or_none(section.get("feature_names")),
        feature_sets=_list_or_none(section.get("feature_sets")),
        window_length=int(section.get("window_length", 1)),
        output_dir=Path(get("output_dir", "models")),
        model_name=str(get("model_name", "model")),
        model_version=str(get("model_version")) if get("model_version") is not None else None,
        labeling_rule_doc=str(get("labeling_rule_doc", "Forward return over N snapshots; direction label (1 / -1) with threshold.")),
        write_data_manifest=bool(get("write_data_manifest", False)),
        include_data_checksums=bool(get("include_data_checksums", False)),
    )


def _position_size_mode(val: Any) -> str:
    """Return 'fixed' or 'fixed_fraction'; default 'fixed' for invalid values."""
    if val in ("fixed", "fixed_fraction"):
        return val
    return "fixed"


def _estimator_from_section(section: dict[str, Any], model_type: str) -> str:
    """Resolve estimator from TOML; default logistic for classifier, ridge for regressor."""
    raw = section.get("estimator")
    if raw is None:
        return "ridge" if model_type == "regressor" else "logistic"
    est = str(raw).strip().lower()
    if model_type == "classifier" and est in ("logistic", "random_forest", "mlp"):
        return est
    if model_type == "regressor" and est in ("ridge", "random_forest", "mlp"):
        return est
    if model_type == "regressor" and est == "logistic":
        return "ridge"  # alias
    raise ValueError(
        f"pipeline.estimator must be logistic|random_forest|mlp for classifier, "
        f"ridge|random_forest|mlp for regressor; got {raw!r}"
    )


def _hidden_layer_sizes(val: Any) -> tuple[int, ...]:
    """Parse hidden_layer_sizes from TOML list; default (64, 32)."""
    if val is None:
        return (64, 32)
    if isinstance(val, list) and len(val) > 0:
        return tuple(int(x) for x in val)
    return (64, 32)


def _list_or_none(val: Any) -> list[str] | None:
    """Convert TOML array to list of strings, or return None if not present/invalid."""
    if val is None:
        return None
    if isinstance(val, list):
        return [str(x) for x in val]
    return None
