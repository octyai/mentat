# Tests for crawler scoring helpers in mentat.polymarket.crawler.

import pytest

from mentat.polymarket.crawler import (
    ScoredCandidate,
    _classify_strategy_heuristic,
    _compute_niche,
    _compute_quality_score,
    _evaluate_candidate,
    _grade,
    _recommend,
)
from mentat.polymarket.data_api import (
    ClosedPositionEntry,
    PositionEntry,
    TradeEntry,
    WalletProfile,
)
from mentat.polymarket.drawdown import DrawdownMetrics


def test_evaluate_candidate_scores_closed_conditions_not_rows(monkeypatch):
    from mentat.polymarket.crawler_config import CrawlerConfig
    from mentat.polymarket.red_flags import RedFlagResult

    class FakeApi:
        def fetch_wallet_profile(self, wallet: str, handle: str = "") -> WalletProfile:
            trades = [
                TradeEntry(condition_id="cond-a", side="BUY", price=0.5, size=100.0, timestamp=1700000000 + i * 86400 * 4)
                for i in range(12)
            ]
            closed_positions = [
                ClosedPositionEntry(
                    condition_id="cond-a", title="Spread: Manchester City FC (-1.5)", outcome="Real Madrid CF",
                    realized_pnl=1181.842937, avg_price=0.517446, total_bought=82232.707264, timestamp=1712000000, cur_price=1.0,
                ),
                ClosedPositionEntry(
                    condition_id="cond-a", title="Spread: Manchester City FC (-1.5)", outcome="Manchester City FC",
                    realized_pnl=2510.9621, avg_price=0.46739, total_bought=76999.757768, timestamp=1711900000, cur_price=0.0,
                ),
                ClosedPositionEntry(
                    condition_id="cond-b", title="BTC above 100k", outcome="Yes",
                    realized_pnl=1000.0, avg_price=0.4, total_bought=1600.0, timestamp=1711000000, cur_price=1.0,
                ),
                ClosedPositionEntry(
                    condition_id="cond-c", title="ETH above 5k", outcome="No",
                    realized_pnl=-400.0, avg_price=0.6, total_bought=666.6667, timestamp=1710000000, cur_price=0.0,
                ),
            ]
            return WalletProfile(wallet=wallet, handle=handle, trades=trades, closed_positions=closed_positions)

    monkeypatch.setattr(
        'mentat.polymarket.crawler._temporal_arb_simplified',
        lambda profile: ("robust", 0.9),
    )
    monkeypatch.setattr(
        'mentat.polymarket.crawler.detect_red_flags',
        lambda **kwargs: RedFlagResult(flags=[], status="passing", score_penalty=1.0),
    )

    cfg = CrawlerConfig(min_trades=10, min_track_record_months=1, pnl_min_usd=1.0)
    candidate = _evaluate_candidate(FakeApi(), cfg, '0xabc', 'trader1', now_secs=1715000000)
    assert candidate is not None
    # Row view: 3 positive / 1 negative = 0.75
    assert candidate.row_win_rate == pytest.approx(0.75)
    # Condition view: cond-a positive, cond-b positive, cond-c negative = 2/3
    assert candidate.win_rate == pytest.approx(2 / 3)
    assert candidate.condition_win_rate == pytest.approx(2 / 3)
    assert candidate.closed_position_row_count == 4
    assert candidate.closed_condition_count == 3
    assert candidate.multi_condition_count == 1
    assert candidate.both_positive_condition_count == 1
    assert candidate.mixed_sign_condition_count == 0
    assert candidate.pnl_usd == pytest.approx(4292.805037)



# ── _grade ────────────────────────────────────────────────────────────


def test_grade_a():
    assert _grade(85.0) == "A"
    assert _grade(80.0) == "A"


def test_grade_b():
    assert _grade(65.0) == "B"
    assert _grade(79.9) == "B"


def test_grade_c():
    assert _grade(50.0) == "C"
    assert _grade(64.9) == "C"


def test_grade_d():
    assert _grade(35.0) == "D"
    assert _grade(49.9) == "D"


def test_grade_f():
    assert _grade(0.0) == "F"
    assert _grade(34.9) == "F"


# ── _recommend ────────────────────────────────────────────────────────


def test_recommend_strong_copy():
    assert _recommend(75.0, "robust") == "strong_copy"
    assert _recommend(70.0, "copyable") == "strong_copy"


def test_recommend_copy():
    assert _recommend(55.0, "robust") == "copy"
    assert _recommend(50.0, "copyable") == "copy"


def test_recommend_monitor():
    assert _recommend(40.0, "robust") == "monitor"
    assert _recommend(35.0, "robust") == "monitor"


def test_recommend_avoid():
    assert _recommend(20.0, "robust") == "avoid"


def test_recommend_latency_arb_never_strong_copy():
    assert _recommend(90.0, "latency_arb") != "strong_copy"
    assert _recommend(90.0, "latency_arb") != "copy"


# ── _compute_niche ────────────────────────────────────────────────────


def _make_profile(position_titles=None, closed_titles=None) -> WalletProfile:
    positions = []
    if position_titles:
        for t in position_titles:
            positions.append(PositionEntry(
                condition_id="c1", title=t, slug="", outcome="Yes",
                size=100.0, avg_price=0.5, initial_value=50.0,
                current_value=55.0, cash_pnl=5.0, percent_pnl=10.0,
                realized_pnl=0.0, cur_price=0.55,
            ))
    closed = []
    if closed_titles:
        for t in closed_titles:
            closed.append(ClosedPositionEntry(
                condition_id="c2", title=t, outcome="Yes",
                realized_pnl=100.0, avg_price=0.5,
                total_bought=200.0, timestamp=1700000000,
            ))
    return WalletProfile(
        wallet="0xtest",
        positions=positions,
        closed_positions=closed,
    )


def test_niche_crypto_dominant():
    p = _make_profile(
        position_titles=["BTC above 100k", "ETH to 5k", "SOL pump"],
        closed_titles=["Bitcoin price up"],
    )
    weight, niche = _compute_niche(p)
    assert weight >= 0.5
    assert niche == "crypto"


def test_niche_mixed():
    p = _make_profile(
        position_titles=["BTC above 100k", "US election 2024", "Rain in NYC"],
    )
    weight, niche = _compute_niche(p)
    assert niche in ("crypto", "mixed")


def test_niche_no_positions():
    p = _make_profile()
    weight, niche = _compute_niche(p)
    assert weight == 0.0
    assert niche == "unknown"


# ── _classify_strategy_heuristic ──────────────────────────────────────


def _make_trades(buy_ratio=0.5, mean_price=0.5, n=100) -> WalletProfile:
    trades = []
    buy_count = int(n * buy_ratio)
    for i in range(n):
        side = "BUY" if i < buy_count else "SELL"
        price = max(0.01, min(0.99, mean_price + (i % 10 - 5) * 0.02))
        trades.append(TradeEntry(
            condition_id="c1", side=side, price=price,
            size=50.0, timestamp=1700000000 + i * 60,
        ))
    return WalletProfile(wallet="0xtest", trades=trades)


def test_strategy_directional_heavy_buy():
    p = _make_trades(buy_ratio=0.85)
    assert _classify_strategy_heuristic(p) == "directional"


def test_strategy_directional_heavy_sell():
    p = _make_trades(buy_ratio=0.15)
    assert _classify_strategy_heuristic(p) == "directional"


def test_strategy_no_trades():
    p = WalletProfile(wallet="0xtest")
    assert _classify_strategy_heuristic(p) == "unknown"


# ── _compute_quality_score ────────────────────────────────────────────


def _default_drawdown() -> DrawdownMetrics:
    return DrawdownMetrics(
        max_drawdown_pct=0.12,
        drawdown_duration_days=5.0,
        recovery_factor=4.0,
        drawdown_volatility=0.05,
        calmar_ratio=3.0,
        classification="clean",
    )


def test_quality_score_range():
    score = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=4.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=1.0,
    )
    assert 0.0 <= score <= 100.0


def test_quality_score_penalized_by_red_flags():
    base = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=4.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=1.0,
    )
    penalized = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=4.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=0.5,
    )
    assert penalized < base


def test_quality_score_latency_arb_low():
    robust = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=4.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=1.0,
    )
    latency = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=4.0,
        temporal_class="latency_arb",
        survivability_5=0.10,
        red_flag_penalty=1.0,
    )
    assert latency < robust


def test_quality_score_long_track_record_bonus():
    short = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=2.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=1.0,
    )
    long = _compute_quality_score(
        win_rate=0.75,
        drawdown=_default_drawdown(),
        crypto_weight=0.90,
        trades_per_day=3.0,
        total_pnl=50000.0,
        track_record_months=6.0,
        temporal_class="robust",
        survivability_5=0.85,
        red_flag_penalty=1.0,
    )
    assert long > short


# ── ScoredCandidate.to_dict ──────────────────────────────────────────


def test_scored_candidate_to_dict_contract():
    """to_dict output matches Dragonfly JSON contract fields."""
    from mentat.polymarket.red_flags import RedFlagResult

    c = ScoredCandidate(
        wallet="0xabc",
        handle="trader1",
        pnl_usd=85000.0,
        win_rate=0.74,
        total_trades=156,
        active_positions=8,
        track_record_months=5.0,
        drawdown=_default_drawdown(),
        niche_focus="crypto",
        crypto_weight_pct=0.92,
        strategy_family="directional",
        quality_score=82.5,
        quality_grade="A",
        recommendation="strong_copy",
        temporal_classification="robust",
        copy_survivability_at_5=0.85,
        red_flags=RedFlagResult(flags=[], status="passing", score_penalty=1.0),
        first_trade_ts_ms=1700000000000,
        last_trade_ts_ms=1710500000000,
        median_market_liquidity_usd=125000.0,
        spread_bot_suspect=False,
    )
    d = c.to_dict()
    # All Crank CrawlerCandidate fields must be present
    required = {
        "wallet", "handle", "pnl_usd", "win_rate", "total_trades",
        "active_positions", "track_record_months", "drawdown_quality",
        "max_drawdown_pct", "recovery_factor", "calmar_ratio",
        "niche_focus", "crypto_weight_pct", "strategy_family",
        "quality_grade", "quality_score", "recommendation",
        "temporal_classification", "copy_survivability_at_5",
        "red_flags", "status", "first_trade_ts_ms", "last_trade_ts_ms",
        "median_market_liquidity_usd", "spread_bot_suspect",
        "discovery_source",
    }
    assert required.issubset(set(d.keys()))
    assert d["wallet"] == "0xabc"
    assert d["drawdown_quality"] == "clean"
    assert d["status"] == "passing"
    assert d["red_flags"] == []
    assert d["discovery_source"] == "leaderboard"
