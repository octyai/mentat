from __future__ import annotations

import pytest

from mentat.polymarket.crawler import _compute_quality_score, _compute_ranking_score
from mentat.polymarket.crawler_config import CrawlerConfig
from mentat.polymarket.drawdown import DrawdownMetrics


def _drawdown() -> DrawdownMetrics:
    return DrawdownMetrics(
        max_drawdown_pct=0.10,
        drawdown_duration_days=3.0,
        recovery_factor=4.0,
        drawdown_volatility=0.04,
        calmar_ratio=3.5,
        classification="clean",
    )


def test_bot_hunt_mode_overrides_defaults_but_respects_explicit_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MENTAT_CRAWLER_BOT_HUNT_MODE", "1")
    monkeypatch.setenv("MENTAT_CRAWLER_MIN_TRADES", "999")

    cfg = CrawlerConfig.from_env()

    assert cfg.sort_mode == "bot_hunt"
    assert cfg.niche_score_mode == "specialized"
    assert cfg.spread_bot_vol_pnl_prefilter_max == 0.0
    assert cfg.high_trades_per_day_penalty == 1.0
    assert cfg.low_trades_per_day_penalty == 1.0
    assert cfg.leaderboard_categories == ["CRYPTO", "OVERALL"]
    assert cfg.holders_scan_enabled is True
    assert cfg.pnl_min_usd == 250.0
    assert cfg.pnl_max_usd == 10_000_000.0
    assert cfg.win_rate_min == pytest.approx(0.30)
    assert cfg.min_track_record_months == 0.25
    assert cfg.niche == "crypto"
    assert cfg.median_liquidity_min_usd == 0.0
    assert cfg.max_candidates_per_cycle == 1500
    assert cfg.leaderboard_max_offset == 5000
    assert cfg.crypto_weight_min == pytest.approx(0.60)
    # Explicit env should win over bot-hunt default override.
    assert cfg.min_trades == 999


def test_specialized_niche_mode_rewards_crypto_specialization() -> None:
    common = dict(
        win_rate=0.70,
        drawdown=_drawdown(),
        trades_per_day=3.0,
        total_pnl=25_000.0,
        track_record_months=4.0,
        temporal_class="robust",
        survivability_5=0.8,
        red_flag_penalty=1.0,
        last_trade_age_days=0.0,
    )

    balanced_specialist = _compute_quality_score(crypto_weight=1.0, niche_score_mode="balanced", **common)
    specialized_specialist = _compute_quality_score(crypto_weight=1.0, niche_score_mode="specialized", **common)

    assert specialized_specialist > balanced_specialist


def test_ranking_score_defaults_to_quality_mode() -> None:
    cfg = CrawlerConfig(sort_mode="quality", pnl_min_usd=1_000.0, min_trades=100)
    ranking = _compute_ranking_score(
        cfg=cfg,
        quality_score=72.4,
        trades_per_day=18.0,
        crypto_weight=0.95,
        total_trades=900,
        total_pnl=120_000.0,
        red_flag_penalty=1.0,
    )
    assert ranking == 72.4


def test_bot_hunt_ranking_prefers_frequency_and_crypto() -> None:
    cfg = CrawlerConfig(sort_mode="bot_hunt", pnl_min_usd=250.0, min_trades=250)

    low_freq = _compute_ranking_score(
        cfg=cfg,
        quality_score=70.0,
        trades_per_day=1.0,
        crypto_weight=0.40,
        total_trades=300,
        total_pnl=10_000.0,
        red_flag_penalty=1.0,
    )
    high_freq = _compute_ranking_score(
        cfg=cfg,
        quality_score=70.0,
        trades_per_day=25.0,
        crypto_weight=0.95,
        total_trades=1200,
        total_pnl=10_000.0,
        red_flag_penalty=1.0,
    )

    assert high_freq > low_freq


def test_bot_hunt_mode_respects_explicit_broader_capture_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MENTAT_CRAWLER_BOT_HUNT_MODE", "1")
    monkeypatch.setenv("MENTAT_CRAWLER_PNL_MAX", "1234567")
    monkeypatch.setenv("MENTAT_CRAWLER_WIN_RATE_MIN", "0.42")
    monkeypatch.setenv("MENTAT_CRAWLER_NICHE", "mixed")
    monkeypatch.setenv("MENTAT_CRAWLER_MEDIAN_LIQUIDITY_MIN", "777")

    cfg = CrawlerConfig.from_env()

    assert cfg.pnl_max_usd == pytest.approx(1_234_567.0)
    assert cfg.win_rate_min == pytest.approx(0.42)
    assert cfg.niche == "mixed"
    assert cfg.median_liquidity_min_usd == pytest.approx(777.0)
