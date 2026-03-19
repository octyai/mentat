"""Tests for research analysis module imports, instantiation, and registry."""

import pytest

duckdb = pytest.importorskip("duckdb", reason="research extra not installed")

from mentat.research.common.analysis import Analysis, AnalysisOutput


class TestAnalysisImports:
    """Verify all analysis classes import and instantiate correctly."""

    def test_import_maker_vs_taker_returns(self):
        from mentat.research.analysis.kalshi.maker_vs_taker_returns import MakerVsTakerReturnsAnalysis

        a = MakerVsTakerReturnsAnalysis()
        assert a.name == "maker_vs_taker_returns"
        assert isinstance(a, Analysis)

    def test_import_maker_taker_gap_over_time(self):
        from mentat.research.analysis.kalshi.maker_taker_gap_over_time import MakerTakerGapOverTimeAnalysis

        a = MakerTakerGapOverTimeAnalysis()
        assert a.name == "maker_taker_gap_over_time"

    def test_import_maker_returns_by_direction(self):
        from mentat.research.analysis.kalshi.maker_returns_by_direction import MakerReturnsByDirectionAnalysis

        a = MakerReturnsByDirectionAnalysis()
        assert a.name == "maker_returns_by_direction"

    def test_import_maker_taker_returns_by_category(self):
        from mentat.research.analysis.kalshi.maker_taker_returns_by_category import MakerTakerReturnsByCategoryAnalysis

        a = MakerTakerReturnsByCategoryAnalysis()
        assert a.name == "maker_taker_returns_by_category"

    def test_import_maker_win_rate_by_direction(self):
        from mentat.research.analysis.kalshi.maker_win_rate_by_direction import MakerWinRateByDirectionAnalysis

        a = MakerWinRateByDirectionAnalysis()
        assert a.name == "maker_win_rate_by_direction"

    def test_import_mispricing_by_price(self):
        from mentat.research.analysis.kalshi.mispricing_by_price import MispricingByPriceAnalysis

        a = MispricingByPriceAnalysis()
        assert a.name == "mispricing_by_price"

    def test_import_returns_by_hour(self):
        from mentat.research.analysis.kalshi.returns_by_hour import ReturnsByHourAnalysis

        a = ReturnsByHourAnalysis()
        assert a.name == "returns_by_hour"

    def test_import_trade_size_by_role(self):
        from mentat.research.analysis.kalshi.trade_size_by_role import TradeSizeByRoleAnalysis

        a = TradeSizeByRoleAnalysis()
        assert a.name == "trade_size_by_role"

    def test_import_volume_over_time(self):
        from mentat.research.analysis.kalshi.volume_over_time import VolumeOverTimeAnalysis

        a = VolumeOverTimeAnalysis()
        assert a.name == "volume_over_time"

    def test_import_vwap_by_hour(self):
        from mentat.research.analysis.kalshi.vwap_by_hour import VwapByHourAnalysis

        a = VwapByHourAnalysis()
        assert a.name == "vwap_by_hour"

    def test_import_yes_vs_no_by_price(self):
        from mentat.research.analysis.kalshi.yes_vs_no_by_price import YesVsNoByPriceAnalysis

        a = YesVsNoByPriceAnalysis()
        assert a.name == "yes_vs_no_by_price"

    def test_import_meta_stats(self):
        from mentat.research.analysis.kalshi.meta_stats import MetaStatsAnalysis

        a = MetaStatsAnalysis()
        assert a.name == "meta_stats"

    def test_import_longshot_volume_share(self):
        from mentat.research.analysis.kalshi.longshot_volume_share_over_time import LongshotVolumeShareOverTimeAnalysis

        a = LongshotVolumeShareOverTimeAnalysis()
        assert a.name == "longshot_volume_share_over_time"

    def test_import_calibration_deviation(self):
        from mentat.research.analysis.kalshi.calibration_deviation_over_time import CalibrationDeviationOverTimeAnalysis

        a = CalibrationDeviationOverTimeAnalysis()
        assert a.name == "calibration_deviation_over_time"

    def test_import_win_rate_by_trade_size(self):
        from mentat.research.analysis.kalshi.win_rate_by_trade_size import WinRateByTradeSizeAnalysis

        a = WinRateByTradeSizeAnalysis()
        assert a.name == "win_rate_by_trade_size"

    def test_import_polymarket_trades_over_time(self):
        from mentat.research.analysis.polymarket.trades_over_time import PolymarketTradesOverTimeAnalysis

        a = PolymarketTradesOverTimeAnalysis()
        assert a.name == "polymarket_trades_over_time"

    def test_import_polymarket_volume_over_time(self):
        from mentat.research.analysis.polymarket.volume_over_time import PolymarketVolumeOverTimeAnalysis

        a = PolymarketVolumeOverTimeAnalysis()
        assert a.name == "polymarket_volume_over_time"

    def test_import_polymarket_win_rate_by_price(self):
        from mentat.research.analysis.polymarket.win_rate_by_price import PolymarketWinRateByPriceAnalysis

        a = PolymarketWinRateByPriceAnalysis()
        assert a.name == "polymarket_win_rate_by_price"

    def test_import_animated_comparison(self):
        from mentat.research.analysis.comparison.win_rate_by_price_animated import WinRateByPriceAnimatedAnalysis

        a = WinRateByPriceAnimatedAnalysis()
        assert a.name == "win_rate_by_price_animated"


class TestAnalysisCustomDataDirs:
    """Verify custom data directory override works for all analyses."""

    def test_kalshi_custom_dirs(self):
        from mentat.research.analysis.kalshi.maker_vs_taker_returns import MakerVsTakerReturnsAnalysis
        from pathlib import Path

        a = MakerVsTakerReturnsAnalysis(trades_dir="/custom/trades", markets_dir="/custom/markets")
        assert a.trades_dir == Path("/custom/trades")
        assert a.markets_dir == Path("/custom/markets")

    def test_polymarket_custom_dirs(self):
        from mentat.research.analysis.polymarket.trades_over_time import PolymarketTradesOverTimeAnalysis
        from pathlib import Path

        a = PolymarketTradesOverTimeAnalysis(
            trades_dir="/custom/trades",
            legacy_trades_dir="/custom/legacy",
            blocks_dir="/custom/blocks",
        )
        assert a.trades_dir == Path("/custom/trades")
        assert a.legacy_trades_dir == Path("/custom/legacy")
        assert a.blocks_dir == Path("/custom/blocks")

    def test_comparison_custom_dirs(self):
        from mentat.research.analysis.comparison.win_rate_by_price_animated import WinRateByPriceAnimatedAnalysis
        from pathlib import Path

        a = WinRateByPriceAnimatedAnalysis(
            kalshi_trades_dir="/k/trades",
            polymarket_trades_dir="/p/trades",
        )
        assert a.kalshi_trades_dir == Path("/k/trades")
        assert a.polymarket_trades_dir == Path("/p/trades")


class TestAnalysisRegistry:
    """Verify the analysis registry discovers all analyses."""

    def test_discover_count(self):
        from mentat.research.analysis.registry import discover_and_register, ANALYSIS_REGISTRY

        ANALYSIS_REGISTRY.clear()
        count = discover_and_register()
        assert count >= 22  # 3 original + 15 new Kalshi + 3 Polymarket + 1 comparison

    def test_list_analyses(self):
        from mentat.research.analysis.registry import discover_and_register, list_analyses, ANALYSIS_REGISTRY

        ANALYSIS_REGISTRY.clear()
        discover_and_register()
        analyses = list_analyses()
        names = {a["name"] for a in analyses}

        # Verify key analyses are present
        assert "maker_vs_taker_returns" in names
        assert "maker_taker_gap_over_time" in names
        assert "mispricing_by_price" in names
        assert "returns_by_hour" in names
        assert "volume_over_time" in names
        assert "meta_stats" in names
        assert "polymarket_win_rate_by_price" in names
        assert "win_rate_by_price_animated" in names
        assert "calibration_deviation_over_time" in names
        assert "win_rate_by_trade_size" in names

    def test_get_analysis(self):
        from mentat.research.analysis.registry import discover_and_register, get_analysis, ANALYSIS_REGISTRY

        ANALYSIS_REGISTRY.clear()
        discover_and_register()
        a = get_analysis("maker_vs_taker_returns")
        assert a.name == "maker_vs_taker_returns"

    def test_get_analysis_with_kwargs(self):
        from mentat.research.analysis.registry import discover_and_register, get_analysis, ANALYSIS_REGISTRY

        ANALYSIS_REGISTRY.clear()
        discover_and_register()
        a = get_analysis("volume_over_time", trades_dir="/custom/trades")
        assert str(a.trades_dir) == "/custom/trades"

    def test_get_unknown_analysis_raises(self):
        from mentat.research.analysis.registry import get_analysis

        with pytest.raises(KeyError, match="Unknown analysis"):
            get_analysis("nonexistent_analysis_xyz")


class TestAnalysisOutput:
    """Verify AnalysisOutput dataclass."""

    def test_default_output(self):
        output = AnalysisOutput()
        assert output.figure is None
        assert output.data is None
        assert output.chart is None
        assert output.metadata is None

    def test_output_with_metadata(self):
        output = AnalysisOutput(metadata={"key": "value"})
        assert output.metadata["key"] == "value"


class TestPolymarketCalibrationMetrics:
    """Test calibration metric computation independently."""

    def test_compute_calibration_metrics(self):
        import pandas as pd
        from mentat.research.analysis.polymarket.win_rate_by_price import PolymarketWinRateByPriceAnalysis

        a = PolymarketWinRateByPriceAnalysis()
        # Perfect calibration: at price 50, 50% win rate
        df = pd.DataFrame({
            "price": [50],
            "total_trades": [1000],
            "wins": [500],
            "win_rate": [50.0],
        })
        metrics = a._compute_calibration_metrics(df)
        assert metrics["total_trades"] == 1000
        assert metrics["brier_score"] == pytest.approx(0.25, abs=0.001)
        assert metrics["ece"] == pytest.approx(0.0, abs=0.001)

    def test_compute_calibration_metrics_biased(self):
        import pandas as pd
        from mentat.research.analysis.polymarket.win_rate_by_price import PolymarketWinRateByPriceAnalysis

        a = PolymarketWinRateByPriceAnalysis()
        # Miscalibrated: price 50 but 60% win rate
        df = pd.DataFrame({
            "price": [50],
            "total_trades": [1000],
            "wins": [600],
            "win_rate": [60.0],
        })
        metrics = a._compute_calibration_metrics(df)
        assert metrics["ece"] == pytest.approx(0.1, abs=0.001)  # |0.6 - 0.5| = 0.1
