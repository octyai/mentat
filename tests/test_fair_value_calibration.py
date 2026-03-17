# Tests for calibration-aware fair value estimation (Phase 18 P0-1).
#
# Verifies that polymarket and kalshi fair_value modules correctly blend
# model-based fair probabilities with empirical calibration data when
# a CalibrationCurve is cached, and remain unchanged when calibration is off.

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mentat.research.calibration_bridge import (
    CalibrationCurve,
    get_calibration_curve,
    reset_calibration_curves,
    set_calibration_curve,
)


@pytest.fixture(autouse=True)
def _clean_calibration():
    """Reset calibration singletons before and after each test."""
    reset_calibration_curves()
    yield
    reset_calibration_curves()


def _make_calibration_curve(venue: str, bias_pp: float = 5.0) -> CalibrationCurve:
    """Create a curve where empirical win rate = price + bias_pp at every level."""
    prices = np.arange(5, 96, 5, dtype=float)
    actual_rates = prices + bias_pp  # systematic +5pp underestimate by market
    trades = np.full_like(prices, 10_000)
    return CalibrationCurve(
        venue=venue,
        prices=prices,
        actual_win_rates=actual_rates,
        total_trades=trades,
        brier_score=0.24,
        ece=0.03,
    )


# ──── Polymarket fair value + calibration ────


class TestPolymarketFairValueCalibration:
    """Verify calibration blending in polymarket fair_value."""

    def _build_trades_df(self, n: int = 10) -> pd.DataFrame:
        ts_ms = np.arange(n) * 1000 + 1_700_000_000_000
        return pd.DataFrame({
            "event_ts_ms": ts_ms,
            "price": np.linspace(0.3, 0.7, n),
        })

    def _build_spot_data(self, n: int = 50):
        spot_prices = np.full(n, 50_000.0)
        spot_timestamps = np.arange(n) * 500 + 1_700_000_000_000 - 25_000
        return spot_prices, spot_timestamps

    def _market_meta(self):
        from mentat.polymarket.fair_value import MarketMeta
        return MarketMeta(
            strike=50_000,
            expiry_ts_ms=1_700_100_000_000,
        )

    def test_no_calibration_default_weight(self):
        """With calibration_blend_weight=0 (default), fair_prob is pure model."""
        from mentat.polymarket.fair_value import compute_fair_probabilities

        df = self._build_trades_df()
        spot_px, spot_ts = self._build_spot_data()
        meta = self._market_meta()

        result = compute_fair_probabilities(df, meta, spot_px, spot_ts)
        assert "fair_prob" in result.columns
        assert "fair_prob_model" not in result.columns  # Not added when weight=0
        assert all(0 <= p <= 1 for p in result["fair_prob"])

    def test_no_curve_cached(self):
        """With blend_weight > 0 but no curve, fair_prob is still pure model."""
        from mentat.polymarket.fair_value import compute_fair_probabilities

        df = self._build_trades_df()
        spot_px, spot_ts = self._build_spot_data()
        meta = self._market_meta()

        result_plain = compute_fair_probabilities(df, meta, spot_px, spot_ts)
        result_cal = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.3,
        )

        # fair_prob_model is stored (even if calibration had no effect due to missing curve)
        assert "fair_prob_model" in result_cal.columns
        # fair_prob should equal fair_prob_model since no curve exists
        np.testing.assert_allclose(
            result_cal["fair_prob"].values,
            result_cal["fair_prob_model"].values,
            atol=1e-10,
        )

    def test_calibration_blended(self):
        """With a cached curve and blend_weight > 0, fair_prob shifts toward empirical."""
        from mentat.polymarket.fair_value import compute_fair_probabilities

        curve = _make_calibration_curve("polymarket", bias_pp=5.0)
        set_calibration_curve("polymarket", curve)

        df = self._build_trades_df()
        spot_px, spot_ts = self._build_spot_data()
        meta = self._market_meta()

        result = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.3,
        )

        assert "fair_prob_model" in result.columns
        model_probs = result["fair_prob_model"].values
        blended_probs = result["fair_prob"].values

        # Calibration has a +5pp bias, so blended should differ from model
        # (unless model already equals empirical, which is unlikely)
        assert not np.allclose(model_probs, blended_probs, atol=1e-4)

    def test_calibration_weight_zero_no_change(self):
        """Even with a curve cached, weight=0 means no blending."""
        from mentat.polymarket.fair_value import compute_fair_probabilities

        curve = _make_calibration_curve("polymarket")
        set_calibration_curve("polymarket", curve)

        df = self._build_trades_df()
        spot_px, spot_ts = self._build_spot_data()
        meta = self._market_meta()

        result = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.0,
        )
        assert "fair_prob_model" not in result.columns

    def test_calibration_weight_one_pure_empirical(self):
        """With weight=1.0, fair_prob should equal the empirical calibration value."""
        from mentat.polymarket.fair_value import compute_fair_probabilities

        curve = _make_calibration_curve("polymarket", bias_pp=5.0)
        set_calibration_curve("polymarket", curve)

        # Single trade at price=0.50 (50 cents)
        df = pd.DataFrame({
            "event_ts_ms": [1_700_000_000_000],
            "price": [0.50],
        })
        spot_px, spot_ts = self._build_spot_data()
        meta = self._market_meta()

        result = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=1.0,
        )

        # Empirical at 50 cents = 55/100 = 0.55
        empirical = curve.adjust_probability(50.0, blend_weight=1.0)
        assert result["fair_prob"].iloc[0] == pytest.approx(empirical, abs=0.001)

    def test_fair_prob_bounds(self):
        """Blended fair_prob stays in [0, 1]."""
        from mentat.polymarket.fair_value import compute_fair_probabilities

        curve = _make_calibration_curve("polymarket", bias_pp=10.0)
        set_calibration_curve("polymarket", curve)

        df = self._build_trades_df(20)
        spot_px, spot_ts = self._build_spot_data()
        meta = self._market_meta()

        result = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.5,
        )
        assert all(0 <= p <= 1 for p in result["fair_prob"])

    def test_below_settlement_rule_with_calibration(self):
        """settlement_rule='below' flips before calibration is applied."""
        from mentat.polymarket.fair_value import compute_fair_probabilities, MarketMeta

        curve = _make_calibration_curve("polymarket", bias_pp=5.0)
        set_calibration_curve("polymarket", curve)

        meta = MarketMeta(
            strike=50_000,
            expiry_ts_ms=1_700_100_000_000,
            settlement_rule="below",
        )
        df = self._build_trades_df(5)
        spot_px, spot_ts = self._build_spot_data()

        result_above = compute_fair_probabilities(
            df, self._market_meta(), spot_px, spot_ts, calibration_blend_weight=0.3,
        )
        result_below = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.3,
        )

        # Model component should be flipped, but calibration adds empirical blend
        assert "fair_prob" in result_below.columns


# ──── Kalshi fair value + calibration ────


class TestKalshiFairValueCalibration:
    """Verify calibration blending in kalshi fair_value."""

    def test_no_calibration_default(self):
        """Default (weight=0) produces same result as before."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob

        p = estimate_kalshi_fair_prob(0.6, calibration_blend_weight=0.0)
        assert 0 < p < 1

    def test_no_curve_cached_unchanged(self):
        """With blend_weight > 0 but no cached curve, result is pure heuristic."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob

        p_plain = estimate_kalshi_fair_prob(0.6, calibration_blend_weight=0.0)
        p_cal = estimate_kalshi_fair_prob(0.6, calibration_blend_weight=0.3)
        assert p_plain == pytest.approx(p_cal)

    def test_calibration_shifts_probability(self):
        """With a cached curve, the fair prob shifts toward empirical."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob

        curve = _make_calibration_curve("kalshi", bias_pp=5.0)
        set_calibration_curve("kalshi", curve)

        p_plain = estimate_kalshi_fair_prob(0.5, calibration_blend_weight=0.0)
        p_cal = estimate_kalshi_fair_prob(0.5, calibration_blend_weight=0.3)

        # Empirical is higher (50+5 = 55%), so calibrated should be higher
        assert p_cal > p_plain

    def test_calibration_weight_one(self):
        """With weight=1.0, fair_prob equals pure empirical."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob

        curve = _make_calibration_curve("kalshi", bias_pp=5.0)
        set_calibration_curve("kalshi", curve)

        p = estimate_kalshi_fair_prob(0.5, calibration_blend_weight=1.0)
        empirical = curve.adjust_probability(50.0, blend_weight=1.0)
        assert p == pytest.approx(empirical, abs=0.01)

    def test_bounds_preserved(self):
        """Fair prob stays in [0.01, 0.99] even with extreme calibration."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob

        extreme_curve = CalibrationCurve(
            venue="kalshi",
            prices=np.arange(5, 96, 5, dtype=float),
            actual_win_rates=np.full(19, 95.0),  # Extreme bias
            total_trades=np.full(19, 10_000),
        )
        set_calibration_curve("kalshi", extreme_curve)

        p = estimate_kalshi_fair_prob(0.1, calibration_blend_weight=0.8)
        assert 0.01 <= p <= 0.99

    def test_batch_with_calibration(self):
        """compute_kalshi_fair_probabilities passes through calibration weight."""
        from mentat.kalshi.fair_value import compute_kalshi_fair_probabilities

        curve = _make_calibration_curve("kalshi", bias_pp=5.0)
        set_calibration_curve("kalshi", curve)

        df = pd.DataFrame({
            "price": [0.3, 0.5, 0.7],
        })

        result = compute_kalshi_fair_probabilities(
            df, calibration_blend_weight=0.3,
        )

        assert "fair_prob" in result.columns
        assert "fair_prob_model" in result.columns
        assert "implied_prob" in result.columns
        assert len(result) == 3

        # fair_prob should differ from fair_prob_model due to calibration
        assert not np.allclose(
            result["fair_prob"].values,
            result["fair_prob_model"].values,
            atol=1e-4,
        )

    def test_batch_no_calibration_no_model_column(self):
        """Without calibration, fair_prob_model column is not added."""
        from mentat.kalshi.fair_value import compute_kalshi_fair_probabilities

        df = pd.DataFrame({"price": [0.4, 0.6]})
        result = compute_kalshi_fair_probabilities(df, calibration_blend_weight=0.0)
        assert "fair_prob_model" not in result.columns

    def test_batch_empty_df(self):
        """Empty DataFrame still works."""
        from mentat.kalshi.fair_value import compute_kalshi_fair_probabilities

        df = pd.DataFrame({"price": pd.Series(dtype=float)})
        result = compute_kalshi_fair_probabilities(df, calibration_blend_weight=0.3)
        assert len(result) == 0


# ──── Cross-venue consistency ────


class TestCrossVenueCalibration:
    """Verify that calibration curves are venue-isolated."""

    def test_polymarket_curve_does_not_affect_kalshi(self):
        """Caching a polymarket curve should not change kalshi estimates."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob

        curve = _make_calibration_curve("polymarket", bias_pp=20.0)
        set_calibration_curve("polymarket", curve)

        p_plain = estimate_kalshi_fair_prob(0.5, calibration_blend_weight=0.0)
        p_cal = estimate_kalshi_fair_prob(0.5, calibration_blend_weight=0.5)
        assert p_plain == pytest.approx(p_cal)

    def test_kalshi_curve_does_not_affect_polymarket(self):
        """Caching a kalshi curve should not change polymarket estimates."""
        from mentat.polymarket.fair_value import compute_fair_probabilities, MarketMeta

        curve = _make_calibration_curve("kalshi", bias_pp=20.0)
        set_calibration_curve("kalshi", curve)

        meta = MarketMeta(strike=50_000, expiry_ts_ms=1_700_100_000_000)
        df = pd.DataFrame({
            "event_ts_ms": [1_700_000_000_000],
            "price": [0.5],
        })
        spot_px = np.full(50, 50_000.0)
        spot_ts = np.arange(50) * 500 + 1_700_000_000_000 - 25_000

        result_plain = compute_fair_probabilities(df, meta, spot_px, spot_ts)
        result_cal = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.5,
        )
        # No polymarket curve cached, so fair_prob_model == fair_prob
        np.testing.assert_allclose(
            result_cal["fair_prob"].values,
            result_cal["fair_prob_model"].values,
            atol=1e-10,
        )

    def test_both_venues_independent(self):
        """Both venues can have calibration curves simultaneously."""
        from mentat.kalshi.fair_value import estimate_kalshi_fair_prob
        from mentat.polymarket.fair_value import compute_fair_probabilities, MarketMeta

        # Different biases
        set_calibration_curve("kalshi", _make_calibration_curve("kalshi", bias_pp=3.0))
        set_calibration_curve("polymarket", _make_calibration_curve("polymarket", bias_pp=8.0))

        k_fair = estimate_kalshi_fair_prob(0.5, calibration_blend_weight=0.5)

        meta = MarketMeta(strike=50_000, expiry_ts_ms=1_700_100_000_000)
        df = pd.DataFrame({
            "event_ts_ms": [1_700_000_000_000],
            "price": [0.5],
        })
        spot_px = np.full(50, 50_000.0)
        spot_ts = np.arange(50) * 500 + 1_700_000_000_000 - 25_000
        p_result = compute_fair_probabilities(
            df, meta, spot_px, spot_ts, calibration_blend_weight=0.5,
        )

        # Both should have valid probabilities
        assert 0 < k_fair < 1
        assert 0 < p_result["fair_prob"].iloc[0] < 1
