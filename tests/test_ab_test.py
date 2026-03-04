# Tests for Model A/B Testing (Phase 4 Step 1).

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest


# ── Statistical utilities tests ──

class TestStatTestResult:
    def test_to_dict(self):
        from mentat.backtest.ab_stats import StatTestResult
        r = StatTestResult(test_name="t", statistic=1.5, p_value=0.03, significant=True, effect_size=0.5, ci_lower=0.1, ci_upper=0.9)
        d = r.to_dict()
        assert d["test_name"] == "t"
        assert d["significant"] is True
        assert d["effect_size"] == 0.5

    def test_to_dict_none_fields(self):
        from mentat.backtest.ab_stats import StatTestResult
        r = StatTestResult(test_name="t", statistic=0.0, p_value=1.0, significant=False)
        d = r.to_dict()
        assert d["effect_size"] is None
        assert d["ci_lower"] is None


class TestPairedTtest:
    def test_identical_arrays(self):
        from mentat.backtest.ab_stats import paired_ttest
        a = [1.0, 2.0, 3.0, 4.0, 5.0]
        r = paired_ttest(a, a)
        assert r.p_value >= 0.99  # no difference
        assert r.significant is False

    def test_different_arrays(self):
        from mentat.backtest.ab_stats import paired_ttest
        np.random.seed(42)
        a = np.random.normal(10, 1, 100).tolist()
        b = np.random.normal(5, 1, 100).tolist()
        r = paired_ttest(a, b)
        assert r.significant is True
        assert r.p_value < 0.05

    def test_small_sample(self):
        from mentat.backtest.ab_stats import paired_ttest
        r = paired_ttest([1.0], [2.0])
        assert r.significant is False
        assert r.p_value == 1.0

    def test_returns_n_pairs(self):
        from mentat.backtest.ab_stats import paired_ttest
        r = paired_ttest([1, 2, 3], [4, 5, 6])
        assert r.extra["n_pairs"] == 3

    def test_unequal_lengths_truncates(self):
        from mentat.backtest.ab_stats import paired_ttest
        r = paired_ttest([1, 2, 3, 4, 5], [10, 20, 30])
        assert r.extra["n_pairs"] == 3


class TestBootstrapCI:
    def test_significant_difference(self):
        from mentat.backtest.ab_stats import bootstrap_ci
        np.random.seed(42)
        a = np.random.normal(10, 1, 50).tolist()
        b = np.random.normal(5, 1, 50).tolist()
        r = bootstrap_ci(a, b, n_bootstrap=5000, seed=42)
        assert r.significant is True
        assert r.ci_lower is not None and r.ci_lower > 0

    def test_no_difference(self):
        from mentat.backtest.ab_stats import bootstrap_ci
        a = [1.0, 2.0, 3.0, 4.0, 5.0]
        r = bootstrap_ci(a, a, n_bootstrap=1000, seed=42)
        assert r.significant is False

    def test_small_sample(self):
        from mentat.backtest.ab_stats import bootstrap_ci
        r = bootstrap_ci([1.0], [2.0])
        assert r.significant is False

    def test_ci_bounds_present(self):
        from mentat.backtest.ab_stats import bootstrap_ci
        r = bootstrap_ci([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], n_bootstrap=1000, seed=42)
        assert r.ci_lower is not None
        assert r.ci_upper is not None
        assert r.ci_lower <= r.ci_upper


class TestCohensD:
    def test_zero_difference(self):
        from mentat.backtest.ab_stats import cohens_d
        assert cohens_d([1, 2, 3], [1, 2, 3]) == 0.0

    def test_large_effect(self):
        from mentat.backtest.ab_stats import cohens_d
        a = [10.0, 11.0, 12.0, 13.0, 14.0]
        b = [1.0, 2.0, 3.0, 4.0, 5.0]
        d = cohens_d(a, b)
        assert d > 0.8  # large effect

    def test_small_sample(self):
        from mentat.backtest.ab_stats import cohens_d
        assert cohens_d([1.0], [2.0]) == 0.0


class TestComputeStatTest:
    def test_dispatch_paired_ttest(self):
        from mentat.backtest.ab_stats import compute_stat_test
        r = compute_stat_test([1, 2, 3], [4, 5, 6], method="paired_ttest")
        assert r.test_name == "paired_ttest"
        assert r.effect_size is not None

    def test_dispatch_bootstrap(self):
        from mentat.backtest.ab_stats import compute_stat_test
        r = compute_stat_test([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], method="bootstrap_ci", n_bootstrap=500, seed=42)
        assert r.test_name == "bootstrap_ci"

    def test_unknown_method(self):
        from mentat.backtest.ab_stats import compute_stat_test
        with pytest.raises(ValueError, match="Unknown"):
            compute_stat_test([1], [2], method="unknown")


# ── A/B Test Config and Dataclass tests ──

class TestABTestConfig:
    def test_defaults(self):
        from mentat.backtest.ab_test import ABTestConfig
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        assert cfg.stat_method == "paired_ttest"
        assert cfg.alpha == 0.05
        assert cfg.promotion_policy == "all"
        assert "net_pnl" in cfg.metrics

    def test_to_dict(self):
        from mentat.backtest.ab_test import ABTestConfig
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2", promotion_policy="any")
        d = cfg.to_dict()
        assert d["champion_id"] == "v1"
        assert d["promotion_policy"] == "any"

    def test_custom_metrics(self):
        from mentat.backtest.ab_test import ABTestConfig
        cfg = ABTestConfig(champion_id="a", challenger_id="b", metrics=["sharpe_ratio"])
        assert cfg.metrics == ["sharpe_ratio"]


class TestModelMetrics:
    def test_to_dict(self):
        from mentat.backtest.ab_test import ModelMetrics
        from mentat.backtest.runner import BacktestResult
        br = BacktestResult(
            total_pnl=100, total_fees=10, net_pnl=90,
            max_drawdown=20, num_trades=50, win_rate=0.6,
            sharpe_ratio=1.5, sortino_ratio=2.0, final_equity=100090,
        )
        mm = ModelMetrics(model_id="v1", backtest_result=br, trade_pnls=[1.0, -0.5, 2.0])
        d = mm.to_dict()
        assert d["model_id"] == "v1"
        assert d["net_pnl"] == 90
        assert d["n_trade_pnls"] == 3


class TestABTestResult:
    def _make_result(self):
        from mentat.backtest.ab_test import ABTestConfig, ABTestResult, ModelMetrics
        from mentat.backtest.ab_stats import StatTestResult
        from mentat.backtest.runner import BacktestResult
        br = BacktestResult(
            total_pnl=100, total_fees=10, net_pnl=90,
            max_drawdown=20, num_trades=50, win_rate=0.6,
            sharpe_ratio=1.5, sortino_ratio=2.0, final_equity=100090,
        )
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        champ = ModelMetrics(model_id="v1", backtest_result=br, trade_pnls=[1.0])
        chall = ModelMetrics(model_id="v2", backtest_result=br, trade_pnls=[2.0])
        sr = StatTestResult(test_name="paired_ttest", statistic=1.0, p_value=0.04, significant=True)
        return ABTestResult(
            test_id="test-1", config=cfg,
            champion_metrics=champ, challenger_metrics=chall,
            stat_results={"net_pnl": sr}, metric_deltas={"net_pnl": 10.0},
            recommendation="promote_challenger",
        )

    def test_to_dict(self):
        r = self._make_result()
        d = r.to_dict()
        assert d["test_id"] == "test-1"
        assert d["recommendation"] == "promote_challenger"
        assert "net_pnl" in d["stat_results"]
        assert "net_pnl" in d["metric_deltas"]

    def test_recommendation_field(self):
        r = self._make_result()
        assert r.recommendation in ("promote_challenger", "keep_champion", "inconclusive")


# ── run_ab_test tests ──

def _make_dummy_df(n: int = 200) -> pd.DataFrame:
    """Create a minimal DataFrame for backtesting."""
    np.random.seed(42)
    timestamps = list(range(n))
    bid_prices = [[100.0 - np.random.uniform(0, 1)] for _ in range(n)]
    bid_qtys = [[10.0] for _ in range(n)]
    ask_prices = [[100.0 + np.random.uniform(0, 1)] for _ in range(n)]
    ask_qtys = [[10.0] for _ in range(n)]
    return pd.DataFrame({
        "timestamp": timestamps,
        "bid_prices": bid_prices,
        "bid_qtys": bid_qtys,
        "ask_prices": ask_prices,
        "ask_qtys": ask_qtys,
    })


class _DummyModel:
    """A model that always predicts a fixed score."""
    def __init__(self, score: float = 0.5):
        self._score = score
    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.full(X.shape[0], self._score)


class TestRunABTest:
    def test_basic_run(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        champ = _DummyModel(0.5)
        chall = _DummyModel(0.8)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        result = run_ab_test(df, champ, chall, cfg, test_id="test-basic")
        assert result.test_id == "test-basic"
        assert result.recommendation in ("promote_challenger", "keep_champion", "inconclusive")

    def test_identical_models_inconclusive(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        model = _DummyModel(0.5)
        cfg = ABTestConfig(champion_id="same", challenger_id="same")
        result = run_ab_test(df, model, model, cfg)
        # Same model on same data = inconclusive or keep_champion
        assert result.recommendation in ("inconclusive", "keep_champion")

    def test_metric_deltas_present(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2", metrics=["net_pnl", "sharpe_ratio"])
        result = run_ab_test(df, _DummyModel(0.5), _DummyModel(0.8), cfg)
        assert "net_pnl" in result.metric_deltas
        assert "sharpe_ratio" in result.metric_deltas

    def test_bootstrap_method(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2", stat_method="bootstrap_ci", n_bootstrap=500)
        result = run_ab_test(df, _DummyModel(0.5), _DummyModel(0.8), cfg)
        if "net_pnl" in result.stat_results:
            assert result.stat_results["net_pnl"].test_name == "bootstrap_ci"

    def test_promotion_policy_any(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2", promotion_policy="any")
        result = run_ab_test(df, _DummyModel(0.3), _DummyModel(0.8), cfg)
        assert result.recommendation in ("promote_challenger", "keep_champion", "inconclusive")

    def test_summary_populated(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        result = run_ab_test(df, _DummyModel(0.5), _DummyModel(0.8), cfg)
        assert "v1" in result.summary
        assert "v2" in result.summary

    def test_max_drawdown_delta_inverted(self):
        from mentat.backtest.ab_test import _compute_metric_delta
        # Lower drawdown is better; delta should be positive when challenger is lower
        d = _compute_metric_delta(100.0, 50.0, "max_drawdown")
        assert d > 0  # challenger (50) < champion (100) = better

    def test_to_dict_roundtrip(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        result = run_ab_test(df, _DummyModel(0.5), _DummyModel(0.8), cfg)
        d = result.to_dict()
        assert isinstance(d, dict)
        assert "champion" in d
        assert "challenger" in d
        assert "stat_results" in d

    def test_custom_predict_fn(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(50)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        def always_buy(X):
            return np.ones(X.shape[0])
        def always_sell(X):
            return -np.ones(X.shape[0])
        result = run_ab_test(
            df, None, None, cfg,
            champion_predict_fn=always_buy,
            challenger_predict_fn=always_sell,
        )
        assert result.recommendation in ("promote_challenger", "keep_champion", "inconclusive")

    def test_no_trades_handled(self):
        from mentat.backtest.ab_test import ABTestConfig, run_ab_test
        df = _make_dummy_df(10)
        cfg = ABTestConfig(champion_id="v1", challenger_id="v2")
        # Model that produces no signal
        result = run_ab_test(df, _DummyModel(0.0), _DummyModel(0.0), cfg)
        # Should not crash
        assert result.recommendation in ("promote_challenger", "keep_champion", "inconclusive")


# ── A/B Registry tests ──

class TestABTestRegistry:
    def test_save_and_get(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        reg = ABTestRegistry(tmp_path / "ab_tests")
        data = {"test_id": "t1", "recommendation": "promote_challenger"}
        reg.save("t1", data)
        assert reg.get("t1") == data

    def test_scan(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        ab_dir = tmp_path / "ab_tests"
        ab_dir.mkdir()
        (ab_dir / "t1.json").write_text(json.dumps({"test_id": "t1"}))
        (ab_dir / "t2.json").write_text(json.dumps({"test_id": "t2"}))
        reg = ABTestRegistry(ab_dir)
        assert reg.scan() == 2

    def test_list(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        reg = ABTestRegistry(tmp_path / "ab_tests")
        reg.save("t1", {"test_id": "t1"})
        reg.save("t2", {"test_id": "t2"})
        items = reg.list()
        assert len(items) == 2

    def test_delete(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        reg = ABTestRegistry(tmp_path / "ab_tests")
        reg.save("t1", {"test_id": "t1"})
        assert reg.delete("t1") is True
        assert reg.get("t1") is None
        assert reg.delete("nonexistent") is False

    def test_list_empty(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        reg = ABTestRegistry(tmp_path / "ab_tests")
        assert reg.list() == []

    def test_scan_empty_dir(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        reg = ABTestRegistry(tmp_path / "nonexistent")
        assert reg.scan() == 0

    def test_scan_skips_invalid_json(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        ab_dir = tmp_path / "ab_tests"
        ab_dir.mkdir()
        (ab_dir / "bad.json").write_text("not json")
        (ab_dir / "good.json").write_text(json.dumps({"test_id": "good"}))
        reg = ABTestRegistry(ab_dir)
        assert reg.scan() == 1

    def test_list_with_limit_offset(self, tmp_path: Path):
        from mentat.inference.ab_registry import ABTestRegistry
        reg = ABTestRegistry(tmp_path / "ab_tests")
        for i in range(5):
            reg.save(f"t{i}", {"test_id": f"t{i}"})
        assert len(reg.list(limit=2)) == 2
        assert len(reg.list(limit=10, offset=3)) == 2


# ── Strategy Registry ab_role tests ──

class TestStrategyRegistryABRole:
    def _make_strategy_dir(self, tmp_path: Path, name: str, status: str = "draft") -> Path:
        d = tmp_path / name
        d.mkdir()
        spec = {"name": name, "version": "1.0.0", "status": status, "compatibility_version": "1", "rules": []}
        (d / "strategy_spec.json").write_text(json.dumps(spec))
        bundle = {"bundle_type": "strategy_artifact", "name": name, "created_at": "2026-01-01T00:00:00Z", "files": []}
        (d / "bundle.json").write_text(json.dumps(bundle))
        (d / "report.md").write_text("# Report")
        (d / "feature_mapping.json").write_text(json.dumps({"strategy_name": name, "feature_names": [], "feature_indices": {}, "normalization": {}, "compatibility_version": "1"}))
        return d

    def test_set_ab_role_champion(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_a")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        entry = reg.set_ab_role("strat_a", "champion")
        assert entry["ab_role"] == "champion"
        # Verify persisted
        spec = json.loads((tmp_path / "strat_a" / "strategy_spec.json").read_text())
        assert spec["ab_role"] == "champion"

    def test_set_ab_role_none_removes(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_b")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        reg.set_ab_role("strat_b", "champion")
        reg.set_ab_role("strat_b", "none")
        entry = reg.get("strat_b")
        assert entry["ab_role"] is None

    def test_set_ab_role_invalid(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_c")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        with pytest.raises(ValueError, match="Invalid ab_role"):
            reg.set_ab_role("strat_c", "invalid_role")

    def test_set_ab_role_not_found(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        with pytest.raises(ValueError, match="not found"):
            reg.set_ab_role("nonexistent", "champion")

    def test_list_by_role(self, tmp_path: Path):
        from mentat.inference.registry import StrategyRegistry
        self._make_strategy_dir(tmp_path, "strat_x")
        self._make_strategy_dir(tmp_path, "strat_y")
        reg = StrategyRegistry(tmp_path)
        reg.scan()
        reg.set_ab_role("strat_x", "champion")
        reg.set_ab_role("strat_y", "challenger")
        champions = reg.list_by_role("champion")
        assert len(champions) == 1
        assert champions[0]["id"] == "strat_x"
        challengers = reg.list_by_role("challenger")
        assert len(challengers) == 1


# ── BundleType tests ──

class TestABTestBundleType:
    def test_ab_test_in_bundle_type(self):
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        assert BundleType.AB_TEST.value == "ab_test"
        assert "ab_test_result.json" in REQUIRED_FILES[BundleType.AB_TEST]
