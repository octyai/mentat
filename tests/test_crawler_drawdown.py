# Tests for mentat.polymarket.drawdown — equity curve + drawdown metrics.

import pytest

from mentat.polymarket.drawdown import (
    DrawdownMetrics,
    build_equity_curve,
    compute_drawdown_metrics,
)


# ── build_equity_curve ────────────────────────────────────────────────


def test_build_equity_curve_basic():
    closed = [
        {"realized_pnl": 100.0, "timestamp": 1700000000},
        {"realized_pnl": -50.0, "timestamp": 1700100000},
        {"realized_pnl": 200.0, "timestamp": 1700200000},
    ]
    pnls, ts = build_equity_curve(closed)
    assert pnls == [100.0, -50.0, 200.0]
    assert ts == [1700000000, 1700100000, 1700200000]


def test_build_equity_curve_sorts_by_timestamp():
    closed = [
        {"realized_pnl": 10.0, "timestamp": 1700200000},
        {"realized_pnl": 20.0, "timestamp": 1700000000},
        {"realized_pnl": 30.0, "timestamp": 1700100000},
    ]
    pnls, ts = build_equity_curve(closed)
    assert ts == [1700000000, 1700100000, 1700200000]
    assert pnls == [20.0, 30.0, 10.0]


def test_build_equity_curve_normalizes_milliseconds():
    closed = [
        {"realized_pnl": 5.0, "timestamp": 1700000000000},
    ]
    pnls, ts = build_equity_curve(closed)
    assert ts == [1700000000]
    assert pnls == [5.0]


def test_build_equity_curve_camelcase_keys():
    closed = [
        {"realizedPnl": 42.0, "closedAt": 1700000000},
    ]
    pnls, ts = build_equity_curve(closed)
    assert pnls == [42.0]
    assert ts == [1700000000]


def test_build_equity_curve_skips_zero_timestamp():
    closed = [
        {"realized_pnl": 100.0, "timestamp": 0},
        {"realized_pnl": 200.0, "timestamp": 1700000000},
    ]
    pnls, ts = build_equity_curve(closed)
    assert len(pnls) == 1
    assert pnls[0] == 200.0


def test_build_equity_curve_empty():
    pnls, ts = build_equity_curve([])
    assert pnls == []
    assert ts == []


# ── compute_drawdown_metrics ──────────────────────────────────────────


def test_drawdown_metrics_fewer_than_two():
    m = compute_drawdown_metrics([10.0], [1700000000])
    assert m.max_drawdown_pct == 0.0
    assert m.classification == "unknown"


def test_drawdown_metrics_monotonic_up():
    """No drawdown when equity only goes up."""
    pnls = [10.0, 20.0, 30.0, 40.0, 50.0]
    ts = [1700000000 + i * 86400 for i in range(5)]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.max_drawdown_pct == 0.0
    assert m.drawdown_duration_days == 0.0


def test_drawdown_metrics_single_dip():
    """One win, one loss, one win → measurable drawdown."""
    pnls = [100.0, -60.0, 100.0]
    ts = [1700000000, 1700086400, 1700172800]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.max_drawdown_pct > 0.0
    assert m.recovery_factor > 0.0


def test_drawdown_metrics_deep_drawdown():
    """Large loss → high max_drawdown_pct."""
    pnls = [100.0, 100.0, -300.0, 10.0]
    ts = [1700000000 + i * 86400 for i in range(4)]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.max_drawdown_pct > 0.3


def test_drawdown_metrics_classification_clean():
    """Steady gains, small pullback → 'clean'."""
    # 20 positions, mostly wins, small drawdown
    pnls = [50.0] * 18 + [-20.0, 50.0]
    ts = [1700000000 + i * 86400 for i in range(20)]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.classification == "clean"


def test_drawdown_metrics_classification_volatile():
    """Large drawdown + poor recovery → 'volatile'."""
    pnls = [10.0, -200.0, 5.0, -100.0, 5.0]
    ts = [1700000000 + i * 86400 for i in range(5)]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.classification == "volatile"


def test_drawdown_metrics_to_dict():
    pnls = [100.0, -30.0, 50.0]
    ts = [1700000000, 1700086400, 1700172800]
    m = compute_drawdown_metrics(pnls, ts)
    d = m.to_dict()
    assert "max_drawdown_pct" in d
    assert "drawdown_duration_days" in d
    assert "recovery_factor" in d
    assert "drawdown_volatility" in d
    assert "calmar_ratio" in d
    assert "classification" in d


def test_drawdown_calmar_ratio_positive():
    """Calmar should be positive when there's a net-positive equity curve with drawdown."""
    pnls = [100.0, -20.0, 100.0, -10.0, 100.0]
    ts = [1700000000 + i * 86400 * 30 for i in range(5)]  # spread over months
    m = compute_drawdown_metrics(pnls, ts)
    assert m.calmar_ratio >= 0.0


def test_drawdown_duration_underwater():
    """When equity dips and stays underwater, duration > 0."""
    pnls = [100.0, -80.0, -10.0, -5.0, 200.0]
    ts = [1700000000 + i * 86400 for i in range(5)]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.drawdown_duration_days > 0.0


def test_drawdown_all_loss_curve_is_volatile():
    """All-loss equity curve must NOT get 'clean' classification."""
    pnls = [-50.0, -30.0, -20.0, -10.0, -40.0]
    ts = [1700000000 + i * 86400 for i in range(5)]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.max_drawdown_pct == 1.0
    assert m.classification == "volatile"


def test_drawdown_calmar_capped_at_50():
    """Calmar ratio should be capped to avoid extreme values."""
    pnls = [100.0, -5.0, 100.0]
    ts = [1700000000, 1700000000 + 86400, 1700000000 + 2 * 86400]
    m = compute_drawdown_metrics(pnls, ts)
    assert m.calmar_ratio <= 50.0
