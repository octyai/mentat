# Tests for mentat.polymarket.red_flags — red flag detection + classification.

import time

import pytest

from mentat.polymarket.red_flags import (
    RedFlagResult,
    detect_red_flags,
    summarize_red_flags,
)


def _now() -> int:
    return int(time.time())


# ── Baseline: clean wallet ────────────────────────────────────────────


def test_clean_wallet_passes():
    r = detect_red_flags(
        win_rate=0.72,
        trades_per_day=3.0,
        max_single_win_pnl=5000.0,
        total_pnl=25000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert r.status == "passing"
    assert r.flags == []
    assert r.score_penalty == 1.0


# ── Spread bot ────────────────────────────────────────────────────────


def test_spread_bot_detected():
    r = detect_red_flags(
        win_rate=0.995,
        trades_per_day=80.0,
        max_single_win_pnl=100.0,
        total_pnl=50000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.05,
        median_market_liquidity_usd=200_000.0,
        max_position_oi_share=0.02,
    )
    assert "spread_bot_activity" in r.flags
    assert r.status == "flagged"
    assert r.score_penalty < 1.0


def test_high_win_rate_low_trades_not_spread_bot():
    """99% WR but only 5 trades/day → not a spread bot."""
    r = detect_red_flags(
        win_rate=0.99,
        trades_per_day=5.0,
        max_single_win_pnl=1000.0,
        total_pnl=20000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert "spread_bot_activity" not in r.flags


# ── One-hit wonder / event-driven spike ───────────────────────────────


def test_event_driven_spike_large_win():
    """Single win is >60% of total PnL → event_driven_spike (filtered)."""
    r = detect_red_flags(
        win_rate=0.80,
        trades_per_day=2.0,
        max_single_win_pnl=18000.0,
        total_pnl=20000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert "event_driven_spike" in r.flags
    assert r.status == "filtered"
    assert r.score_penalty == 0.0


def test_dormant_profitable_detected():
    """Profitable but no trades in 30+ days → dormant_profitable (filtered)."""
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=5000.0,
        total_pnl=30000.0,
        last_trade_ts_secs=_now() - 45 * 86400,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert "dormant_profitable" in r.flags
    assert r.status == "filtered"


# ── Illiquid market risk ──────────────────────────────────────────────


def test_illiquid_market_low_liquidity():
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=5000.0,
        total_pnl=30000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=10_000.0,
        max_position_oi_share=0.05,
    )
    assert "illiquid_market_risk" in r.flags
    assert r.status == "filtered"


def test_illiquid_market_high_oi_share():
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=5000.0,
        total_pnl=30000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.30,
    )
    assert "illiquid_market_risk" in r.flags


# ── Volatile drawdown ────────────────────────────────────────────────


def test_volatile_drawdown_detected():
    r = detect_red_flags(
        win_rate=0.65,
        trades_per_day=3.0,
        max_single_win_pnl=5000.0,
        total_pnl=25000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.50,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert "volatile_drawdown" in r.flags
    assert r.status == "flagged"
    assert r.score_penalty < 1.0


# ── Inactive ──────────────────────────────────────────────────────────


def test_inactive_detected():
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=2000.0,
        total_pnl=25000.0,
        last_trade_ts_secs=_now() - 20 * 86400,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert "inactive" in r.flags


def test_recent_trade_not_inactive():
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=2000.0,
        total_pnl=25000.0,
        last_trade_ts_secs=_now() - 3 * 86400,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert "inactive" not in r.flags


# ── Wash trading ──────────────────────────────────────────────────────


def test_wash_trading_detected():
    """Same market, opposite sides within 60s → wash_trading."""
    now = _now()
    trades = [
        {"conditionId": "cond1", "side": "BUY", "timestamp": now},
        {"conditionId": "cond1", "side": "SELL", "timestamp": now + 30},
    ]
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=5.0,
        max_single_win_pnl=3000.0,
        total_pnl=20000.0,
        last_trade_ts_secs=now,
        now_ts_secs=now,
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
        trades=trades,
    )
    assert "wash_trading" in r.flags
    assert r.status == "filtered"


def test_wash_trading_not_triggered_different_markets():
    now = _now()
    trades = [
        {"conditionId": "cond1", "side": "BUY", "timestamp": now},
        {"conditionId": "cond2", "side": "SELL", "timestamp": now + 10},
    ]
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=3000.0,
        total_pnl=20000.0,
        last_trade_ts_secs=now,
        now_ts_secs=now,
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
        trades=trades,
    )
    assert "wash_trading" not in r.flags


def test_wash_trading_not_triggered_outside_window():
    now = _now()
    trades = [
        {"conditionId": "cond1", "side": "BUY", "timestamp": now},
        {"conditionId": "cond1", "side": "SELL", "timestamp": now + 120},
    ]
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=3000.0,
        total_pnl=20000.0,
        last_trade_ts_secs=now,
        now_ts_secs=now,
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
        trades=trades,
    )
    assert "wash_trading" not in r.flags


# ── Flag deduplication ────────────────────────────────────────────────


def test_flags_deduplicated():
    """Multiple triggers for same flag → only one entry."""
    r = detect_red_flags(
        win_rate=0.75,
        trades_per_day=2.0,
        max_single_win_pnl=5000.0,
        total_pnl=30000.0,
        last_trade_ts_secs=_now() - 45 * 86400,
        now_ts_secs=_now(),
        max_drawdown_pct=0.10,
        median_market_liquidity_usd=10_000.0,  # illiquid trigger 1
        max_position_oi_share=0.30,  # illiquid trigger 2
    )
    # Both illiquid triggers fire, but flag is deduped
    assert r.flags.count("illiquid_market_risk") == 1


# ── Classification logic ─────────────────────────────────────────────


def test_hard_filter_overrides_soft():
    """If both hard and soft flags present, status is 'filtered'."""
    r = detect_red_flags(
        win_rate=0.995,
        trades_per_day=80.0,
        max_single_win_pnl=18000.0,
        total_pnl=20000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.50,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert r.status == "filtered"


def test_multiple_soft_flags_compound_penalty():
    """spread_bot + volatile_drawdown → penalty < 0.5."""
    r = detect_red_flags(
        win_rate=0.995,
        trades_per_day=80.0,
        max_single_win_pnl=2000.0,
        total_pnl=50000.0,
        last_trade_ts_secs=_now() - 3600,
        now_ts_secs=_now(),
        max_drawdown_pct=0.50,
        median_market_liquidity_usd=100_000.0,
        max_position_oi_share=0.05,
    )
    assert r.status == "flagged"
    assert r.score_penalty < 0.5


# ── summarize_red_flags ───────────────────────────────────────────────


def test_summarize_red_flags_empty():
    s = summarize_red_flags([])
    assert s == {
        "spread_farmers": 0,
        "event_driven": 0,
        "illiquid_markets": 0,
        "volatile_drawdown": 0,
        "inactive": 0,
        "wash_trading": 0,
        "dormant_profitable": 0,
    }


def test_summarize_red_flags_counts():
    results = [
        RedFlagResult(flags=["spread_bot_activity"], status="flagged", score_penalty=0.5),
        RedFlagResult(flags=["event_driven_spike"], status="filtered", score_penalty=0.0),
        RedFlagResult(flags=["spread_bot_activity", "volatile_drawdown"], status="flagged", score_penalty=0.35),
        RedFlagResult(flags=[], status="passing", score_penalty=1.0),
    ]
    s = summarize_red_flags(results)
    assert s["spread_farmers"] == 2
    assert s["event_driven"] == 1
    assert s["volatile_drawdown"] == 1
    assert s["illiquid_markets"] == 0


# ── to_dict ───────────────────────────────────────────────────────────


def test_red_flag_result_to_dict():
    r = RedFlagResult(flags=["spread_bot_activity"], status="flagged", score_penalty=0.5)
    d = r.to_dict()
    assert d["flags"] == ["spread_bot_activity"]
    assert d["status"] == "flagged"
    assert d["score_penalty"] == 0.5
