# Tests for TOML config loader.

import pytest
from pathlib import Path

from mentat.pipeline import PipelineConfig
from mentat.pipeline.config_loader import load_config


def test_load_config_minimal(tmp_path: pytest.TempPathFactory) -> None:
    """Minimal config: only data_path required."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data/snapshots.parquet"
""")
    config = load_config(cfg_path)
    assert config.data_path == tmp_path / "data" / "snapshots.parquet"
    assert config.train_ratio == 0.7
    assert config.model_name == "model"


def test_load_config_with_overrides(tmp_path: pytest.TempPathFactory) -> None:
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "foo.parquet"
output_dir = "out"
model_name = "m1"
min_train = 50
min_sharpe_for_export = 0.5
""")
    config = load_config(cfg_path)
    assert config.data_path == tmp_path / "foo.parquet"
    assert config.output_dir == Path("out")
    assert config.model_name == "m1"
    assert config.min_train == 50
    assert config.min_sharpe_for_export == 0.5


def test_load_config_latency_snapshots(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set latency_snapshots for backtest fill delay."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
latency_snapshots = 1
""")
    config = load_config(cfg_path)
    assert config.latency_snapshots == 1


def test_load_config_min_samples_per_class(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set min_samples_per_class for labeling quality check."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
min_samples_per_class = 20
""")
    config = load_config(cfg_path)
    assert config.min_samples_per_class == 20


def test_load_config_backtest_slippage_and_equity(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set slippage_ticks and starting_equity for backtest."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
slippage_ticks = 5.0
starting_equity = 50_000.0
""")
    config = load_config(cfg_path)
    assert config.slippage_ticks == 5.0
    assert config.starting_equity == 50_000.0


def test_load_config_feature_names(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set feature_names as array for feature subset."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
feature_names = ["imbalance", "spread_pct"]
""")
    config = load_config(cfg_path)
    assert config.feature_names_override == ["imbalance", "spread_pct"]


def test_load_config_feature_sets(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set feature_sets as array; pipeline resolves to ordered feature list."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
feature_sets = ["imbalance", "spread"]
""")
    config = load_config(cfg_path)
    assert config.feature_sets == ["imbalance", "spread"]


def test_load_config_model_type_and_alpha(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set model_type regressor and alpha for Ridge."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
model_type = "regressor"
alpha = 0.5
""")
    config = load_config(cfg_path)
    assert config.model_type == "regressor"
    assert config.alpha == 0.5


def test_load_config_invalid_model_type(tmp_path: pytest.TempPathFactory) -> None:
    """Config with model_type other than classifier/regressor raises."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
model_type = "forest"
""")
    with pytest.raises(ValueError, match="model_type"):
        load_config(cfg_path)


def test_load_config_cv_folds(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set cv_folds for walk-forward cross-validation reporting."""
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_path = "data.parquet"
cv_folds = 5
""")
    config = load_config(cfg_path)
    assert config.cv_folds == 5


def test_load_config_data_paths(tmp_path: pytest.TempPathFactory) -> None:
    """Config can set data_paths for multi-symbol run; data_path becomes first path."""
    (tmp_path / "a").mkdir(exist_ok=True)
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
data_paths = ["a/btc.parquet", "a/eth.parquet"]
output_dir = "out"
""")
    config = load_config(cfg_path)
    assert config.data_paths is not None
    assert len(config.data_paths) == 2
    assert config.data_path == config.data_paths[0]
    assert config.data_paths[0] == tmp_path / "a" / "btc.parquet"
    assert config.data_paths[1] == tmp_path / "a" / "eth.parquet"


def test_load_config_missing_data_path(tmp_path: pytest.TempPathFactory) -> None:
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text("""
[pipeline]
output_dir = "models"
""")
    with pytest.raises(ValueError, match="data_path"):
        load_config(cfg_path)
