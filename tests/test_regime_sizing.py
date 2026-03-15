"""Tests for regime-aware position sizing (M-PRD-116)."""

from __future__ import annotations


# ---------------------------------------------------------------------------
# 1. Regime multipliers
# ---------------------------------------------------------------------------

def test_regime_multiplier_low_vol():
    """Low vol regime gets higher position size."""
    from mentat.backtest.regime_sizing import RegimePositionSizer, RegimeSizingConfig
    config = RegimeSizingConfig(regime_multipliers={"low_vol": 1.5, "high_vol": 0.5})
    sizer = RegimePositionSizer(config)

    size_low = sizer.compute_size(1.0, "low_vol", 100000, 50.0)
    size_high = sizer.compute_size(1.0, "high_vol", 100000, 50.0)
    assert size_low > size_high


# ---------------------------------------------------------------------------
# 2. Drawdown throttle
# ---------------------------------------------------------------------------

def test_drawdown_throttle_no_drawdown():
    """No throttle when no drawdown."""
    from mentat.backtest.regime_sizing import DrawdownThrottle, RegimeSizingConfig
    config = RegimeSizingConfig(drawdown_threshold_pct=10.0)
    throttle = DrawdownThrottle(config)
    throttle.update(100000)
    mult = throttle.get_multiplier(100000)
    assert mult == 1.0


def test_drawdown_throttle_graduated():
    """Throttle graduates with drawdown."""
    from mentat.backtest.regime_sizing import DrawdownThrottle, RegimeSizingConfig
    config = RegimeSizingConfig(drawdown_threshold_pct=10.0, drawdown_max_pct=20.0)
    throttle = DrawdownThrottle(config)
    throttle.update(100000)

    # 15% drawdown (midpoint)
    mult = throttle.get_multiplier(85000)
    assert 0.1 < mult < 1.0


def test_drawdown_throttle_max():
    """Full throttle at max drawdown."""
    from mentat.backtest.regime_sizing import DrawdownThrottle, RegimeSizingConfig
    config = RegimeSizingConfig(drawdown_threshold_pct=10.0, drawdown_max_pct=20.0, drawdown_min_multiplier=0.1)
    throttle = DrawdownThrottle(config)
    throttle.update(100000)

    mult = throttle.get_multiplier(75000)  # 25% drawdown > max
    assert mult == 0.1


# ---------------------------------------------------------------------------
# 3. Position sizes inversely correlate with volatility
# ---------------------------------------------------------------------------

def test_sizes_inversely_correlate_with_vol():
    """Position sizes should be smaller in high-vol regimes."""
    from mentat.backtest.regime_sizing import RegimePositionSizer, RegimeSizingConfig
    config = RegimeSizingConfig(regime_multipliers={
        "low_vol": 2.0, "normal": 1.0, "high_vol": 0.3, "crisis": 0.1
    })
    sizer = RegimePositionSizer(config)

    sizes = {}
    for regime in ["low_vol", "normal", "high_vol", "crisis"]:
        sizes[regime] = sizer.compute_size(1.0, regime, 100000, 50.0)

    assert sizes["low_vol"] > sizes["normal"] > sizes["high_vol"] > sizes["crisis"]


# ---------------------------------------------------------------------------
# 4. Per-regime Kelly
# ---------------------------------------------------------------------------

def test_per_regime_kelly():
    """Per-regime Kelly computes from trade history."""
    from mentat.backtest.regime_sizing import RegimePositionSizer, RegimeSizingConfig
    import numpy as np

    config = RegimeSizingConfig(use_per_regime_kelly=True, kelly_fraction=0.5)
    sizer = RegimePositionSizer(config)

    # Add trades for a regime
    rng = np.random.RandomState(42)
    for _ in range(50):
        sizer.record_trade("normal", float(rng.choice([100, -80])))

    kelly = sizer.update_per_regime_kelly()
    assert "normal" in kelly
    assert kelly["normal"] >= 0


# ---------------------------------------------------------------------------
# 5. Sizing summary
# ---------------------------------------------------------------------------

def test_sizing_summary():
    """get_sizing_summary returns expected fields."""
    from mentat.backtest.regime_sizing import RegimePositionSizer
    sizer = RegimePositionSizer()
    summary = sizer.get_sizing_summary()
    assert "regime_multipliers" in summary
    assert "drawdown_threshold_pct" in summary


# ---------------------------------------------------------------------------
# 6. BacktestConfig regime_aware mode
# ---------------------------------------------------------------------------

def test_backtest_config_regime_aware():
    """BacktestConfig accepts regime_aware position_size_mode."""
    from mentat.backtest.runner import BacktestConfig
    config = BacktestConfig(position_size_mode="regime_aware")
    assert config.position_size_mode == "regime_aware"


# ---------------------------------------------------------------------------
# 7. API endpoint
# ---------------------------------------------------------------------------

def test_regime_sizing_api():
    """POST /api/backtest/regime-sizing returns results."""
    from mentat.api.event_bus import reset_event_bus, init_event_bus
    reset_event_bus()
    init_event_bus()
    from mentat.api.app import app
    from starlette.testclient import TestClient
    client = TestClient(app, raise_server_exceptions=False)

    resp = client.post("/api/backtest/regime-sizing", json={
        "starting_equity": 100000,
        "trades": [
            {"regime": "low_vol", "base_size": 1.0, "fill_price": 50, "pnl": 100},
            {"regime": "high_vol", "base_size": 1.0, "fill_price": 50, "pnl": -50},
            {"regime": "crisis", "base_size": 1.0, "fill_price": 50, "pnl": -200},
        ],
    })
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["results"]) == 3
    # Low vol should have larger adjusted_size than crisis
    assert data["results"][0]["adjusted_size"] > data["results"][2]["adjusted_size"]
    reset_event_bus()
