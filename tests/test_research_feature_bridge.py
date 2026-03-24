"""Tests for the research feature bridge and calibration bridge.

Covers:
- Feature extraction from analysis outputs
- Feature registration and publishing to FeatureRegistry
- Calibration curve construction and probability adjustment
- API endpoints for research features and calibration
"""

import numpy as np
import pandas as pd
import pytest
from unittest.mock import MagicMock, patch

from mentat.research.feature_bridge import (
    RESEARCH_FEATURE_SPECS,
    FeatureSpec,
    _extract_value,
    register_research_features,
    publish_analysis_features,
    create_research_feature_set,
)
from mentat.research.calibration_bridge import (
    CalibrationCurve,
    adjust_fair_probability,
    get_calibration_curve,
    set_calibration_curve,
    reset_calibration_curves,
)


class TestFeatureSpecCoverage:
    """Verify feature specs are defined for key analyses."""

    def test_polymarket_calibration_specs(self):
        specs = RESEARCH_FEATURE_SPECS["polymarket_win_rate_by_price"]
        names = {s.name for s in specs}
        assert "research.polymarket.brier_score" in names
        assert "research.polymarket.ece" in names
        assert "research.polymarket.log_loss" in names

    def test_mispricing_specs(self):
        specs = RESEARCH_FEATURE_SPECS["mispricing_by_price"]
        names = {s.name for s in specs}
        assert "research.kalshi.mean_taker_mispricing_pct" in names
        assert "research.kalshi.mean_maker_mispricing_pct" in names

    def test_maker_taker_specs(self):
        specs = RESEARCH_FEATURE_SPECS["maker_vs_taker_returns"]
        names = {s.name for s in specs}
        assert "research.kalshi.maker_mean_excess" in names
        assert "research.kalshi.taker_mean_excess" in names

    def test_all_specs_have_valid_entity_ids(self):
        for specs in RESEARCH_FEATURE_SPECS.values():
            for spec in specs:
                assert spec.entity_id in ("kalshi", "polymarket")

    def test_total_spec_count(self):
        total = sum(len(specs) for specs in RESEARCH_FEATURE_SPECS.values())
        assert total >= 20


class TestFeatureExtraction:
    """Test value extraction from AnalysisOutput."""

    def test_extract_metadata_value(self):
        output = MagicMock()
        output.metadata = {"brier_score": 0.245, "ece": 0.03}
        spec = FeatureSpec("test", "desc", "metadata.brier_score", "polymarket")
        assert _extract_value(spec, output) == 0.245

    def test_extract_metadata_missing_key(self):
        output = MagicMock()
        output.metadata = {"other": 1.0}
        spec = FeatureSpec("test", "desc", "metadata.missing_key", "kalshi")
        assert _extract_value(spec, output) is None

    def test_extract_metadata_none(self):
        output = MagicMock()
        output.metadata = None
        spec = FeatureSpec("test", "desc", "metadata.brier_score", "kalshi")
        assert _extract_value(spec, output) is None

    def test_extract_data_mean(self):
        output = MagicMock()
        output.data = pd.DataFrame({"excess": [0.1, 0.2, 0.3]})
        spec = FeatureSpec("test", "desc", "data.mean(excess)", "kalshi")
        result = _extract_value(spec, output)
        assert result == pytest.approx(0.2, abs=0.001)

    def test_extract_data_sum(self):
        output = MagicMock()
        output.data = pd.DataFrame({"pnl": [10.0, -5.0, 3.0]})
        spec = FeatureSpec("test", "desc", "data.sum(pnl)", "kalshi")
        assert _extract_value(spec, output) == pytest.approx(8.0)

    def test_extract_data_max(self):
        output = MagicMock()
        output.data = pd.DataFrame({"excess_return": [0.01, 0.05, 0.02]})
        spec = FeatureSpec("test", "desc", "data.max(excess_return)", "kalshi")
        assert _extract_value(spec, output) == pytest.approx(0.05)

    def test_extract_data_min(self):
        output = MagicMock()
        output.data = pd.DataFrame({"excess_return": [0.01, -0.05, 0.02]})
        spec = FeatureSpec("test", "desc", "data.min(excess_return)", "kalshi")
        assert _extract_value(spec, output) == pytest.approx(-0.05)

    def test_extract_data_last(self):
        output = MagicMock()
        output.data = pd.DataFrame({"volume_usd": [1000, 2000, 3000]})
        spec = FeatureSpec("test", "desc", "data.last(volume_usd)", "polymarket")
        assert _extract_value(spec, output) == pytest.approx(3000.0)

    def test_extract_data_first(self):
        output = MagicMock()
        output.data = pd.DataFrame({"total_trades": [50000, 60000]})
        spec = FeatureSpec("test", "desc", "data.first(total_trades)", "kalshi")
        assert _extract_value(spec, output) == pytest.approx(50000.0)

    def test_extract_data_empty_df(self):
        output = MagicMock()
        output.data = pd.DataFrame()
        spec = FeatureSpec("test", "desc", "data.mean(price)", "kalshi")
        assert _extract_value(spec, output) is None

    def test_extract_data_missing_column(self):
        output = MagicMock()
        output.data = pd.DataFrame({"other_col": [1, 2, 3]})
        spec = FeatureSpec("test", "desc", "data.mean(nonexistent)", "kalshi")
        assert _extract_value(spec, output) is None

    def test_extract_calibration_bias_derived(self):
        """Test calibration_bias virtual column from win_rate - price."""
        output = MagicMock()
        output.data = pd.DataFrame({"price": [20, 50, 80], "win_rate": [22, 48, 79]})
        spec = FeatureSpec("test", "desc", "data.mean(calibration_bias)", "kalshi")
        result = _extract_value(spec, output)
        # (22-20 + 48-50 + 79-80) / 3 = (2 + -2 + -1) / 3 = -0.333
        assert result == pytest.approx(-1.0 / 3, abs=0.01)


class TestFeatureRegistration:
    """Test registering research features in the registry."""

    def test_register_all_features(self):
        mock_registry = MagicMock()
        mock_registry.get_feature.return_value = None  # All new

        count = register_research_features(mock_registry)
        assert count >= 20
        assert mock_registry.register_feature.call_count >= 20

    def test_register_skips_existing(self):
        mock_registry = MagicMock()
        mock_registry.get_feature.return_value = {"feature_id": "existing"}  # Already exists

        count = register_research_features(mock_registry)
        assert count == 0
        mock_registry.register_feature.assert_not_called()


class TestPublishAnalysisFeatures:
    """Test publishing analysis output values to the feature store."""

    def test_publish_polymarket_calibration(self):
        output = MagicMock()
        output.metadata = {
            "brier_score": 0.245,
            "log_loss": 0.693,
            "ece": 0.031,
            "total_trades": 500000,
        }
        output.data = pd.DataFrame({"price": [50], "win_rate": [48.0]})

        mock_registry = MagicMock()
        mock_registry.get_feature.return_value = {"feature_id": "feat-123"}
        mock_retrieval = MagicMock()

        result = publish_analysis_features(
            "polymarket_win_rate_by_price",
            output,
            mock_registry,
            mock_retrieval,
        )

        assert result["published"] == 4  # brier, log_loss, ece, total_trades
        assert mock_retrieval.store_values.call_count == 4

    def test_publish_with_lineage(self):
        output = MagicMock()
        output.metadata = {"brier_score": 0.25}
        output.data = None

        mock_registry = MagicMock()
        mock_registry.get_feature.return_value = {"feature_id": "feat-456"}
        mock_retrieval = MagicMock()
        mock_lineage = MagicMock()

        result = publish_analysis_features(
            "polymarket_win_rate_by_price",
            output,
            mock_registry,
            mock_retrieval,
            lineage=mock_lineage,
        )

        # Should record lineage for each published feature
        assert mock_lineage.record_lineage.call_count == result["published"]

    def test_publish_unknown_analysis(self):
        result = publish_analysis_features(
            "unknown_analysis", MagicMock(), MagicMock(), MagicMock()
        )
        assert result["published"] == 0
        assert result["reason"] == "no feature specs"

    def test_publish_auto_registers_missing_feature(self):
        output = MagicMock()
        output.metadata = {"brier_score": 0.25}
        output.data = None

        mock_registry = MagicMock()
        mock_registry.get_feature.return_value = None  # Not registered
        mock_registry.register_feature.return_value = {"feature_id": "new-feat"}
        mock_retrieval = MagicMock()

        result = publish_analysis_features(
            "polymarket_win_rate_by_price",
            output,
            mock_registry,
            mock_retrieval,
        )

        assert result["published"] >= 1
        mock_registry.register_feature.assert_called()


class TestCreateFeatureSet:
    """Test creating a feature set for research features."""

    def test_create_feature_set(self):
        mock_registry = MagicMock()
        mock_registry.get_feature_set.return_value = None  # New
        mock_registry.create_feature_set.return_value = {"set_id": "set-1", "name": "research_analysis_v1"}

        result = create_research_feature_set(mock_registry)
        assert result["name"] == "research_analysis_v1"
        mock_registry.create_feature_set.assert_called_once()

    def test_create_feature_set_idempotent(self):
        mock_registry = MagicMock()
        mock_registry.get_feature_set.return_value = {"set_id": "existing", "name": "research_analysis_v1"}

        result = create_research_feature_set(mock_registry)
        assert result["set_id"] == "existing"
        mock_registry.create_feature_set.assert_not_called()


class TestCalibrationCurve:
    """Test calibration curve construction and probability adjustment."""

    @pytest.fixture(autouse=True)
    def _reset(self):
        reset_calibration_curves()
        yield
        reset_calibration_curves()

    def _make_curve(self) -> CalibrationCurve:
        """Create a sample calibration curve with slight under-pricing at extremes."""
        prices = np.arange(5, 96, 5, dtype=float)
        # Slight S-curve distortion: extremes are more certain than market implies
        actual_rates = prices + 2 * np.sin(np.pi * prices / 100)
        trades = np.full_like(prices, 5000)
        return CalibrationCurve(
            venue="test",
            prices=prices,
            actual_win_rates=actual_rates,
            total_trades=trades,
            brier_score=0.245,
            ece=0.03,
        )

    def test_from_analysis_output(self):
        output = MagicMock()
        output.data = pd.DataFrame({
            "price": [10, 20, 30, 40, 50],
            "win_rate": [12, 21, 29, 41, 49],
            "total_trades": [1000, 2000, 3000, 4000, 5000],
        })
        output.metadata = {"brier_score": 0.245, "ece": 0.03}

        curve = CalibrationCurve.from_analysis_output(output, "polymarket")
        assert curve is not None
        assert curve.venue == "polymarket"
        assert len(curve.prices) == 5
        assert curve.brier_score == 0.245

    def test_from_analysis_output_missing_columns(self):
        output = MagicMock()
        output.data = pd.DataFrame({"volume": [100]})  # No price/win_rate
        output.metadata = None

        curve = CalibrationCurve.from_analysis_output(output, "kalshi")
        assert curve is None

    def test_from_analysis_output_empty_data(self):
        output = MagicMock()
        output.data = pd.DataFrame()
        output.metadata = None

        curve = CalibrationCurve.from_analysis_output(output, "kalshi")
        assert curve is None

    def test_adjust_exact_match(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([50.0]),
            actual_win_rates=np.array([55.0]),
            total_trades=np.array([10000]),
        )
        # blend_weight=1.0 should return pure empirical
        adjusted = curve.adjust_probability(50.0, blend_weight=1.0)
        assert adjusted == pytest.approx(0.55, abs=0.01)

    def test_adjust_pure_market(self):
        curve = self._make_curve()
        # blend_weight=0.0 should return pure market
        adjusted = curve.adjust_probability(50.0, blend_weight=0.0)
        assert adjusted == pytest.approx(0.50, abs=0.01)

    def test_adjust_blended(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([50.0]),
            actual_win_rates=np.array([60.0]),  # 10pp bias
            total_trades=np.array([10000]),
        )
        # blend_weight=0.5: 0.5 * 0.5 + 0.5 * 0.6 = 0.55
        adjusted = curve.adjust_probability(50.0, blend_weight=0.5)
        assert adjusted == pytest.approx(0.55, abs=0.01)

    def test_adjust_interpolated(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([40.0, 60.0]),
            actual_win_rates=np.array([42.0, 58.0]),
            total_trades=np.array([10000, 10000]),
        )
        # Price 50 should interpolate between 42 and 58 (equidistant → avg = 50)
        adjusted = curve.adjust_probability(50.0, blend_weight=1.0)
        assert adjusted == pytest.approx(0.50, abs=0.02)

    def test_adjust_min_trades_filter(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([50.0]),
            actual_win_rates=np.array([80.0]),
            total_trades=np.array([5]),  # Too few trades
        )
        # Should return raw market prob since min_trades=100 by default
        adjusted = curve.adjust_probability(50.0)
        assert adjusted == pytest.approx(0.50, abs=0.01)

    def test_adjust_bounds(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([99.0]),
            actual_win_rates=np.array([100.0]),
            total_trades=np.array([10000]),
        )
        adjusted = curve.adjust_probability(99.0, blend_weight=1.0)
        assert 0.001 <= adjusted <= 0.999

    def test_calibration_bias_at(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([50.0]),
            actual_win_rates=np.array([55.0]),
            total_trades=np.array([10000]),
        )
        bias = curve.calibration_bias_at(50.0)
        assert bias == pytest.approx(5.0, abs=0.01)  # 55-50 = 5pp

    def test_to_dict(self):
        curve = self._make_curve()
        d = curve.to_dict()
        assert d["venue"] == "test"
        assert d["brier_score"] == 0.245
        assert d["n_price_levels"] > 0

    def test_singleton_cache(self):
        curve = self._make_curve()
        set_calibration_curve("test_venue", curve)
        retrieved = get_calibration_curve("test_venue")
        assert retrieved is curve

    def test_singleton_cache_miss(self):
        assert get_calibration_curve("nonexistent") is None

    def test_adjust_fair_probability_function(self):
        curve = CalibrationCurve(
            venue="test",
            prices=np.array([50.0]),
            actual_win_rates=np.array([55.0]),
            total_trades=np.array([10000]),
        )
        set_calibration_curve("test_venue", curve)
        result = adjust_fair_probability("test_venue", 50.0, blend_weight=0.5)
        assert result is not None
        assert 0.50 < result < 0.60

    def test_adjust_fair_probability_no_curve(self):
        assert adjust_fair_probability("missing_venue", 50.0) is None


class TestResearchAPIEndpoints:
    """Test new research feature/calibration API endpoints."""

    @pytest.fixture
    def client(self):
        import mentat.api.singletons as _singletons
        from mentat.api.app import app
        from fastapi.testclient import TestClient
        from mentat.feature_store.db import FeatureStoreDB
        from mentat.feature_store.registry import FeatureRegistry
        from tests.test_feature_store import _FSMockBackend
        # Inject mock-backed feature store and registry singletons
        if hasattr(_singletons._get_feature_store_db, "_instance"):
            del _singletons._get_feature_store_db._instance
        if hasattr(_singletons._get_feature_registry, "_instance"):
            del _singletons._get_feature_registry._instance
        mock_fs_db = FeatureStoreDB(_FSMockBackend())
        _singletons._get_feature_store_db._instance = mock_fs_db  # type: ignore[attr-defined]
        _singletons._get_feature_registry._instance = FeatureRegistry(mock_fs_db)  # type: ignore[attr-defined]
        return TestClient(app, raise_server_exceptions=False)

    def test_research_features_list(self, client):
        resp = client.get("/api/research/features")
        assert resp.status_code == 200
        data = resp.json()
        assert "features" in data
        assert data["count"] >= 20
        # Verify structure
        for feat in data["features"]:
            assert "name" in feat
            assert "description" in feat
            assert "analysis" in feat
            assert "entity_id" in feat

    def test_research_features_register(self, client):
        resp = client.post("/api/research/features/register")
        assert resp.status_code == 200
        data = resp.json()
        assert "registered" in data
        assert "feature_set" in data

    def test_calibration_no_curve(self, client):
        reset_calibration_curves()
        resp = client.get("/api/research/calibration/unknown_venue?price=50")
        assert resp.status_code == 200
        data = resp.json()
        assert data["calibration_available"] is False
        assert data["adjusted_probability"] is None
        assert data["market_probability"] == pytest.approx(0.5)

    def test_calibration_with_curve(self, client):
        reset_calibration_curves()
        curve = CalibrationCurve(
            venue="polymarket",
            prices=np.array([50.0]),
            actual_win_rates=np.array([55.0]),
            total_trades=np.array([10000]),
            brier_score=0.245,
            ece=0.03,
        )
        set_calibration_curve("polymarket", curve)

        resp = client.get("/api/research/calibration/polymarket?price=50&blend_weight=0.5")
        assert resp.status_code == 200
        data = resp.json()
        assert data["calibration_available"] is True
        assert data["adjusted_probability"] is not None
        assert 0.50 < data["adjusted_probability"] < 0.60
        assert data["calibration_bias_pp"] == pytest.approx(5.0, abs=0.1)
        assert data["calibration_stats"]["brier_score"] == 0.245

        reset_calibration_curves()

    def test_calibration_price_validation(self, client):
        resp = client.get("/api/research/calibration/polymarket?price=0")
        assert resp.status_code == 422  # FastAPI validation

        resp = client.get("/api/research/calibration/polymarket?price=100")
        assert resp.status_code == 422
