import json
from pathlib import Path

import pytest

from mentat.polymarket.crawler import ScoredCandidate, run_crawler
from mentat.polymarket.crawler_config import CrawlerConfig
from mentat.polymarket.drawdown import DrawdownMetrics
from mentat.polymarket.red_flags import RedFlagResult


class _NoopApi:
    def __init__(self, *args, **kwargs):
        pass


def _sample_candidate(wallet: str, handle: str) -> ScoredCandidate:
    return ScoredCandidate(
        wallet=wallet,
        handle=handle,
        pnl_usd=12345.67,
        win_rate=0.75,
        row_win_rate=0.75,
        condition_win_rate=0.75,
        total_trades=42,
        active_positions=1,
        track_record_months=3.5,
        drawdown=DrawdownMetrics(
            max_drawdown_pct=0.12,
            drawdown_duration_days=7.0,
            recovery_factor=2.3,
            drawdown_volatility=0.05,
            calmar_ratio=1.9,
            classification="clean",
        ),
        niche_focus="crypto",
        crypto_weight_pct=0.9,
        strategy_family="directional",
        quality_score=81.5,
        quality_grade="A",
        recommendation="strong_copy",
        temporal_classification="robust",
        copy_survivability_at_5=0.82,
        red_flags=RedFlagResult(flags=[], status="passing", score_penalty=1.0),
        first_trade_ts_ms=1_700_000_000_000,
        last_trade_ts_ms=1_701_000_000_000,
        median_market_liquidity_usd=50000.0,
        spread_bot_suspect=False,
        closed_position_row_count=4,
        closed_condition_count=3,
    )


def test_crawler_config_from_env_parses_artifact_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MENTAT_CRAWLER_CANDIDATE_STREAM_PATH", "/tmp/candidates.jsonl")
    monkeypatch.setenv("MENTAT_CRAWLER_FINAL_SNAPSHOT_PATH", "/tmp/final.json")
    monkeypatch.setenv("MENTAT_CRAWLER_CHECKED_WALLETS_PATH", "/tmp/checked.jsonl")
    monkeypatch.setenv("MENTAT_CRAWLER_SEED_UNIVERSE_PATH", "/tmp/seed_universe.jsonl")
    monkeypatch.setenv("MENTAT_CRAWLER_SEED_UNIVERSE_INPUT_PATH", "/tmp/input.jsonl")
    monkeypatch.setenv("MENTAT_CRAWLER_SELECTED_SEED_SLICE_PATH", "/tmp/selected.jsonl")
    monkeypatch.setenv("MENTAT_CRAWLER_SEED_SLICE_START", "25")
    monkeypatch.setenv("MENTAT_CRAWLER_FIXED_HOUR_SEED", "4242")
    monkeypatch.setenv("MENTAT_CRAWLER_HOLDERS_TOP_N", "250")

    cfg = CrawlerConfig.from_env()

    assert cfg.candidate_stream_path == "/tmp/candidates.jsonl"
    assert cfg.final_snapshot_path == "/tmp/final.json"
    assert cfg.checked_wallets_path == "/tmp/checked.jsonl"
    assert cfg.seed_universe_path == "/tmp/seed_universe.jsonl"
    assert cfg.seed_universe_input_path == "/tmp/input.jsonl"
    assert cfg.selected_seed_slice_path == "/tmp/selected.jsonl"
    assert cfg.seed_slice_start == 25
    assert cfg.fixed_hour_seed == 4242
    assert cfg.holders_top_n == 250


def test_run_crawler_seed_input_and_artifacts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    input_path = tmp_path / "seed_input.jsonl"
    input_records = [
        {"wallet": "0xaaa", "handle": "alpha", "pnl_hint_usd": 2000.0, "source": "seed"},
        {"wallet": "0xbbb", "handle": "beta", "pnl_hint_usd": 3000.0, "source": "seed"},
        {"wallet": "0xccc", "handle": "gamma", "pnl_hint_usd": 4000.0, "source": "seed"},
    ]
    input_path.write_text("".join(json.dumps(r) + "\n" for r in input_records), encoding="utf-8")

    monkeypatch.setattr("mentat.polymarket.crawler.PolymarketDataApi", _NoopApi)
    monkeypatch.setattr(
        "mentat.polymarket.crawler._evaluate_candidate",
        lambda api, cfg, wallet, handle, now_secs: _sample_candidate(wallet, handle),
    )

    cfg = CrawlerConfig(
        seed_universe_input_path=str(input_path),
        seed_universe_path=str(tmp_path / "seed_universe.jsonl"),
        selected_seed_slice_path=str(tmp_path / "selected_slice.jsonl"),
        checked_wallets_path=str(tmp_path / "checked_wallets.jsonl"),
        candidate_stream_path=str(tmp_path / "candidate_stream.jsonl"),
        final_snapshot_path=str(tmp_path / "final_snapshot.json"),
        fixed_hour_seed=77,
        seed_slice_start=1,
        max_candidates_per_cycle=2,
        holders_scan_enabled=False,
        pnl_min_usd=1000.0,
        pnl_max_usd=10000.0,
    )

    result = run_crawler(cfg)

    assert result.scan_source == "seed_universe_input"
    assert result.total_evaluated == 2
    assert len(result.candidates) == 2

    seed_universe = [json.loads(line) for line in (tmp_path / "seed_universe.jsonl").read_text().splitlines()]
    selected_slice = [json.loads(line) for line in (tmp_path / "selected_slice.jsonl").read_text().splitlines()]
    checked = [json.loads(line) for line in (tmp_path / "checked_wallets.jsonl").read_text().splitlines()]
    candidates = [json.loads(line) for line in (tmp_path / "candidate_stream.jsonl").read_text().splitlines()]
    final_snapshot = json.loads((tmp_path / "final_snapshot.json").read_text())

    assert len(seed_universe) == 3
    assert len(selected_slice) == 2
    assert [row["slice_index"] for row in selected_slice] == [1, 2]
    assert all(row["hour_seed"] == 77 for row in selected_slice)

    assert len(checked) == 2
    assert all(row["status"] == "candidate" for row in checked)
    assert all("run_id" in row for row in checked)
    assert sorted(row["slice_index"] for row in checked) == [1, 2]

    assert len(candidates) == 2
    assert all("run_id" in row for row in candidates)
    assert sorted(row["slice_index"] for row in candidates) == [1, 2]

    assert final_snapshot["meta"]["hour_seed"] == 77
    assert final_snapshot["meta"]["slice_start"] == 1
    assert final_snapshot["meta"]["total_evaluated"] == 2
    assert len(final_snapshot["candidates"]) == 2
